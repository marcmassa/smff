//! The list of projects of the panel: one file of the person, never in a project.
//!
//! `$XDG_CONFIG_HOME/smff/panel.json`, by default in `~/.config`: `{"version": 1, "projects": ["~/code/shop", "/srv/api"]}`. A
//! folder under the home is kept relative to it, so that the same file serves on another machine.
use std::fs::OpenOptions;
use std::io::{ErrorKind, Read};
use std::path::Path;

use crate::changes::at_home;
use crate::files::{join, real};
use crate::json::{Value, document};
pub use crate::list_helper::change;
use crate::text::{from_os, path as of, quoted};
use crate::trouble::{Found, words, wrong};

/// Bytes of the list.
const LARGEST: u64 = 1_000_000;

pub fn path() -> String {
    let base = std::env::var_os("XDG_CONFIG_HOME").map(|set| from_os(&set)).filter(|set| Path::new(set).is_absolute());
    join(&base.unwrap_or_else(|| at_home("~/.config")), "smff/panel.json")
}

fn home() -> String {
    real(&at_home("~"))
}

/// The folder of this machine that an entry of the list names.
fn folder(kept: &str) -> String {
    match kept.split_once('/') {
        Some(("~", rest)) => rest.split('/').fold(home(), |mut base, part| {
            if !base.ends_with('/') {
                base.push('/');
            }
            base.push_str(part);
            base
        }),
        None if kept == "~" => home(),
        _ => kept.into(),
    }
}

fn names(said: &Value) -> Vec<String> {
    said.get("projects").and_then(Value::list).unwrap_or_default().iter().filter_map(Value::text).map(str::to_string).collect()
}

/// The document of the list, or None without one. One that cannot be used is an error, and is never written over.
pub(crate) fn load() -> Found<Option<Value>> {
    let (path, mut data) = (path(), Vec::new());
    let mut how = OpenOptions::new();
    how.read(true);
    #[cfg(unix)]
    std::os::unix::fs::OpenOptionsExt::custom_flags(&mut how, rustix::fs::OFlags::NONBLOCK.bits() as i32);
    let read = how.open(of(&path)).and_then(|file| file.take(LARGEST + 1).read_to_end(&mut data));
    match read {
        Err(error) if error.kind() == ErrorKind::NotFound => return Ok(None),
        Err(error) => {
            let why = match error.raw_os_error() {
                Some(number) => format!("[Errno {number}] {}: {}", words(&error), quoted(&path)),
                None => words(&error),
            };
            return wrong(format!("{path} cannot be read: {why}"));
        }
        Ok(_) => {}
    }
    let said = if data.len() as u64 > LARGEST {
        Value::Null
    } else {
        match document(&data) {
            Ok(said) => said,
            Err(error) => return wrong(format!("{path} cannot be read: {error}")),
        }
    };
    let is_first =
        matches!(said.get("version"), Some(Value::Int(1) | Value::Bool(true))) || said.get("version") == Some(&Value::Float(1.0));
    let is_place = |one: &Value| {
        let is_place = |one: &str| !one.contains('\0') && (Path::new(one).is_absolute() || one.split('/').next() == Some("~"));
        one.text().is_some_and(is_place)
    };
    if !is_first || !said.get("projects").and_then(Value::list).is_some_and(|listed| listed.iter().all(is_place)) {
        return wrong(format!("{path} is not a list of projects of version 1"));
    }
    Ok(Some(said))
}

/// Whether the list names a project, even when it names only the starting folder.
pub fn listed() -> Found<bool> {
    Ok(load()?.and_then(|said| said.get("projects").map(Value::is_true)).unwrap_or(false))
}

/// The names before the helper resolves aliases. Used to filter its own PATH.
pub(crate) fn unresolved() -> Found<Vec<String>> {
    let listed = load()?.map(|said| names(&said)).unwrap_or_default();
    Ok(listed.iter().map(|one| folder(one)).collect())
}

pub fn projects(started: &str) -> Found<Vec<String>> {
    let mut folders = unresolved()?;
    if folders.is_empty() {
        folders.push(started.into());
    }
    Ok(crate::list_helper::resolve(folders))
}
