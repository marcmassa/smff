//! The list of projects of the panel: `$XDG_CONFIG_HOME/smff/panel.json`, `{"version": 1, "projects": [...]}`. A folder under the home
//! is kept relative to it. Projects enter it here; `leave` takes them out.
use std::fs::{DirBuilder, OpenOptions, Permissions, set_permissions};
use std::os::unix::fs::{DirBuilderExt, OpenOptionsExt, PermissionsExt};
use std::path::{Path, PathBuf};
use std::time::Duration;

use base::error::{Found, Trouble, wrong};
use base::files::real;
use base::json::{Value, parse_bytes, pretty};
use base::text::{from_os, path, visible};
use kernel::python::os_error;
use kernel::safe_fs::{Name, locked, replace};

use crate::git::LARGEST;
use crate::place::{home, is_project, usable};
use crate::values::which;

const WAIT: Duration = Duration::from_secs(5);

pub(crate) fn place() -> Found<PathBuf> {
    let base = std::env::var_os("XDG_CONFIG_HOME").map(PathBuf::from).filter(|base| base.is_absolute());
    Ok(base.map_or_else(|| home().map(|home| path(&home).join(".config")), Ok)?.join("smff/panel.json"))
}

/// The list. One that cannot be used is an error, and is never written over.
fn load(place: &Path) -> Found<Value> {
    // Another program can put a new one in its place while it is read.
    let read = || kernel::look::read(place, LARGEST);
    let said = (0..9).map(|_| read()).find(|said| !matches!(said, Err(Trouble::Late(_)))).unwrap_or_else(read)?;
    let said = said.unwrap_or_else(|| br#"{"version": 1, "projects": []}"#.into());
    let is_place = |one: &Value| {
        one.text().is_some_and(|one| !one.contains('\0') && (one.starts_with('/') || one.split('/').next() == Some("~")))
    };
    let is_list = |said: &Value| {
        let all = said.get("projects").and_then(Value::list);
        said.get("version") == Some(&Value::Int(1)) && all.is_some_and(|all| all.iter().all(is_place))
    };
    let why = || Trouble::Other(format!("{} is not a list of projects of version 1", place.display()));
    parse_bytes(&said).filter(is_list).ok_or_else(why)
}

/// Whether the last names of two paths can be the same, without asking the disk.
pub(crate) fn alike(one: &str, other: &str) -> bool {
    let last = |of: &str| of.trim_end_matches('/').rsplit('/').next().unwrap_or_default().to_ascii_lowercase();
    let (a, b) = (last(one), last(other));
    a == b || !a.is_ascii() || !b.is_ascii()
}

/// Whether two paths are of one folder. The disk of the other one, which may not answer, is asked only when their last names can be
/// the same.
pub(crate) fn same(one: &str, other: &str) -> bool {
    if one == other || !alike(one, other) {
        return one == other;
    }
    matches!((which(one), which(other)), (Ok(a), Ok(b)) if a == b)
}

/// The folder that an entry names. Its disk is not asked.
fn whole(kept: &str, home: &str) -> String {
    kept.strip_prefix('~').map_or_else(|| kept.into(), |rest| format!("{}{rest}", home.trim_end_matches('/')))
}

fn entries(list: &Value) -> Vec<String> {
    list.get("projects").and_then(Value::list).unwrap_or_default().iter().filter_map(Value::text).map(String::from).collect()
}

/// Each entry as it is written, with the folder that it names.
pub(crate) fn kept() -> Found<Vec<(String, String)>> {
    let (all, home) = (entries(&load(&place()?)?), real(&home()?));
    Ok(all.into_iter().map(|kept| (kept.clone(), whole(&kept, &home))).collect())
}

/// The folders of the list. An error for a list that cannot be used.
pub fn listed() -> Found<Vec<String>> {
    Ok(kept()?.into_iter().map(|(_, folder)| folder).collect())
}

/// The list whole, or as it was. When it is a link, as some people keep their settings, what it leads to.
fn save(place: &Path, list: &Value) -> Found<()> {
    let target = real(&from_os(place.as_os_str()));
    let mut said = String::new();
    pretty(list, 0, &mut said)?;
    if said.len() as u64 >= LARGEST {
        return wrong("the list would be too large; it is as it was");
    }
    let (folder, name) = target.rsplit_once('/').unwrap_or_default();
    replace(&path(folder), &Name::new(name)?, (said + "\n").as_bytes())?;
    let _ = set_permissions(path(&target), Permissions::from_mode(0o600)); // a disk can have none
    Ok(())
}

/// Writes what `work` does to the entries, and gives them. One program at a time. It works before its turn too: there, a dead disk
/// holds nobody else.
pub(crate) fn change(work: impl Fn(&mut Vec<String>)) -> Found<Vec<String>> {
    let place = place()?;
    work(&mut entries(&load(&place)?));
    let holder = place.parent().unwrap_or(Path::new("/"));
    DirBuilder::new().recursive(true).mode(0o700).create(holder).map_err(|error| os_error(&error, holder))?;
    // The kernel would make one that all can read.
    let _ = OpenOptions::new().write(true).create_new(true).mode(0o600).open(holder.join("panel.lock"));
    locked(holder, &Name::new("panel.lock")?, WAIT, || {
        let mut list = load(&place)?;
        let mut all = entries(&list);
        work(&mut all);
        if let Value::Dict(items) = &mut list {
            let listed = Value::List(all.iter().cloned().map(Value::Text).collect());
            items.iter_mut().filter(|(name, _)| name == "projects").for_each(|(_, value)| *value = listed.clone());
        }
        save(&place, &list)?;
        Ok(all)
    })
}

/// Every folder enters the list, or none; in an empty one, first the project of the panel, which was shown. It gives the entries.
pub fn add_all(folders: &[String], started: Option<&str>) -> Found<Vec<String>> {
    let (home, mut found) = (real(&home()?), Vec::new());
    for folder in folders {
        let real = real(folder);
        if !usable(&real) || !is_project(&real)? {
            return wrong(format!("SMFF is not installed in {}; the list is as it was", visible(folder, false)));
        }
        found.push(real);
    }
    let first = started.map(real);
    let first = if first.as_deref().map_or(Ok(false), is_project)? { first } else { None };
    change(|all| {
        let first = first.as_ref().filter(|_| all.is_empty());
        for folder in first.into_iter().chain(&found) {
            if !all.iter().any(|kept| same(&whole(kept, &home), folder)) {
                let under = folder.strip_prefix(&home).filter(|rest| home != "/" && (rest.is_empty() || rest.starts_with('/')));
                all.push(under.map_or_else(|| folder.clone(), |rest| format!("~{rest}")));
            }
        }
    })
}

/// For a project that was just made.
pub fn add(folder: &str, started: Option<&str>) -> Found<()> {
    add_all(&[folder.into()], started).map(drop)
}
