//! The record of the framework that a project has installed, and how far its files are from a release, by the rules of
//! `update-plan` (`.agents/lib/inventory.py`, `update.py` and `update_modules.py`). It only reads.
use std::collections::{BTreeMap, BTreeSet};
#[path = "conflicts.rs"]
mod conflicts;
pub(crate) use conflicts::Conflict;

use crate::catalogue::{Module, catalogue, owner};
use crate::digest::sha256;
use crate::files::{MANIFEST, blocked, is_file, is_link, is_there, join, load as read, real};
use crate::json::{Json, Value};
use crate::text::quoted;
use crate::trouble::{Found, Trouble, wrong};

pub const INVENTORY: &str = ".harness/installed.json";
const VERSIONS: &str = ".agents/schemas/versions.json";
const LEGACY: &str = "legacy";

/// A file of the framework. Without a digest, it is not known whether the project changed it.
#[derive(Clone, Debug, PartialEq)]
pub struct Entry {
    sha256: Option<String>,
    // A catalogue accepted for replacement together with the Rust launcher.
    // It is not a baseline for removal.
    accepted: Option<String>,
    is_seed: bool,
}

pub struct Inventory {
    version: String,
    pub files: BTreeMap<String, Entry>,
    conflicts: BTreeSet<String>,
}

/// A value as Python writes it.
pub(crate) fn written(value: Option<&Value>) -> String {
    match value {
        None | Some(Value::Null) => "None".into(),
        Some(Value::Bool(said)) => if *said { "True" } else { "False" }.into(),
        Some(Value::Text(said)) => quoted(said),
        Some(Value::List(items)) => {
            let items: Vec<_> = items.iter().map(|one| written(Some(one))).collect();
            format!("[{}]", items.join(", "))
        }
        Some(Value::Dict(items)) => {
            let items: Vec<_> = items.iter().map(|(key, one)| format!("{}: {}", quoted(key), written(Some(one)))).collect();
            format!("{{{}}}", items.join(", "))
        }
        Some(Value::Float(number)) if !number.is_finite() => number.to_string().to_lowercase(),
        Some(said) => said.to_json(),
    }
}

fn version_key(said: Option<&Value>) -> Found<[u64; 3]> {
    let parts: Option<Vec<u64>> = said.and_then(Value::text).and_then(|text| {
        let is_number = |part: &str| !part.is_empty() && part.bytes().all(|one| one.is_ascii_digit());
        text.split('.').map(|part| is_number(part).then(|| crate::text::number(part))).collect()
    });
    match parts.as_deref() {
        Some(&[one, two, three]) => Ok([one, two, three]),
        _ => wrong(format!("not a framework version: {}", written(said))),
    }
}

/// The formats and the versions that this framework supports.
struct Declared(Value);

impl Declared {
    fn of(home: &str) -> Found<Self> {
        let said = read(&join(home, VERSIONS), &[real(home)])?;
        match version_key(said.get("framework_version")) {
            Ok(_) => Ok(Declared(said)),
            Err(_) => wrong("versions.json framework_version must be MAJOR.MINOR.PATCH"),
        }
    }

    fn version(&self) -> Option<&Value> {
        self.0.get("framework_version")
    }

    /// Refuses a version of a format that is not known, with those that are and the way forward.
    fn require(&self, kind: &str, value: Option<&Value>) -> Found<()> {
        let supported = self.0.get("formats").and_then(|formats| formats.get(kind)?.get("supported")?.list()).unwrap_or_default();
        if value.is_some_and(|value| !matches!(value, Value::Bool(_)) && supported.contains(value)) {
            return Ok(());
        }
        let all: Vec<String> = supported.iter().map(|one| written(Some(one))).collect();
        wrong(format!(
            "unsupported {kind} format_version {}; this framework ({}) supports {}. Update the framework, or migrate the file, \
             before changing anything.",
            written(value),
            self.version().and_then(Value::text).unwrap_or_default(),
            all.join(", ")
        ))
    }
}

/// A relative path that is written in the only way there is: any other is refused.
fn plain_path(relative: &str) -> Found<()> {
    if crate::files::plain_path(relative) {
        Ok(())
    } else {
        wrong(format!("inventory path must be a plain relative path: {}", quoted(relative)))
    }
}

fn entry(said: &Value) -> Option<Entry> {
    said.dict()?;
    let is_seed = match said.get("ownership").and_then(Value::text) {
        Some("seed") => true,
        Some("framework") => false,
        _ => return None,
    };
    let sha256 = match said.get("sha256") {
        None | Some(Value::Null) => None,
        Some(digest) => Some(digest.text().filter(|digest| digest.len() == 64 && crate::events::is_commit(digest))?.to_string()),
    };
    let accepted = said.get("accepted").map(|value| value.text().unwrap_or_default().to_owned());
    Some(Entry { sha256, accepted, is_seed })
}

/// The record of an installation, or None without one. `home`: the framework that reads it.
pub fn load(root: &str, home: &str) -> Found<Option<Inventory>> {
    let place = join(root, INVENTORY);
    if is_link(&place) {
        return wrong(format!("{INVENTORY} must not be a symlink"));
    }
    if !is_file(&place) {
        return Ok(None);
    }
    let bytes = crate::files::read_bytes(&place, crate::files::LIST, &[real(root)])?;
    let said = crate::json::document(&bytes).map_err(|why| Trouble::Other(format!("{INVENTORY} is not valid JSON: {why}")))?;
    if said.dict().is_none() {
        return wrong(format!("{INVENTORY} must be an object"));
    }
    let declared = Declared::of(home)?;
    for (kind, name) in [("inventory", "format_version"), ("manifest", "manifest_format"), ("work_record", "work_record_format")]
    {
        declared.require(kind, said.get(name))?;
    }
    let installed = said.get("framework_version");
    if installed.and_then(Value::text) != Some(LEGACY) && version_key(installed)? > version_key(declared.version())? {
        return wrong(format!(
            "{INVENTORY} was written by framework {}, newer than this framework ({}); update the framework before changing anything",
            installed.and_then(Value::text).unwrap_or_default(),
            declared.version().and_then(Value::text).unwrap_or_default()
        ));
    }
    let Some(files) = said.get("files").and_then(Value::dict) else {
        return wrong(format!("{INVENTORY} files must be an object"));
    };
    let mut found = BTreeMap::new();
    for (relative, said) in files {
        plain_path(relative)?;
        let Some(entry) = entry(said) else { return wrong(format!("{INVENTORY} entry for {relative} is malformed")) };
        found.insert(relative.clone(), entry);
    }
    let conflicts = said
        .get("conflicts")
        .and_then(Value::list)
        .unwrap_or_default()
        .iter()
        .filter_map(Value::text)
        .map(str::to_string)
        .collect();
    Ok(Some(Inventory { conflicts, version: installed.and_then(Value::text).unwrap_or_default().into(), files: found }))
}

/// The paths of a record, in the order in which it has them.
pub fn files_of(root: &str, home: &str) -> Found<Option<Vec<String>>> {
    if load(root, home)?.is_none() {
        return Ok(None);
    }
    let said = read(&join(root, INVENTORY), &[real(root)])?;
    Ok(said.get("files").and_then(Value::dict).map(|files| files.iter().map(|(name, _)| name.clone()).collect()))
}

/// What an update would do with a file.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Action {
    /// Only a replacement or removal has an old blob to compare with main.
    Add,
    Replace,
    Remove,
    Conflict,
    /// Nothing, or only in the record.
    Leave,
}

fn decide(installed: Option<&Entry>, incoming: Option<&Entry>, current: Option<&str>) -> Action {
    let base = installed.and_then(|entry| entry.sha256.as_deref());
    let replacement = base.or_else(|| installed.and_then(|entry| entry.accepted.as_deref()));
    if installed.is_some_and(|entry| entry.is_seed) || incoming.is_some_and(|entry| entry.is_seed) {
        return Action::Leave; // a starter file is of the project from the beginning
    }
    match (incoming, current) {
        (None, None) => Action::Leave,
        (Some(new), current) if new.sha256.as_deref() == current => Action::Leave,
        (Some(_), None) if installed.is_none() => Action::Add,
        (Some(_), None) => Action::Conflict, // the project took it away
        (Some(_), Some(current)) if replacement == Some(current) => Action::Replace,
        (None, Some(current)) if base == Some(current) => Action::Remove,
        _ => Action::Conflict,
    }
}

/// The modules that a project selects; None: all of them.
pub(crate) fn selection(root: &str, modules: &[Module]) -> Found<Option<Vec<String>>> {
    let said = match read(&join(root, MANIFEST), &[real(root)]) {
        Err(Trouble::Missing(_)) => return Ok(None),
        Err(trouble) => return wrong(format!("{MANIFEST}: {trouble}")),
        Ok(said) if said.dict().is_none() => return wrong(format!("{MANIFEST} must be an object")),
        Ok(said) => said,
    };
    selected(&said, modules)
}

pub(crate) fn selected(said: &Value, modules: &[Module]) -> Found<Option<Vec<String>>> {
    let Some(chosen) = said.get("modules") else { return Ok(None) };
    let is_known = |one: &&Value| modules.iter().any(|module| one.text() == Some(&module.name));
    let names: Option<Vec<String>> = chosen.list().map(|all| all.iter().filter_map(Value::text).map(str::to_string).collect());
    let problem = match (chosen.list(), names) {
        (Some(all), Some(names)) => {
            let odd: Vec<String> = all.iter().filter(|one| !is_known(one)).map(|one| written(Some(one))).collect();
            if !odd.is_empty() {
                format!("names no module with {}", odd.join(", "))
            } else if names.iter().collect::<BTreeSet<_>>().len() != names.len() {
                "repeats a module".into()
            } else {
                let mut missing = Vec::new();
                for name in &names {
                    let module = modules.iter().find(|module| &module.name == name).unwrap();
                    for need in module.needs.iter().filter(|need| !names.contains(need)) {
                        missing.push(format!("{} without {}, which it needs", quoted(name), quoted(need)));
                    }
                }
                if missing.is_empty() {
                    return Ok(Some(names));
                }
                format!("has {}", missing.join(", "))
            }
        }
        _ => "is not a list".into(),
    };
    let valid: Vec<&str> = modules.iter().map(|module| &*module.name).collect();
    wrong(format!("\"modules\" in {MANIFEST} {problem}; valid modules: {}", valid.join(", ")))
}

/// The modules that the list of a project leaves out, by the catalogue of the release and never by that of the project.
fn left_out(root: &str, release: &str) -> Found<Vec<Module>> {
    let modules = catalogue(release)?;
    let Some(chosen) = selection(root, &modules)? else { return Ok(Vec::new()) };
    for module in chosen.iter().filter_map(|name| modules.iter().find(|module| module.name == *name)) {
        let absent: Vec<&str> = module.paths.iter().filter(|path| !is_there(&join(release, path))).map(String::as_str).collect();
        if !absent.is_empty() {
            let (name, absent) = (quoted(&module.name), absent.join(", "));
            return wrong(format!(
                "the release does not have the module {name}, which the project selects; missing files: {absent}"
            ));
        }
    }
    Ok(modules
        .into_iter()
        .map(|mut module| {
            if chosen.contains(&module.name) {
                module.name.clear(); // it still owns its paths
            }
            module
        })
        .collect())
}

/// What an update from a release would do with each file of a project, in the order of their paths.
pub fn plan(root: &str, release: &str, home: &str) -> Found<Vec<(String, Action)>> {
    actions(root, release, home, None)
}

pub(crate) fn different(root: &str, release: &str, home: &str) -> Found<Vec<Conflict>> {
    let mut conflicts = Vec::new();
    actions(root, release, home, Some(&mut conflicts))?;
    Ok(conflicts)
}

fn actions(root: &str, release: &str, home: &str, mut details: Option<&mut Vec<Conflict>>) -> Found<Vec<(String, Action)>> {
    let Some(installed) = load(root, home)? else {
        return wrong(format!("the project has no {INVENTORY}; run update-adopt first"));
    };
    let Some(incoming) = load(release, home)? else { return wrong(format!("the release has no {INVENTORY}")) };
    if installed.version != LEGACY {
        let declared = Declared::of(home)?;
        let minimum = declared.0.get("update_from").and_then(|from| from.get("minimum"));
        let [source, target] = [&installed.version, &incoming.version].map(|said| Value::Text(said.clone()));
        if version_key(Some(&source))? > version_key(Some(&target))? {
            return wrong(format!("refusing to downgrade from {} to {}", installed.version, incoming.version));
        }
        if version_key(Some(&source))? < version_key(minimum)? {
            let minimum = minimum.and_then(Value::text).unwrap_or_default();
            return wrong(format!("installed {} is older than the supported minimum {minimum}", installed.version));
        }
    }
    if let Some(update) = crate::open::journals::updates(root, true, false)?.into_iter().find(|item| item.started) {
        let name = update.name;
        return wrong(format!("interrupted update {name} must be restored first (update-restore)"));
    }
    let modules = left_out(root, release)?;
    let is_out = |path: &String| owner(path, &modules).is_some_and(|module| !module.name.is_empty());
    let shipped: BTreeMap<&String, &Entry> = incoming.files.iter().filter(|(path, _)| !is_out(path)).collect();
    let paths: BTreeSet<&String> = installed.files.keys().chain(shipped.keys().copied()).collect();
    let mut found = Vec::new();
    let roots = [real(root)];
    for relative in paths {
        let new = shipped.get(relative).copied();
        if new.is_some() && blocked(release, relative) {
            return wrong(format!("release file is not a regular file: {relative}"));
        }
        let is_theirs = new.is_none() && installed.files.get(relative).is_some_and(|file| file.is_seed);
        let unsafe_path = !is_theirs && blocked(root, relative);
        let place = join(root, relative);
        let current = if !unsafe_path && !is_theirs && is_file(&place) {
            Some(sha256(&crate::files::read_bytes(&place, 20_000_000, &roots)?))
        } else {
            None
        };
        let action = if unsafe_path { Action::Conflict } else { decide(installed.files.get(relative), new, current.as_deref()) };
        if action == Action::Conflict
            && let Some(details) = &mut details
        {
            let omitted = owner(relative, &modules).map(|m| m.name.as_str()).filter(|name| !name.is_empty());
            details.push(Conflict::of(
                relative,
                &installed,
                new,
                current.is_some(),
                unsafe_path.then(|| conflicts::obstruction(root, relative)),
                omitted,
            ));
        }
        found.push((relative.clone(), action));
    }
    Ok(found)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_file_is_behind_only_when_nobody_changed_it() {
        let file = |digest: &str| Entry { sha256: Some(digest.into()), accepted: None, is_seed: false };
        let (old, new, seed) = (file("a"), file("b"), Entry { is_seed: true, ..file("a") });
        let unknown = Entry { sha256: None, accepted: None, is_seed: false };
        let accepted = Entry { accepted: Some("a".into()), ..unknown.clone() };
        for (installed, incoming, current, action) in [
            (Some(&old), Some(&new), Some("a"), Action::Replace),
            (Some(&old), Some(&new), Some("b"), Action::Leave),
            (Some(&old), Some(&new), Some("c"), Action::Conflict),
            (Some(&old), Some(&new), None, Action::Conflict),
            (None, Some(&new), None, Action::Add),
            (None, Some(&new), Some("a"), Action::Conflict),
            (Some(&unknown), Some(&new), Some("a"), Action::Conflict),
            (Some(&accepted), Some(&new), Some("a"), Action::Replace),
            (Some(&accepted), None, Some("a"), Action::Conflict),
            (Some(&old), None, Some("a"), Action::Remove),
            (Some(&old), None, Some("c"), Action::Conflict),
            (Some(&unknown), None, Some("c"), Action::Conflict),
            (Some(&old), None, None, Action::Leave),
            (Some(&seed), None, Some("c"), Action::Leave),
            (Some(&seed), Some(&new), Some("c"), Action::Leave),
        ] {
            assert_eq!(decide(installed, incoming, current), action, "{installed:?} {incoming:?} {current:?}");
        }
    }

    #[test]
    fn only_a_plain_path_is_one_of_the_record() {
        assert!(plain_path("a/b.md").is_ok());
        for odd in ["", ".", "/a", "a//b", "a/./b", "../a", "a/..", "a/", "a\\b"] {
            assert!(plain_path(odd).is_err(), "{odd}");
        }
    }
}
