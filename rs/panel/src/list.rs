//! The list of projects of the panel: one file of the person, never in a project.
//!
//! `$XDG_CONFIG_HOME/smff/panel.json`, by default in `~/.config`: `{"version": 1, "projects": ["~/code/shop", "/srv/api"]}`. A
//! folder under the home is kept relative to it, so that the same file serves on another machine.
use std::collections::{HashMap, HashSet};
use std::fs::{Permissions, set_permissions};
use std::io::Write;
use std::os::unix::fs::PermissionsExt;
use std::path::Path;
use std::sync::{LazyLock, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use kernel::safe_fs::{Name, locked as locked_file, replace};
use look::workers::{Kind, Workers};
use orders::place::Orders;
use orders::record::{Record, seconds};

use crate::files::{at_home, join, real};
use crate::json::{Json, Value, parse_bytes};
use crate::sync::locked;
use crate::text::{from_os, path as of};
use crate::trouble::{Found, Trouble, wrong};
use crate::values::dict;

/// Bytes of the list.
const LARGEST: u64 = 1_000_000;
/// For the disks to say where the folders lead, and until they are asked again about the same list.
const SECONDS: Duration = Duration::from_secs(2);
const AGAIN: Duration = Duration::from_secs(60);

pub fn path() -> String {
    let base = std::env::var_os("XDG_CONFIG_HOME").map(|set| from_os(&set)).filter(|set| set.starts_with('/'));
    join(&base.unwrap_or_else(|| at_home("~/.config")), "smff/panel.json")
}

/// How the person signs, as the list says it.
pub(crate) fn name() -> Found<Option<Value>> {
    unresolved()?; // one that cannot be used is an error here too
    let said = kernel::look::read(&of(&path()), LARGEST)?;
    Ok(said.and_then(|said| parse_bytes(&said)).and_then(|list| list.get("name").cloned()))
}

/// Keeps how the person signs. All the rest of the list stays, and one that cannot be read is not written over.
pub(crate) fn sign(name: &str) -> Found<()> {
    let own = of(&path());
    let folder = own.parent().unwrap_or(Path::new("/"));
    locked_file(folder, &Name::new("panel.lock")?, SECONDS, || {
        unresolved()?;
        // As some people keep their settings, it can be a link.
        let place = of(&real(&path()));
        let said = kernel::look::read(&place, LARGEST)?;
        let list =
            said.map_or_else(|| Some(dict!("version" => 1_i64, "projects" => Value::List(vec![]))), |said| parse_bytes(&said));
        let Some(Value::Dict(mut fields)) = list else { return wrong("the list changed while it was read") };
        if fields.iter().any(|(field, value)| field == "name" && value.text() == Some(name)) {
            return Ok(());
        }
        fields.retain(|(field, _)| field != "name");
        fields.push(("name".into(), Value::Text(name.into())));
        let mut text = String::new();
        base::json::pretty(&Value::Dict(fields), 0, &mut text)?;
        let (Some(folder), Some(file)) = (place.parent(), place.file_name()) else { return wrong("the list has no folder") };
        replace(folder, &Name::new(&from_os(file))?, (text + "\n").as_bytes())?;
        let _ = set_permissions(&place, Permissions::from_mode(0o600)); // a disk can have none
        Ok(())
    })
}

/// Whether the list names a project, even when it names only the starting folder.
pub fn listed() -> Found<bool> {
    Ok(!unresolved()?.is_empty())
}

/// The folders as the list names them: no disk of theirs is asked.
pub(crate) fn unresolved() -> Found<Vec<String>> {
    look::list::listed()
}

/// The folders of the list, or the one that the panel started from, each once and where its links lead.
pub fn projects(started: &str) -> Found<Vec<String>> {
    static CACHE: LazyLock<Mutex<Cache>> = LazyLock::new(Mutex::default);
    let mut folders = unresolved()?;
    if folders.is_empty() {
        // The worker that is asked works in another folder.
        folders.push(from_os(std::path::absolute(of(started))?.as_os_str()));
    }
    Ok(locked(&CACHE).resolve(folders, ask))
}

/// The name of an order that runs in a folder. One whose record does not say which process it is, is not known; it hides no other.
pub(crate) fn order_in(folder: &str) -> Found<Option<String>> {
    let Some(repository) = crate::refs::repository(folder)? else { return Ok(None) };
    let Some(orders) = Orders::of(&of(&repository.common))? else { return Ok(None) };
    let runs = |record: Record| {
        if !record.running() {
            return Ok(false);
        }
        let is_whole = matches!(record.get("pid"), Value::Int(1..)) && record.get("since").text().and_then(seconds).is_some();
        if is_whole { record.runs() } else { wrong("it does not say which process runs it") }
    };
    let mut lost = None;
    for (id, record) in orders.list()? {
        match record.and_then(runs) {
            Ok(true) => return Ok(Some(id.as_str().into())),
            Ok(false) | Err(Trouble::Missing(_)) => {}
            Err(error) => lost = lost.or(Some(format!("the record of {} cannot be used: {}", id.as_str(), error.why()))),
        }
    }
    lost.map_or(Ok(None), wrong)
}

/// Another process asks the disks, and each line that it said counts, also when one of them does not answer.
fn ask(folders: &[String], led: &mut HashMap<String, String>) {
    static WORKERS: LazyLock<Workers> = LazyLock::new(Workers::default);
    let Ok(mut command) = crate::process::again("where") else { return };
    command.args(folders.iter().map(|one| of(one)));
    let _ = WORKERS.run(Kind::Folder, command, SECONDS, |line| {
        if let Some(Value::List(row)) = parse_bytes(line)
            && let [Value::Int(at), Value::Text(real)] = row.as_slice()
            && let Some(folder) = folders.get(*at as usize)
        {
            led.insert(folder.clone(), real.clone());
        }
        Ok(())
    });
}

/// The worker of `ask`: a line for each folder as it is known. One that waits holds no other.
pub(crate) fn tell(folders: &[String]) -> u8 {
    thread::scope(|scope| {
        for (at, folder) in folders.iter().enumerate() {
            scope.spawn(move || {
                let said = format!("{}\n", Value::List(vec![Value::Int(at as i64), Value::Text(real(folder))]).to_json());
                let _ = std::io::stdout().lock().write_all(said.as_bytes()); // who asked may be gone
            });
        }
    });
    0
}

#[derive(Default)]
struct Cache {
    last: Vec<String>,
    until: Option<Instant>,
    led: HashMap<String, String>,
}

impl Cache {
    fn resolve(&mut self, folders: Vec<String>, ask: impl FnOnce(&[String], &mut HashMap<String, String>)) -> Vec<String> {
        if folders != self.last || self.until.is_none_or(|until| Instant::now() >= until) {
            ask(&folders, &mut self.led);
            self.last = folders;
            self.until = Some(Instant::now() + AGAIN);
        }
        let mut seen = HashSet::new();
        self.last.iter().map(|one| self.led.get(one).unwrap_or(one)).filter(|one| seen.insert(*one)).cloned().collect()
    }
}

#[cfg(test)]
#[path = "../tests/unit/list.rs"]
mod tests;
