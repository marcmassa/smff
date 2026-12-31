//! The render that `--render` adds to an update: each agent CLI that a render had already written here. This program renders, with the
//! templates that the update has just left. Just before each CLI, what it would touch is compared with what the plan saw and copied.
use crate::data::*;
use std::os::unix::fs::MetadataExt;

use kernel::inventory;
use render::door::{self, Coming, Lock};

use crate::apply::missing_folders;
use crate::journal::{Change, Journal, Stage};
use crate::rendered::{self, IGNORED, RECORD};

const ROLES: &str = ".agents/subagents/";

type State = Option<String>;

/// What a plan says of its render. The first two are in its digest.
pub struct Chosen {
    pub clis: Vec<String>,
    /// The generated files that hold something that no render wrote, as far as anybody can know.
    edited: BTreeMap<String, String>,
    /// How each file that is generated, or that a render would touch, was.
    before: BTreeMap<String, State>,
}

/// The record and what is beside it change with each render.
fn is_note(name: &str) -> bool {
    name == RECORD || name == IGNORED
}

/// What the render of a CLI leaves in each file that it writes or takes away.
fn would(root: &Path, cli: &str, coming: Option<&Coming>) -> Found<BTreeMap<String, State>> {
    let found = door::would(root, cli, coming).map_err(|error| cannot(cli, &error.to_string()))?;
    Ok(found.into_iter().map(|(name, content)| (name, content.map(|content| sha256(&content)))).collect())
}

fn cannot(cli: &str, why: &str) -> Trouble {
    Trouble::Other(format!("{cli} cannot be rendered: {why}. Update without --render, and render it yourself"))
}

/// How a file that a render may touch is. It is refused when it could not be undone: through a link, or another name of the same file, it
/// would write in another place, maybe outside the project.
fn reached(root: &Path, cli: &str, name: &str) -> Found<State> {
    match mark(root, name, false)? {
        Err(why) => Err(cannot(cli, &format!("{name} is not a plain file here ({why})"))),
        Ok(None) => Ok(None),
        Ok(state) if there(root, name)?.is_some_and(|there| there.nlink() == 1) => Ok(state),
        Ok(_) => Err(cannot(cli, &format!("{name} has another name (a hard link)"))),
    }
}

/// All that the render of a CLI may touch, with how it is now.
fn reach(root: &Path, cli: &str, would: &BTreeMap<String, State>) -> Found<BTreeMap<String, State>> {
    let recorded = rendered::record(root).remove(cli).unwrap_or_default();
    let names: BTreeSet<&str> = would.keys().chain(recorded.keys()).map(String::as_str).chain([RECORD, IGNORED]).collect();
    names.into_iter().map(|name| Ok((name.to_string(), reached(root, cli, name)?))).collect()
}

impl Chosen {
    /// It writes nothing. What cannot be rendered now stops the update before any change. `coming`: what the update brings.
    pub fn look(root: &Path, coming: &Coming) -> Found<Self> {
        let clis: Vec<String> = rendered::rendered(root).into_iter().map(String::from).collect();
        let (record, mut edited, mut before) = (rendered::record(root), BTreeMap::new(), BTreeMap::new());
        for cli in &clis {
            let would = would(root, cli, Some(coming))?;
            let mut now = reach(root, cli, &would)?;
            let marked = rendered::by_mark(root, cli);
            for name in &marked {
                now.insert(name.clone(), reached(root, cli, name)?);
            }
            let known = record.get(cli);
            for (name, state) in &now {
                let Some(state) = state.as_ref().filter(|_| !is_note(name)) else { continue };
                let changes = would.get(name).is_some_and(|after| after.as_ref() != Some(state));
                let strange = match known.map(|known| known.get(name)) {
                    // One that no render of now makes, and has its mark, may be of anybody.
                    None | Some(None) => changes || marked.contains(name) && !would.contains_key(name),
                    Some(Some(digest)) => digest != state,
                };
                // A role of SMFF that leaves is as its inventory says.
                if strange && !name.starts_with(ROLES) {
                    edited.insert(name.clone(), state.clone());
                }
            }
            before.extend(now);
        }
        for name in record.values().flat_map(BTreeMap::keys).filter(|name| !before.contains_key(*name)).collect::<Vec<_>>() {
            before.insert(name.clone(), mark(root, name, true)?.unwrap_or(None));
        }
        before.retain(|name, _| !is_note(name));
        Ok(Self { clis, edited, before })
    }

    pub fn json(&self) -> Value {
        let edited = self.edited.iter().map(|(name, state)| (name.clone(), text(state))).collect();
        object([("clis", list(&self.clis)), ("edited", Value::Dict(edited))])
    }

    pub fn lines(&self) -> Vec<String> {
        let clis = if self.clis.is_empty() { "nothing: no agent CLI is rendered here".into() } else { self.clis.join(", ") };
        let edited = self.edited.keys().map(|name| {
            format!("  edited   {name}  (generated, and changed by somebody: the render replaces it; update-restore returns it)")
        });
        [format!("  render   {clis}")].into_iter().chain(edited).collect()
    }

    /// What the render of an update did, and whether what is there now can be used.
    pub fn said(&self, root: &Path, journal: &Journal) -> [(String, Value); 2] {
        let updated: BTreeSet<&str> = journal.actions.iter().map(|one| one.path.as_str()).collect();
        let changed: Vec<&Change> = journal.generated.iter().filter(|one| !is_note(&one.path)).collect();
        let replaced = changed.iter().filter(|Change { path, before, .. }| {
            let known = self.before.contains_key(path) || updated.contains(path.as_str()) || path.starts_with(ROLES);
            before.is_some() && (self.edited.contains_key(path) || !known)
        });
        let (accepted, said) = match inventory::describe(root, root) {
            Ok(said) => (true, said),
            Err(error) => (false, error.to_string()),
        };
        [
            (
                "rendered".into(),
                object([
                    ("clis", list(&self.clis)),
                    ("changed", list(changed.iter().map(|one| &one.path))),
                    ("replaced", list(replaced.map(|one| &one.path))),
                ]),
            ),
            ("version".into(), object([("accepted", Value::Bool(accepted)), ("said", text(said))])),
        ]
    }
}

pub struct Render<'a> {
    pub chosen: &'a Chosen,
    pub lock: &'a Lock,
}

impl Render<'_> {
    /// Render each CLI. Also when it fails, the journal says what the renders changed.
    pub fn run(&self, root: &Path, journal: &mut Journal, signals: &Signals) -> Found<()> {
        put(&mut journal.document, "clis", list(&self.chosen.clis));
        journal.clis.clone_from(&self.chosen.clis);
        journal.snapshot = Some(Vec::new());
        let mut wrote = BTreeMap::new();
        let done = self.chosen.clis.iter().try_for_each(|cli| {
            signals.proceed()?;
            self.prepare(root, cli, journal, &mut wrote)?;
            door::render(self.lock, cli).map_err(|error| Trouble::Other(format!("the render of {cli} failed: {error}")))
        });
        let noted = changes(root, journal, &wrote).and_then(|changes| {
            put(&mut journal.document, "generated", Journal::list(&changes));
            journal.document.retain(|(name, _)| name != "snapshot");
            (journal.generated, journal.snapshot) = (changes, None);
            journal.become_stage(root, Stage::Started)
        });
        done.and(noted)
    }

    /// Just before the render of a CLI: what it may touch is still what was seen, and there is a copy of it. Its journal says so before.
    fn prepare(&self, root: &Path, cli: &str, journal: &mut Journal, wrote: &mut BTreeMap<String, State>) -> Found<()> {
        let would = would(root, cli, None)?;
        let updated: BTreeSet<&str> = journal.actions.iter().map(|one| one.path.as_str()).collect();
        // The journal keeps its own until this one is whole: what fails here is given back by it.
        let mut snapshot = journal.snapshot.clone().unwrap_or_default();
        let mut new = Vec::new();
        for (name, state) in reach(root, cli, &would)? {
            let copied = snapshot.iter().find(|(known, _)| *known == name).map(|(_, state)| state);
            let seen = match copied {
                Some(copied) => Some(wrote.get(&name).unwrap_or(copied)),
                None => self.chosen.before.get(&name).filter(|_| !updated.contains(name.as_str())),
            };
            if !is_note(&name) && seen.is_some_and(|seen| *seen != state) {
                return refuse!("{name} changed after planning");
            }
            let is_replaced = state.is_some() && would.get(&name).is_some_and(|after| *after != state);
            if seen.is_none() && is_replaced && !is_note(&name) && !name.starts_with(ROLES) && !updated.contains(name.as_str()) {
                return refuse!("the plan did not say that {name} would be replaced: move it to another place");
            }
            if copied.is_none() {
                match &state {
                    Some(state) => write::copy(root, &name, &format!("{}/generated/{name}", journal.place()), state, || Ok(()))?,
                    None => new.push(name.clone()),
                }
                snapshot.push((name, state));
            }
        }
        journal.folders.extend(missing_folders(root, new.iter().map(String::as_str))?);
        journal.folders.sort();
        journal.folders.dedup();
        put(&mut journal.document, "folders", list(&journal.folders));
        let copies = snapshot.iter().map(|(name, was)| (name.clone(), maybe(was))).collect();
        put(&mut journal.document, "snapshot", Value::Dict(copies));
        journal.snapshot = Some(snapshot);
        wrote.extend(would);
        journal.become_stage(root, Stage::Started)
    }
}

/// What the renders changed. A file that is neither as before nor as a render leaves it is of somebody: undoing sees it as edited, or does
/// not know of it if no render touched it.
fn changes(root: &Path, journal: &Journal, wrote: &BTreeMap<String, State>) -> Found<Vec<Change>> {
    let mut found = Vec::new();
    for (name, was) in journal.snapshot.iter().flatten() {
        let now = mark(root, name, true)?.unwrap_or(None);
        let after = if is_note(name) { Some(&now) } else { wrote.get(name) };
        if let Some(after) = after.filter(|_| now != *was) {
            found.push(Change { path: name.clone(), before: was.clone(), after: after.clone() });
        }
    }
    found.sort_by(|one, two| one.path.cmp(&two.path));
    Ok(found)
}
