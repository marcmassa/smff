//! What a folder is: a project or not, what it lacks, what Git would run in it, and what can be done with it.
use base::error::{Found, Trouble};
use base::files::{LIST, MANIFEST, entries, inside, is_folder, is_there, join, load, read_bytes};
use base::git::runs_program;
use base::json::Value;
use base::text::{decoded, from_system, path, shown, visible};
use kernel::inventory::INVENTORY;
use kernel::pending::{BRIEF, FEATURES, SECTIONED, is_new, of_document, of_features};

use crate::hide;
use crate::list::{alike, listed, same};
use crate::notes::Notes;
use crate::patience::{ask, within};
use crate::place::{is_project, place, up};
use crate::repository::{self, Clone, related};
use crate::values::{count, dict, maybe, text, which, whole};

const SKELETONS: &str = ".agents/skeletons";
const TEXT: u64 = 1_000_000;
/// Places to write that are shown.
const PLACES: usize = 20;
const MANY: usize = 100;

#[derive(Clone, Copy, PartialEq)]
pub(crate) enum Is {
    Listed,
    Worktree,
    Smff,
    Old,
    Half,
    Project,
    Inside,
    Nothing,
}

/// The word of each `Is`, in its order.
const WORDS: [&str; 8] = ["listed", "worktree", "smff", "old", "half", "project", "inside", "none"];

/// The fields of the answer.
pub(crate) const FIELDS: [&str; 11] =
    ["folder", "shown", "is", "of", "why", "left", "programs", "hooks", "command", "can", "place"];

/// What is said of a folder.
pub(crate) struct Seen {
    pub folder: String,
    pub is: Is,
    pub of: Option<String>,
    pub why: Option<String>,
    pub command: Option<String>,
    pub origin: Option<String>,
    can: bool,
    left: Value,
    programs: Value,
    hooks: Value,
    place: Value,
}

impl Seen {
    pub fn value(&self) -> Value {
        dict([
            ("folder", text(&self.folder)),
            ("shown", text(visible(&self.folder, false))),
            ("is", text(WORDS[self.is as usize])),
            ("of", maybe(self.of.as_deref())),
            ("why", maybe(self.why.as_deref())),
            ("left", self.left.clone()),
            ("programs", self.programs.clone()),
            ("hooks", self.hooks.clone()),
            ("command", maybe(self.command.as_deref())),
            ("can", maybe(self.can.then_some("add"))),
            ("place", self.place.clone()),
        ])
    }
}

/// The same fields for a folder that could not be looked at.
pub(crate) fn failed(folder: Option<&str>, name: Option<&str>, why: &str) -> Value {
    let shown = name.map(|name| visible(name, false));
    dict(FIELDS.map(|field| {
        let value = match field {
            "folder" => maybe(folder),
            "shown" => maybe(shown.as_deref()),
            "why" => text(why),
            _ => Value::Null,
        };
        (field, value)
    }))
}

/// `smff` is the copy of SMFF that looks.
pub(crate) fn look(named: &str, smff: &str) -> Found<Value> {
    let real = match place(named) {
        Ok(real) => real,
        Err((real, why)) => return Ok(failed(real.as_deref(), real.as_deref(), why)),
    };
    Ok(seen(&real, smff, listed()?, true).value())
}

/// `clones`: whether to look for the project of the list that it is a clone of.
pub(crate) fn seen(real: &str, smff: &str, list: Vec<String>, clones: bool) -> Seen {
    let mut notes = Notes::default();
    let known = repository::known(if clones { list.clone() } else { Vec::new() });
    let root = [real.to_string()];
    let mut manifest = notes.attempt(MANIFEST, load(&join(real, MANIFEST), &root));
    if manifest.as_ref().is_some_and(|found| found.dict().is_none()) {
        notes.add(MANIFEST, "it is not an object of JSON");
        manifest = None;
    }
    let git = repository::of(real, &mut notes);
    let (is, mut of, left) = kind(real, smff, list, git.tree, manifest.as_ref(), &mut notes);
    let can = matches!(is, Is::Smff | Is::Old | Is::Half | Is::Project);
    if can && clones {
        of = source((real.into(), git.origin.clone()), known.answers(), &mut notes);
    }
    let command = command(real, smff, is, of.as_deref(), &mut notes);
    let mut programs: Option<Vec<Value>> = git.settings.map(|all| {
        let runs = all.into_iter().filter(|(name, value)| runs_program(name, value));
        runs.map(|(name, value)| dict([("name", text(hide::setting(&name))), ("value", text(hide::setting(&value)))])).collect()
    });
    let mut hooks: Option<Vec<Value>> = git.hooks.map(|all| all.into_iter().map(Value::Text).collect());
    for (what, all) in [("settings", &mut programs), ("hooks", &mut hooks)] {
        if let Some(all) = all.as_mut().filter(|all| all.len() > MANY) {
            notes.add(".git", &format!("{} more {what} are not shown", all.len() - MANY));
            all.truncate(MANY);
        }
    }
    let list = |all: Option<Vec<Value>>| all.map_or(Value::Null, Value::List);
    let place = which(real).map_or(Value::Null, |(disk, number)| Value::List(vec![whole(disk), whole(number)]));
    Seen {
        folder: real.into(),
        is,
        of,
        why: notes.why(),
        command,
        origin: git.origin,
        can,
        left: left.unwrap_or(Value::Null),
        programs: list(programs),
        hooks: list(hooks),
        place,
    }
}

type Kind = (Is, Option<String>, Option<Value>);

/// The first that fits.
fn kind(real: &str, smff: &str, list: Vec<String>, tree: Option<String>, manifest: Option<&Value>, notes: &mut Notes) -> Kind {
    if manifest.is_some() {
        for name in [INVENTORY, SKELETONS] {
            if let Err(error) = inside(&join(real, name), &[real.into()]) {
                notes.add(name, &error.why());
                return (Is::Nothing, None, None);
            }
        }
    }
    if is_listed(real, list, notes) {
        return (Is::Listed, None, None);
    }
    if tree.is_some() {
        return (Is::Worktree, tree, None);
    }
    if let Some(manifest) = manifest {
        return match is_there(&join(real, INVENTORY)) {
            Ok(false) if is_folder(&join(real, SKELETONS)).unwrap_or(false) => (Is::Smff, None, None),
            Ok(false) => (Is::Old, None, None),
            Ok(true) => {
                let left = left(real, smff, manifest, notes);
                (if left.is_some() { Is::Half } else { Is::Project }, None, left)
            }
            Err(error) => {
                notes.add(INVENTORY, &error.why());
                (Is::Nothing, None, None)
            }
        };
    }
    for above in up(real).skip(1) {
        if notes.attempt(above, is_project(above)) == Some(true) {
            return (Is::Inside, Some(above.into()), None);
        }
    }
    (Is::Nothing, None, None)
}

fn is_listed(real: &str, list: Vec<String>, notes: &mut Notes) -> bool {
    // The disk of another one with its name may not answer.
    let near: Vec<String> = list.into_iter().filter(|one| alike(one, real)).collect();
    let (names, folder) = (near.clone(), real.to_string());
    let answers = ask(near, move |one| same(&one, &folder)).answers();
    if answers.contains(&Some(true)) {
        return true;
    }
    for (name, _) in names.iter().zip(&answers).filter(|(_, said)| said.is_none()) {
        notes.add(&visible(name, false), "it is in the list and does not answer: whether it is this folder is not known");
    }
    false
}

/// The project of the list of which it is another clone.
fn source(one: Clone, known: Vec<Option<Clone>>, notes: &mut Notes) -> Option<String> {
    let silent = known.iter().filter(|said| said.is_none()).count();
    let known: Vec<Clone> = known.into_iter().flatten().collect();
    let found = within(move || known.iter().find(|other| related(&one, other)).map(|(folder, _)| folder.clone()));
    if silent > 0 && !matches!(found, Some(Some(_))) {
        notes.add("the list", &format!("{silent} of its projects did not answer: whether this is a copy of one is not known"));
    } else if found.is_none() {
        notes.add("the list", "a disk does not answer: whether this is a copy of one of its projects is not known");
    }
    found.flatten()
}

fn command(real: &str, smff: &str, is: Is, of: Option<&str>, notes: &mut Notes) -> Option<String> {
    let released = is_folder(&join(smff, SKELETONS)).unwrap_or(false) && !is_there(&join(smff, INVENTORY)).unwrap_or(true);
    let from = || shown(smff).filter(|_| released).unwrap_or_else(|| "<smff>".into());
    match is {
        Is::Smff | Is::Old => Some(format!("bash {}/.agents/bootstrap.sh update-adopt {}", from(), shown(real)?)),
        Is::Nothing if !is_there(&join(real, MANIFEST)).unwrap_or(true) => {
            Some(format!("Read .agents/INSTALL.md of {} and install SMFF in this project.", from()))
        }
        Is::Worktree => {
            let of = of?.to_string();
            let name = visible(&of, false);
            match within(move || is_project(&of).unwrap_or(false)) {
                Some(true) => return None,
                Some(false) => (),
                None => notes.add(&name, "the project of this worktree does not answer"),
            }
            Some(format!("bash {}/.agents/bootstrap.sh panel --add {}", shown(smff)?, shown(real)?))
        }
        _ => None,
    }
}

/// What is left of an installation, by the rule of `brief`. None when nothing is, or when it cannot be known: `notes` says it.
fn left(real: &str, smff: &str, manifest: &Value, notes: &mut Notes) -> Option<Value> {
    let has = |name: &str| manifest.get(name).is_some_and(Value::is_true);
    let said = |what: &str, number: usize, places: Vec<Value>| {
        dict([("what", text(what)), ("count", count(number)), ("places", Value::List(places))])
    };
    if has("_template_subagents_examples") {
        return Some(said(if has("subagents") { "examples" } else { "roles" }, 0, Vec::new()));
    }
    if !has("subagents") {
        return None;
    }
    let (before, root) = (notes.count(), [real.to_string()]);
    let steering = notes.attempt("steering", entries(real, "steering", &root)).unwrap_or_default();
    let steering = steering.into_keys().filter(|name| name.ends_with(".md")).map(|name| format!("steering/{name}"));
    let names = [BRIEF, "README.md", "DESIGN.md"].map(String::from).into_iter().chain(steering).chain([FEATURES.into()]);
    let mut found = Vec::new();
    // Each one is read once: what is shown is what was looked at.
    for name in names {
        let limit = if name == FEATURES { LIST } else { TEXT };
        let Some(bytes) = notes.attempt(&name, read_bytes(&join(real, &name), limit, &root)) else { continue };
        if let Some(places) = notes.attempt(&name, places(&name, &bytes)) {
            found.extend(places.into_iter().map(|(line, what)| (name.clone(), line, what)));
        }
    }
    notes.attempt(INVENTORY, read_bytes(&join(real, INVENTORY), LIST, &root));
    if notes.count() > before {
        return None;
    }
    let new = match is_new(&path(real), &path(smff)) {
        Err(Trouble::Other(_)) => false, // an inventory that nobody can read: `init` and `check` refuse it
        said => notes.attempt("what is left to write", said)?,
    };
    if !new || found.is_empty() {
        return None;
    }
    let one = |(name, line, what): &(String, usize, String)| {
        Value::List(vec![text(hide::note(name)), count(*line), text(hide::note(what))])
    };
    Some(said("places", found.len(), found.iter().take(PLACES).map(one).collect()))
}

fn places(name: &str, bytes: &[u8]) -> Found<Vec<(usize, String)>> {
    let lines = |text: &str| text.replace("\r\n", "\n").replace('\r', "\n");
    if name == FEATURES {
        return of_features(&lines(&kernel::python::utf8(bytes.to_vec())?));
    }
    Ok(of_document(&from_system(lines(&decoded(bytes)).as_bytes()), SECTIONED.contains(&name)))
}

/// The folder that `.harness/review-copy.json` says that this one is a copy of.
pub(crate) fn marked(here: &str) -> Option<String> {
    let said = load(&join(here, ".harness/review-copy.json"), &[here.into()]).ok()?;
    let source = said.text()?;
    (source.starts_with('/') && crate::place::usable(source)).then(|| source.into())
}
