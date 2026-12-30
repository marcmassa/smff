//! `clean`: takes away what the renders of other CLIs made. It deletes only what is as recorded or as a render writes it now (S4).
//! What was changed stays or is moved aside, and nothing is touched through a link.
use std::collections::{BTreeMap, BTreeSet};

use base::digest::sha256;
use base::error::{Found, wrong};
use base::files::MANIFEST;
use kernel::look::entry;
use kernel::safe_fs::{self, Kind, Name};

use crate::adapters::{self, CLIS};
use crate::context::{self, Context};
use crate::disk::{self, Lock};
use crate::owned::{blocked, generated};
use crate::project::{Project, list};
use crate::record::{Files, Record};
use crate::{say, warn};

const CHANGED: &str = "changed since it was generated";
/// Said in one line when all of it goes.
const WHOLE: [&str; 2] = [".gemini", ".claude"];

/// Where a render of any version left files: each place, and what is directly in it.
fn folders(cli: &str) -> &'static [&'static str] {
    match cli {
        "opencode" => &["opencode.json"],
        "gemini-cli" => &["GEMINI.md", ".gemini", ".gemini/commands"],
        "claude-code" => &["CLAUDE.md", ".claude", ".claude/agents", ".claude/commands", ".claude/workflows"],
        "cursor" => &[".cursor", ".cursor/rules", ".cursor/commands"],
        "codex" => &[".codex", ".codex/prompts"],
        "antigravity" => &[".agents/hooks.json"],
        _ => &[],
    }
}

/// The CLIs that stay: those that are named; or with `--all` none; or those of the manifest.
fn staying(project: &Project, words: &[&str]) -> Found<Vec<String>> {
    if let Some(word) = words.iter().find(|word| word.starts_with('-') && **word != "--all") {
        return wrong(format!("unknown clean option: {word}"));
    }
    let named: Vec<String> = words.iter().filter(|word| **word != "--all").map(|word| (*word).to_owned()).collect();
    if !named.is_empty() || words.contains(&"--all") {
        for name in named.iter().filter(|name| !CLIS.contains(&name.as_str())) {
            warn(&format!("WARN: {name} is no CLI that SMFF renders for; there are: {}", CLIS.join(", ")));
        }
        return Ok(named);
    }
    let mut found = Vec::new();
    for name in list(&project.manifest, "target_clis")? {
        let Some(name) = name.text() else { return wrong(format!("{MANIFEST}: target_clis has what is not a name")) };
        found.push(name.to_owned());
    }
    if found.iter().all(String::is_empty) {
        return wrong(format!(
            "no target_clis declared in {MANIFEST} and no CLI arguments given, and it would delete all.\n\
             Usage: ./.agents/bootstrap.sh clean [cli...] | clean --all"
        ));
    }
    Ok(found)
}

pub fn clean(lock: &Lock, words: &[&str]) -> Found<u8> {
    of(lock, &Project::open(&lock.place)?, words)
}

/// By the manifest that `project` has, which may be one that is not written yet.
pub fn of(_: &Lock, project: &Project, words: &[&str]) -> Found<u8> {
    let keep = staying(project, words)?;
    let record = Record::load(project);
    let mut after = record.clone();
    // Of one that is not there any more there is nothing to remember.
    after.kept.retain(|name, _| is_there(project, name));
    // A manifest that cannot be rendered does not stop it: then the record and the header of each file say what is generated.
    let context = context::build(project)
        .inspect_err(|error| warn(&format!("WARN: a render is not possible, so clean goes by the record: {error}")))
        .ok();
    let (mut removed, mut notes) = (Vec::new(), Vec::new());
    for cli in CLIS.into_iter().filter(|cli| !keep.iter().any(|name| name == cli)) {
        let known = record.clis.get(cli);
        let whole: Vec<&str> = WHOLE.into_iter().filter(|folder| is_there(project, folder)).collect();
        let mut one = Cleaning {
            project,
            known: known.cloned().unwrap_or_default(),
            made: context.as_ref().map(|context| made(project, context, cli, &record.of(cli))).unwrap_or_default(),
            gone: Vec::new(),
            stays: BTreeMap::new(),
            still: Files::new(),
        };
        let names = one.names(cli);
        for name in &names {
            one.take(name, &mut after.kept, &mut notes);
        }
        let went = |name: &String| {
            let folder = whole.iter().find(|folder| name.strip_prefix(**folder).is_some_and(|rest| rest.starts_with('/')));
            folder.filter(|folder| !is_there(project, folder)).map_or_else(|| name.clone(), |folder| (*folder).to_owned())
        };
        for name in one.gone.iter().map(went) {
            if !removed.contains(&name) {
                removed.push(name);
            }
        }
        let left = one.left(&names);
        if known.is_some() || !one.gone.is_empty() || !left.is_empty() {
            after.clis.insert(cli.into(), one.still);
        }
        notes.extend(left);
    }
    if after != record {
        after.save(project);
    }
    if removed.is_empty() {
        say("nothing to clean");
    }
    removed.iter().for_each(|name| say(&format!("removed: {name}")));
    notes.iter().for_each(|line| say(line));
    Ok(0)
}

/// Whether a name is there, a link too. What cannot be looked at is taken as there.
fn is_there(project: &Project, name: &str) -> bool {
    !matches!(entry(&project.root.join(base::text::path(name))), Ok(None))
}

/// What a render of that CLI writes now.
fn made(project: &Project, context: &Context, cli: &str, known: &Files) -> BTreeMap<String, Vec<u8>> {
    if !is_there(project, &format!(".agents/adapters/{cli}")) {
        return BTreeMap::new();
    }
    match adapters::plan(project, context, cli, known) {
        Ok(plan) => plan.files.into_iter().collect(),
        Err(error) => {
            warn(&format!("WARN: {cli} cannot be rendered, so clean goes by the record: {error}"));
            BTreeMap::new()
        }
    }
}

struct Cleaning<'a> {
    project: &'a Project,
    known: Files,
    made: BTreeMap<String, Vec<u8>>,
    gone: Vec<String>,
    /// Why a file stays.
    stays: BTreeMap<String, String>,
    /// What the record goes on naming.
    still: Files,
}

impl Cleaning<'_> {
    /// All that may be generated.
    fn names(&self, cli: &str) -> BTreeSet<String> {
        let mut found: BTreeSet<String> = self.made.keys().chain(self.known.keys()).cloned().collect();
        for place in folders(cli) {
            found.insert((*place).into());
            // A link or a file has nothing in it; a folder that cannot be read is named with what stays.
            let inside = Name::new(place).and_then(|place| safe_fs::list(&self.project.root, &place)).unwrap_or_default();
            found.extend(inside.into_iter().map(|(name, _)| format!("{place}/{name}")));
        }
        found
    }

    fn take(&mut self, name: &str, theirs: &mut Files, notes: &mut Vec<String>) {
        let root = &self.project.root;
        // A link, or a folder: it is named with what stays.
        if matches!(blocked(self.project, name), Ok(Some(_))) {
            return;
        }
        let known = self.known.get(name);
        let read = Name::new(name).and_then(|place| Ok((safe_fs::read(root, &place, None)?, place)));
        let (data, place) = match read {
            Ok((Some(data), place)) => (data, place),
            Ok((None, _)) => return,
            Err(error) => {
                self.stays.insert(name.into(), format!("it cannot be read: {error}"));
                self.still.extend(known.map(|digest| (name.to_owned(), digest.clone())));
                return;
            }
        };
        let (made, digest) = (self.made.get(name), sha256(&data));
        if known.is_none() && (theirs.contains_key(name) || !generated(name, &data, made.map(Vec::as_slice))) {
            return;
        }
        // Empty, or the beginning of what a render writes: a render was killed there, and nothing in it can be lost.
        let cut = data.is_empty() || made.is_some_and(|made| made.starts_with(&data));
        if known.is_some_and(|known| *known != digest) && !cut {
            self.stays.insert(name.into(), CHANGED.into());
            theirs.insert(name.into(), digest);
            return;
        }
        let done = if known.is_none() && made != Some(&data) {
            // Its header says that it is generated, but it may have an edit (S3).
            disk::set_aside(root, name).map(|to| {
                notes.push(format!("moved: {name} to {to} (it is generated, and it is not what a render writes now)"));
            })
        } else {
            safe_fs::remove(root, &place)
        };
        match done {
            Ok(()) => {
                self.gone.push(name.into());
                // One that cannot be deleted is an empty folder: nothing is lost.
                let _ = safe_fs::remove_empty_parents(root, &place);
            }
            Err(error) => {
                self.stays.insert(name.into(), format!("it cannot be deleted: {error}"));
                self.still.insert(name.into(), digest);
            }
        }
    }

    /// A line for all that is still in the places of the CLI. A folder where nothing generated goes is one name.
    fn left(&self, names: &BTreeSet<String>) -> Vec<String> {
        let mut inner: BTreeSet<&str> = names.iter().map(String::as_str).collect();
        inner.extend(names.iter().flat_map(|name| name.match_indices('/').map(|(end, _)| &name[..end])));
        // `.agents/` is of SMFF, and not a place of a CLI: only the file there.
        let top = |name: &&str| if name.starts_with(".agents") { names.contains(*name) } else { !name.contains('/') };
        let mut found = Vec::new();
        for name in inner.iter().copied().filter(top) {
            self.look(name, &inner, &mut found);
        }
        found
    }

    fn look(&self, name: &str, inner: &BTreeSet<&str>, found: &mut Vec<String>) {
        let there = match entry(&self.project.root.join(base::text::path(name))) {
            Ok(None) => return,
            Ok(Some(there)) => there,
            Err(error) => return found.push(format!("kept: {name} (it cannot be looked at: {error})")),
        };
        if there.is_symlink() {
            return found.push(format!("kept: {name} (a link)"));
        }
        let inside: Found<Vec<(String, Kind)>> = Name::new(name).and_then(|place| safe_fs::list(&self.project.root, &place));
        if there.is_dir()
            && inner.contains(name)
            && let Ok(inside) = inside
        {
            return inside.iter().for_each(|(file, _)| self.look(&format!("{name}/{file}"), inner, found));
        }
        let why = self.stays.get(name).map_or("not generated", String::as_str);
        found.push(format!("kept: {name}{} ({why})", if there.is_dir() { "/" } else { "" }));
    }
}
