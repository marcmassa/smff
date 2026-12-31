//! The record of the framework that a project has installed, and how far its files are from a release, by the rules of
//! `update-plan`. It only reads.
use std::collections::{BTreeMap, BTreeSet};
#[path = "conflicts.rs"]
mod conflicts;
pub(crate) use conflicts::Conflict;

use crate::catalogue::{Module, catalogue, listed, owner};
use crate::digest::sha256;
use crate::files::{MANIFEST, blocked, is_file, is_there, join, real};
use crate::json::Value;
use crate::text::{path, quoted};
use kernel::inventory::VersionPart;
pub(crate) use kernel::inventory::{INVENTORY, LEGACY};
use kernel::optional;
use kernel::python::repr;

use crate::trouble::{Found, wrong};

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
    /// Left by an earlier update: they stop no other.
    unshipped: BTreeSet<String>,
}

/// A value as Python writes it.
pub(crate) fn written(value: Option<&Value>) -> String {
    repr(value.unwrap_or(&Value::Null))
}

fn version_key(said: Option<&Value>) -> Found<[VersionPart; 3]> {
    kernel::inventory::version_key(said.unwrap_or(&Value::Null))
}

/// The record of an installation, or None without one. `home`: the framework that reads it.
pub fn load(root: &str, home: &str) -> Found<Option<Inventory>> {
    let Some(said) = kernel::inventory::load(&path(root), &path(home))? else { return Ok(None) };
    let entry = |(name, said): &(String, Value)| {
        let get = |field| said.get(field).and_then(Value::text);
        let is_seed = get("ownership") == Some("seed");
        (name.clone(), Entry { sha256: get("sha256").map(Into::into), accepted: get("accepted").map(Into::into), is_seed })
    };
    let paths = |key| {
        let all = said.get(key).and_then(Value::list).unwrap_or_default();
        all.iter().filter_map(Value::text).map(str::to_string).collect()
    };
    Ok(Some(Inventory {
        conflicts: paths("conflicts"),
        unshipped: paths("unshipped"),
        version: said.get("framework_version").and_then(Value::text).unwrap_or_default().into(),
        files: said.get("files").and_then(Value::dict).unwrap_or_default().iter().map(entry).collect(),
    }))
}

/// The paths of a record, in the order in which it has them.
pub fn files_of(root: &str, home: &str) -> Found<Option<Vec<String>>> {
    let said = kernel::inventory::load(&path(root), &path(home))?;
    Ok(said.and_then(|said| Some(said.get("files")?.dict()?.iter().map(|(name, _)| name.clone()).collect())))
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
    let said = optional::manifest(&path(root))?;
    selected(&said, modules)
}

pub(crate) fn selected(said: &Value, modules: &[Module]) -> Found<Option<Vec<String>>> {
    let Some(chosen) = said.get("modules") else { return Ok(None) };
    let all = listed(modules);
    optional::valid(&optional::current(chosen, &all), &all, &format!("\"modules\" in {MANIFEST}")).map(Some)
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
        let declared = kernel::inventory::declared(&path(home))?;
        let minimum = declared.get("update_from").and_then(|from| from.get("minimum"));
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
        if let Some(details) = &mut details {
            let omitted = owner(relative, &modules).map(|m| m.name.as_str()).filter(|name| !name.is_empty());
            let why = unsafe_path.then(|| conflicts::obstruction(root, relative));
            let one = Conflict::of(relative, &installed, new, current.as_deref(), why, omitted);
            // One that the project kept can stop the update too.
            if action == Action::Conflict || one.first && action == Action::Leave && new.is_some_and(|new| !new.is_seed) {
                details.push(one);
            }
        }
        found.push((relative.clone(), action));
    }
    Ok(found)
}

#[cfg(test)]
#[path = "../tests/unit/inventory.rs"]
mod tests;
