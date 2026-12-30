//! A project, as a render reads it: its manifest, its inventory, and its files, never one outside it.
use std::path::PathBuf;

use base::error::{Found, Trouble, wrong};
use base::files::{self, LIST, MANIFEST, join};
use base::json::Value;
use base::text::{from_system, path};
use kernel::inventory::{self, INVENTORY};
use kernel::optional::{self, Catalogue};
use kernel::pending;
use kernel::python::{str_of, utf8};

pub struct Project {
    /// Its folder without links, as text and as a path.
    pub place: String,
    pub root: PathBuf,
    pub manifest: Value,
    pub catalogue: Catalogue,
    pub inventory: Option<Value>,
    /// Installed with a brief: a render replaces nothing there that SMFF did not write.
    pub new: bool,
}

impl Project {
    /// An unknown format, or an inventory that nobody can read, stops here, before anything is written.
    pub fn open(place: &str) -> Found<Self> {
        let place = folder(place)?;
        let root = path(&place);
        for name in [MANIFEST, INVENTORY] {
            files::inside(&join(&place, name), std::slice::from_ref(&place)).map_err(|error| of(name, &error))?;
        }
        let inventory = inventory::load(&root, &root)?;
        if inventory::check_manifest(&root, &root)?.is_none() {
            return wrong(format!("{place} has no {MANIFEST}"));
        }
        let manifest = optional::manifest(&root)?;
        let (catalogue, new) = (optional::catalogue(&root)?, pending::is_new(&root, &root)?);
        Ok(Self { place, root, manifest, catalogue, inventory, new })
    }

    pub fn has_module(&self, name: &str) -> Found<bool> {
        optional::installed(&self.root, name)
    }

    /// The bytes of a file; None when there is none. A link can lead to another place of the project, and not out of it.
    pub fn bytes(&self, name: &str) -> Found<Option<Vec<u8>>> {
        match files::read_bytes(&join(&self.place, name), LIST, std::slice::from_ref(&self.place)) {
            Ok(said) => Ok(Some(said)),
            Err(Trouble::Missing(_)) => Ok(None),
            Err(error) => Err(of(name, &error)),
        }
    }

    /// Its text, with every end of line as `\n`.
    pub fn text(&self, name: &str) -> Found<Option<String>> {
        let Some(said) = self.bytes(name)? else { return Ok(None) };
        let said = utf8(said).map_err(|error| of(name, &error))?;
        Ok(Some(from_system(said.replace("\r\n", "\n").replace('\r', "\n").as_bytes())))
    }

    /// The names in a folder of SMFF; none when it is not there.
    pub fn names(&self, folder: &str) -> Found<Vec<String>> {
        match files::entries(&self.place, folder, std::slice::from_ref(&self.place)) {
            Ok(found) => Ok(found.into_keys().collect()),
            Err(Trouble::Missing(_)) => Ok(Vec::new()),
            Err(error) => Err(of(folder, &error)),
        }
    }
}

/// The folder of a project, without links.
pub fn folder(place: &str) -> Found<String> {
    let place = files::real(place);
    if files::is_folder(&place)? { Ok(place) } else { wrong(format!("the project folder {place} is not there")) }
}

pub fn of(name: &str, error: &Trouble) -> Trouble {
    Trouble::Other(format!("{name}: {error}"))
}

/// A list of the manifest; an empty one when it is not there.
pub fn list<'a>(of: &'a Value, name: &str) -> Found<&'a [Value]> {
    match of.get(name) {
        None => Ok(&[]),
        Some(Value::List(items)) => Ok(items),
        Some(_) => wrong(format!("{MANIFEST}: {name} is not a list")),
    }
}

/// A text that an entry of the manifest must have.
pub fn needed<'a>(of: &'a Value, name: &str, what: &str) -> Found<&'a str> {
    match of.get(name).and_then(Value::text) {
        Some(said) if !said.is_empty() => Ok(said),
        _ => {
            let whose = of.get("name").map(|name| format!(" {}", str_of(name))).unwrap_or_default();
            wrong(format!("{MANIFEST}: {what}{whose} has no \"{name}\""))
        }
    }
}

/// A name of a dictionary gets a value: in its place if it is there, or at the end.
pub fn put(items: &mut Vec<(String, Value)>, name: &str, value: Value) {
    match items.iter_mut().find(|(known, _)| known == name) {
        Some(found) => found.1 = value,
        None => items.push((name.into(), value)),
    }
}

pub fn text(said: impl Into<String>) -> Value {
    Value::Text(said.into())
}

/// A value as a file of JSON has it.
pub fn json(value: &Value) -> Found<String> {
    let mut found = String::new();
    base::json::pretty(value, 0, &mut found)?;
    Ok(found)
}
