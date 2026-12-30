//! What an update would do, file by file. It is one value: `update-plan` shows it, its digest is what the person agrees to, and
//! `update-apply` makes it again in its turn and does exactly what it says. To make it writes nothing.

use crate::data::*;
use kernel::inventory::{self, LEGACY, version_key};
use kernel::optional::Module;

use crate::beside;
use crate::modules::{self, Selected};
use crate::release::{self, Entry};
use crate::rerender::Chosen;

/// Why a file that the release does not have goes.
pub const GOES: &str = "no longer shipped";
pub const OWNED: &str = "project-owned";
const ACCEPTED: &str = "accepted: it replaces yours, with a copy";

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Act {
    Add,
    Conflict,
    Current,
    Forget,
    Keep,
    Remove,
    Replace,
}

impl Act {
    pub fn word(self) -> &'static str {
        match self {
            Self::Add => "add",
            Self::Conflict => "conflict",
            Self::Current => "current",
            Self::Forget => "forget",
            Self::Keep => "keep",
            Self::Remove => "remove",
            Self::Replace => "replace",
        }
    }

    pub fn writes(self) -> bool {
        matches!(self, Self::Add | Self::Remove | Self::Replace)
    }
}

#[derive(Clone, Debug, PartialEq)]
pub struct Action {
    pub path: String,
    pub act: Act,
    pub reason: String,
    /// The digest that the file has; None when it is not there, or when `act` is a conflict because nobody may look at it.
    pub current: Option<String>,
    /// The digest that the release has; None when it does not have it.
    pub new: Option<String>,
}

pub struct Plan {
    pub from: Value,
    pub to: Value,
    pub actions: Vec<Action>,
    /// The files that go because the project left out their module, with that module. It is not in the digest.
    pub leaves: BTreeMap<String, String>,
    pub modules: Option<Selected>,
    /// With --render: the agent CLIs that are rendered again after the files.
    pub render: Option<Chosen>,
}

impl Plan {
    fn body(&self) -> Vec<(String, Value)> {
        let action = |one: &Action| {
            object([
                ("action", text(one.act.word())),
                ("current", maybe(&one.current)),
                ("new", maybe(&one.new)),
                ("path", text(&one.path)),
                ("reason", text(&one.reason)),
            ])
        };
        let mut body = dict([("actions", Value::List(self.actions.iter().map(action).collect())), ("from", self.from.clone())]);
        body.extend(self.modules.as_ref().map(|change| ("modules".into(), change.json())));
        body.extend(self.render.as_ref().map(|chosen| ("render".into(), chosen.json())));
        body.push(("to".into(), self.to.clone()));
        body
    }

    pub fn leaving(&self) -> BTreeSet<&str> {
        let names: Vec<&String> = match &self.modules {
            Some(change) => change.leave.iter().collect(),
            None => self.leaves.values().collect(),
        };
        names.into_iter().map(String::as_str).collect()
    }

    /// Those of them that a catalogue has.
    pub fn left<'a>(&self, all: &'a Catalogue) -> impl Iterator<Item = &'a Module> {
        let leaving = self.leaving();
        all.modules.iter().filter(move |module| leaving.contains(module.name.as_str()))
    }

    /// The same that the Python gives to the same plan.
    pub fn digest(&self) -> String {
        sha256(Value::Dict(self.body()).to_json().as_bytes())
    }

    pub fn json(&self, notes: &[String]) -> String {
        let mut all = self.body();
        if !notes.is_empty() {
            all.push(("notes".into(), list(notes)));
        }
        all.push(("plan_digest".into(), text(self.digest())));
        all.sort_by(|one, two| one.0.cmp(&two.0));
        Value::Dict(all).to_json()
    }

    pub fn lines(&self, notes: &[String]) -> Vec<String> {
        let mut lines = vec![format!("update {} -> {}", str_of(&self.from), str_of(&self.to))];
        for one in &self.actions {
            if one.act.writes() || one.act == Act::Conflict {
                lines.push(format!("  {:<8} {}  ({})", one.act.word(), one.path, one.reason));
            }
        }
        lines.extend(self.modules.iter().flat_map(Selected::lines));
        lines.extend(self.render.iter().flat_map(Chosen::lines));
        lines.push(summary(self.actions.iter().map(|one| one.act.word())));
        lines.extend_from_slice(notes);
        lines.push(format!("plan digest: {}", self.digest()));
        lines
    }

    pub fn of(&self, act: Act) -> impl Iterator<Item = &Action> {
        self.actions.iter().filter(move |one| one.act == act)
    }
}

/// What happens to a file that can be looked at. Only one that is as SMFF left it, or as it was when the person accepted the other,
/// is replaced or removed.
pub fn decide(installed: Option<&Entry>, new: Option<&Entry>, current: Option<&str>) -> (Act, &'static str) {
    let Some(new) = new else {
        let installed = installed.cloned().unwrap_or_default();
        return match current {
            _ if installed.seed => (Act::Keep, OWNED),
            None => (Act::Forget, "already absent"),
            Some(_) if installed.baseline.as_deref() == current => (Act::Remove, GOES),
            Some(_) => (Act::Conflict, "no longer shipped, but changed locally"),
        };
    };
    if new.seed || installed.is_some_and(|entry| entry.seed) {
        return (Act::Keep, "project-owned or starter file");
    }
    if current.is_some() && current == new.baseline.as_deref() {
        return (Act::Current, "already up to date");
    }
    let Some(Entry { baseline, accepted, .. }) = installed else {
        return if current.is_none() {
            (Act::Add, "new file")
        } else {
            (Act::Conflict, "a file of the project occupies this path")
        };
    };
    match (current, baseline, accepted) {
        (None, ..) => (Act::Conflict, "deleted locally"),
        (_, Some(baseline), _) if current == Some(baseline) => (Act::Replace, "unchanged since install"),
        (_, Some(_), _) => (Act::Conflict, "changed locally"),
        (.., None) => (Act::Conflict, "uncertain baseline (legacy adoption)"),
        (.., Some(accepted)) if current == Some(accepted) => (Act::Replace, ACCEPTED),
        _ => (Act::Conflict, "changed after it was accepted"),
    }
}

/// No way back to a lower version, nor a jump from one that is too old.
fn versions(from: &Value, to: &Value, smff: &Path) -> Found<()> {
    if from.text() == Some(LEGACY) {
        return Ok(());
    }
    if version_key(from)? > version_key(to)? {
        return refuse!("refusing to downgrade from {} to {}", str_of(from), str_of(to));
    }
    let declared = inventory::declared(smff)?;
    let Some(minimum) = declared.get("update_from").and_then(|said| said.get("minimum")) else {
        return wrong("versions.json does not say from which version an update can begin");
    };
    if version_key(from)? < version_key(minimum)? {
        return refuse!("installed {} is older than the supported minimum {}", str_of(from), str_of(minimum));
    }
    Ok(())
}

pub fn no_inventory<T>() -> Found<T> {
    refuse!("the project has no {INVENTORY}; run update-adopt first")
}

/// The inventory of a project, or what to do without one.
pub fn installed(root: &Path, smff: &Path) -> Found<Record> {
    Record::read(root, smff)?.map_or_else(no_inventory, Ok)
}

/// A project and the release that it would have.
pub struct Case<'a> {
    pub root: &'a Path,
    pub release: &'a Release,
    /// The checkout that asks, whose formats count.
    pub smff: &'a Path,
    pub installed: Record,
    /// The catalogue of the project. One that somebody broke says nothing, and stops no update: the release brings it whole.
    pub theirs: Option<Catalogue>,
}

impl<'a> Case<'a> {
    pub fn read(root: &'a Path, release: &'a Release, smff: &'a Path) -> Found<Self> {
        Ok(Self { root, release, smff, installed: installed(root, smff)?, theirs: release::catalogue(root).ok() })
    }
}

/// The plan of a project for a release. `names`: the modules of --modules.
pub fn plan(case: &Case, names: Option<&[String]>) -> Found<Plan> {
    let Case { root, release, smff, installed, theirs } = case;
    versions(&installed.version, &release.record.version, smff)?;
    inventory::check_manifest(root, smff)?;
    journal::refuse_unfinished(root)?;
    let (ours, shipped) = (&installed.files, &release.record.files);
    let out = modules::left_out(case, names, ours.keys().chain(shipped.keys()))?;
    let mut paths: Vec<&String> = ours.keys().chain(shipped.keys().filter(|path| !out.contains_key(*path))).collect();
    paths.sort();
    paths.dedup();

    let (mut actions, mut leaves) = (Vec::new(), BTreeMap::new());
    for path in paths {
        let (had, new) = (ours.get(path), shipped.get(path).filter(|_| !out.contains_key(path)));
        let (act, reason, current) = match state(root, path)? {
            State::Blocked(why) if new.is_some() || had.is_some_and(|entry| !entry.seed) => (Act::Conflict, why, None),
            now => {
                let current = if let State::File(digest) = now { Some(digest) } else { None };
                let (act, reason) = decide(had, new, current.as_deref());
                (act, reason, current)
            }
        };
        let blocked = current.is_none() && act == Act::Conflict && new.is_none();
        let mut reason = String::from(reason);
        if let Some(module) = out.get(path).filter(|_| matches!(act, Act::Remove | Act::Conflict) && !blocked) {
            // One that was of another module until now does not take this one away with it.
            let moved = theirs.as_ref().is_some_and(|theirs| !theirs.modules.is_empty() && owner(path, theirs) != Some(module));
            reason = if act == Act::Remove && moved {
                format!("not needed here: the module {module} has it now")
            } else {
                if act == Act::Remove {
                    leaves.insert(path.clone(), module.clone());
                }
                format!("module {module} not selected")
            };
        }
        let new = new.and_then(|entry| entry.baseline.clone());
        actions.push(Action { path: path.clone(), act, reason, current, new });
    }
    for place in 0..actions.len() {
        if actions[place].reason == ACCEPTED {
            actions.extend(beside::action(root, &actions[place])?);
        }
    }
    actions.sort_by(|one, two| one.path.cmp(&two.path));
    let (from, to) = (installed.version.clone(), release.record.version.clone());
    let mut plan = Plan { from, to, actions, leaves, modules: None, render: None };
    if let Some(names) = names {
        plan.modules = Some(Selected::look(case, names, &mut plan)?);
    }
    Ok(plan)
}
