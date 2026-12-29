//! Read update journals without running the project's update code.
//! Preflight every journal, then validate even completed updates before reporting an open one.
use std::cmp::Reverse;
use std::fs;

use crate::files::{MANIFEST, TEXT, blocked, is_file, is_folder, is_link, is_there, join, load, plain_path, read_bytes};
use crate::inventory::INVENTORY;
use crate::json::{Value, parse};
use crate::text::{from_os, path, quoted};
use crate::trouble::{Found, Trouble, wrong};

const BACKUPS: &str = ".harness/backups";
const BAD: &str = "ValueError: it has a value that no update writes";

fn field<'a>(item: &'a Value, key: &str) -> Result<&'a Value, String> {
    item.get(key).ok_or_else(|| format!("KeyError: '{key}'"))
}

fn list<'a>(item: &'a Value, key: &str) -> Result<&'a [Value], String> {
    match item.get(key) {
        None => Ok(&[]),
        Some(value) => value.list().ok_or_else(|| BAD.into()),
    }
}

fn check_path(name: &str) -> Result<(), String> {
    if !plain_path(name) {
        return Err(format!("ValueError: inventory path must be a plain relative path: {}", quoted(name)));
    }
    Ok(())
}

fn state(value: &Value) -> Result<(), String> {
    if matches!(value, Value::Text(_) | Value::Null) { Ok(()) } else { Err(BAD.into()) }
}

// The JSON reader keeps integers outside i64 as canonical decimal strings.
// Compare their lengths before their digits, in reverse for negative numbers.
#[derive(PartialEq, Eq, PartialOrd, Ord)]
enum Order {
    Below(Reverse<(usize, String)>),
    Small(i64),
    Above(usize, String),
}

pub(crate) struct Update {
    pub name: String,
    pub record: Value,
    pub started: bool,
    order: Option<Order>,
    pub when: std::time::SystemTime,
}

fn journal(root: &str, name: &str, bytes: &[u8]) -> Result<Option<Update>, String> {
    let relative = format!("{BACKUPS}/{name}/journal.json");
    if blocked(root, &relative) {
        return Err("ValueError: symlink in path".into());
    }
    let record = std::str::from_utf8(bytes).ok().and_then(parse).ok_or("ValueError: it is not valid JSON")?;
    let actions = field(&record, "actions")?.list().ok_or(BAD)?;
    let items = actions.iter().chain(list(&record, "generated")?);
    for item in items.clone() {
        check_path(field(item, "path")?.text().ok_or(BAD)?)?;
    }
    if let Some(snapshot) = record.get("snapshot") {
        for (key, value) in snapshot.dict().ok_or(BAD)? {
            check_path(key)?;
            state(value)?;
        }
    }
    for folder in list(&record, "folders")? {
        check_path(folder.text().ok_or(BAD)?)?;
    }
    for item in items {
        state(field(item, "before")?)?;
        state(field(item, "after")?)?;
    }
    list(&record, "clis")?;
    let order = match record.get("order") {
        None => None,
        Some(Value::Int(value)) => Some(Order::Small(*value)),
        Some(Value::Bool(value)) => Some(Order::Small(i64::from(*value))),
        Some(Value::Big(s)) if s.starts_with('-') => Some(Order::Below(Reverse((s.len(), s.clone())))),
        Some(Value::Big(s)) => Some(Order::Above(s.len(), s.clone())),
        _ => return Err(BAD.into()),
    };
    let started = match field(&record, "state")?.text() {
        Some("started") => true,
        Some("complete") => false,
        Some("restored") => return Ok(None),
        _ => return Err(BAD.into()),
    };
    let folder = join(&join(root, BACKUPS), name);
    let ignored = join(&folder, ".gitignore");
    let place = if is_file(&ignored) { &ignored } else { &folder };
    let when = fs::metadata(path(place)).and_then(|meta| meta.modified()).map_err(|error| error.to_string())?;
    Ok(Some(Update { name: name.into(), record, started, order, when }))
}

fn restored(name: &str) -> bool {
    name.rsplit_once(".restored-")
        .is_some_and(|(_, suffix)| !suffix.is_empty() && suffix.chars().all(|one| crate::chars::digit(one).is_some()))
}

pub(super) fn unfinished(root: &str, fleet: bool) -> Found<Vec<String>> {
    Ok(updates(root, fleet, true)?.into_iter().filter(|one| one.started).map(|one| one.name).collect())
}

pub(crate) fn updates(root: &str, fleet: bool, preflight: bool) -> Found<Vec<Update>> {
    let home = [root.to_string()];
    let manifest = join(root, MANIFEST);
    if preflight && is_there(&manifest) {
        load(&manifest, &home)?;
    }
    let backups = join(root, BACKUPS);
    let mut updates = Vec::new();
    let mut damaged = None;
    if is_folder(&backups) && !is_link(&backups) {
        for entry in fs::read_dir(path(&backups))? {
            let name = from_os(&entry?.file_name());
            let file = format!("{backups}/{name}/journal.json");
            if !is_there(&file) {
                continue;
            }
            let bytes = read_bytes(&file, TEXT, &home)?;
            if !fleet || restored(&name) || damaged.is_some() {
                continue;
            }
            match journal(root, &name, &bytes) {
                Ok(Some(update)) => updates.push(update),
                Ok(None) => (),
                Err(why) => {
                    damaged = Some(format!(
                        "the journal of {BACKUPS}/{name} cannot be used ({why}), and its update may be half done. Nothing was changed. \
                     The files of before are in that folder, in before/ and generated/: put back by hand the ones that \
                     are missing, and installed.json in .harness/, and move the folder out of {BACKUPS}"
                    ))
                }
            }
        }
    }
    if preflight {
        match load(&join(root, INVENTORY), &home) {
            Ok(_) | Err(Trouble::Missing(_)) => (),
            Err(error) => return Err(error),
        }
    }
    if let Some(why) = damaged {
        return wrong(why);
    }

    // Earlier releases recorded no order. Insert each after the last update no newer than it.
    let (mut ordered, mut earlier): (Vec<_>, Vec<_>) = updates.into_iter().partition(|one| one.order.is_some());
    ordered.sort_by(|a, b| (&a.order, &a.name).cmp(&(&b.order, &b.name)));
    earlier.sort_by(|a, b| (a.when, &a.name).cmp(&(b.when, &b.name)));
    for one in earlier {
        let at = ordered.iter().rposition(|other| other.when <= one.when).map_or(0, |i| i + 1);
        ordered.insert(at, one);
    }
    Ok(ordered)
}
