//! The checks that the project declared when the talk began (`quality_checks`), and what changed of them since.
use std::fs::remove_file;
use std::path::{Path, PathBuf};

use base::digest::sha256;
use base::error::{Found, wrong};
use base::files::MANIFEST;
use base::json::{Json, Value, parse_bytes};
use base::order_guard::notes;
use base::text::{from_os, path};
use held::changed::made;
use held::copies::there;
use held::left::here;
use held::place::Id;
use held::record::{dict, of, or_null, word};
use kernel::look;
use kernel::safe_fs::{self, Name};

use crate::may::May;
use crate::may_words::words;

/// Bytes of a file that a check names. Of a larger one nothing is known, so it always asks.
const LARGEST: u64 = 20_000_000;
/// Of one that is shown.
const SHOWN: usize = 60_000;

/// The SMFF of the project: it can be of another version than this program.
pub const RUNS: &str = ".agents/bootstrap.sh";

/// `runs`, and in `checks` each `entry` with the `files` that it names, as they were. They are kept out of the folder, where what a talk
/// does unasked cannot change them: one that goes on has those of its beginning. Without them, each check asks.
pub struct Checks(Value);

impl Default for Checks {
    fn default() -> Self {
        Self(Value::Null)
    }
}

fn place(id: &Id) -> Found<PathBuf> {
    Ok(notes()?.join(format!("c-{id}")))
}

/// Of a talk that is deleted.
pub fn forget(id: &Id) {
    let _ = place(id).map(remove_file); // it can have none
}

fn argv(entry: &Value) -> Option<Vec<String>> {
    of(entry, "command").list()?.iter().map(|one| one.text().map(str::to_owned)).collect()
}

fn declared(root: &Path) -> Found<Vec<Value>> {
    let manifest = here(root, MANIFEST)?;
    match manifest.as_ref().map(|said| of(said, "quality_checks")) {
        None | Some(Value::Null) => Ok(Vec::new()),
        Some(Value::List(all)) => Ok(all.clone()),
        Some(_) => wrong("quality_checks is not a list"),
    }
}

/// None for what is no file: a folder has the code that the agent writes.
fn read(place: &Path) -> Found<Option<Vec<u8>>> {
    if there(place)?.is_some_and(|said| said.is_dir()) { Ok(None) } else { look::read(place, LARGEST) }
}

/// The text of what changed, or its digest when it is no short text.
fn shown(said: Option<&[u8]>) -> Value {
    or_null(said.map(|said| match std::str::from_utf8(said) {
        Ok(text) if text.len() <= SHOWN => text.to_owned(),
        _ => format!("{} bytes, sha256 {}", said.len(), sha256(said)),
    }))
}

fn now_of(place: &Path) -> Found<Value> {
    Ok(shown(read(place)?.as_deref()))
}

impl Checks {
    pub fn now(root: &Path) -> Found<Self> {
        let mut found = Vec::new();
        for entry in declared(root)? {
            let Some(argv) = argv(&entry) else { continue }; // it is not one that can be run
            let mut files = Vec::new();
            for said in &argv {
                // Also `--config=file`.
                for name in [Some(said.as_str()), said.split_once('=').map(|(_, name)| name)].into_iter().flatten() {
                    let place = root.join(path(name));
                    let whole = from_os(place.as_os_str());
                    let new = files.iter().all(|(one, _)| *one != whole);
                    if new && !name.is_empty() && name.len() < 1000 && !name.contains('\0') {
                        files.push((whole, now_of(&place)?));
                    }
                }
            }
            found.push(dict([("entry", entry), ("files", Value::Dict(files))]));
        }
        Ok(Self(dict([("runs", now_of(&root.join(RUNS))?), ("checks", Value::List(found))])))
    }

    /// Those of the beginning of a talk. `new`: it begins now, before its CLI works.
    pub fn of(id: &Id, root: &Path, new: bool, may: May) -> Found<Self> {
        if new {
            // Also for one that may not run them yet: it can be given more later.
            let keep = |now: &Self| safe_fs::replace_own(&made()?, &Name::new(&format!("c-{id}"))?, now.0.to_json().as_bytes());
            let now = Self::now(root).and_then(|now| keep(&now).map(|()| now));
            return if may == May::Checks { now } else { Ok(Self::default()) };
        }
        if may != May::Checks {
            return Ok(Self::default());
        }
        Ok(look::read(&place(id)?, LARGEST)?.and_then(|said| parse_bytes(&said)).map_or_else(Self::default, Self))
    }

    /// Also of what runs them after an edit.
    pub fn digest(&self) -> String {
        sha256(self.0.to_json().as_bytes())
    }

    /// None: the command is no check. A list: what changed since, which is empty when it can run.
    pub fn changed(&self, root: &Path, command: &str) -> Option<Vec<Value>> {
        let words = words(command)?;
        let all = of(&self.0, "checks").list()?.iter();
        all.filter(|one| argv(of(one, "entry")).as_ref() == Some(&words)).map(|one| since(one, root)).min_by_key(Vec::len)
    }
}

fn since(check: &Value, root: &Path) -> Vec<Value> {
    let line = |what: &str, before: Value, after: Value| dict([("what", word(what)), ("before", before), ("after", after)]);
    let (entry, mut found) = (of(check, "entry"), Vec::new());
    let now = declared(root).unwrap_or_default();
    if !now.contains(entry) {
        let same = now.iter().find(|one| of(one, "id") == of(entry, "id"));
        found.push(line(MANIFEST, word(entry.to_json()), or_null(same.map(Json::to_json))));
    }
    for (name, was) in of(check, "files").dict().unwrap_or_default() {
        let is = now_of(&path(name)).unwrap_or_else(|error| word(error.to_string()));
        if is != *was {
            found.push(line(name, was.clone(), is));
        }
    }
    found
}
