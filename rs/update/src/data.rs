//! What each part of this crate uses, and the values of what is written and printed.
pub use std::collections::{BTreeMap, BTreeSet};
pub use std::fs::Metadata;
pub use std::path::Path;

pub use base::digest::sha256;
pub use base::error::{Found, Trouble, wrong};
pub use base::files::MANIFEST;
pub use base::json::{Json, Value};
pub use base::text::{from_os, path, quoted};
pub use kernel::inventory::INVENTORY;
pub use kernel::look;
pub use kernel::optional::{self, CATALOGUE, Catalogue, owner};
pub use kernel::python::{loads, os_error, str_of};

pub(crate) use crate::journal::{self, BACKUPS};
pub use crate::look::{Piece, State, bytes, mark, piece, state};
pub use crate::plan::{Act, Action, Case, Plan};
pub use crate::release::{Record, Release};
pub(crate) use crate::signals::Signals;
pub(crate) use crate::source::names;
pub(crate) use crate::turn::Turn;
pub(crate) use crate::{Answer, order, said_with, write};

pub fn text(said: impl Into<String>) -> Value {
    Value::Text(said.into())
}

pub fn maybe(said: &Option<String>) -> Value {
    said.as_ref().map_or(Value::Null, text)
}

pub fn list(all: impl IntoIterator<Item = impl Into<String>>) -> Value {
    Value::List(all.into_iter().map(text).collect())
}

pub fn dict<const N: usize>(all: [(&str, Value); N]) -> Vec<(String, Value)> {
    all.map(|(name, value)| (name.into(), value)).into()
}

pub fn object<const N: usize>(all: [(&str, Value); N]) -> Value {
    Value::Dict(dict(all))
}

pub fn strings<T: FromIterator<String>>(all: &[Value]) -> T {
    all.iter().filter_map(Value::text).map(String::from).collect()
}

/// None: it is not JSON.
pub fn parsed(bytes: &[u8]) -> Option<Value> {
    loads(std::str::from_utf8(bytes).ok()?).ok()
}

/// What is there, without following a link.
pub fn there(root: &Path, name: &str) -> Found<Option<Metadata>> {
    look::entry(&root.join(path(name)))
}

/// How many there are of each.
pub fn summary<'a>(all: impl Iterator<Item = &'a str>) -> String {
    let mut counts = BTreeMap::new();
    all.for_each(|one| *counts.entry(one).or_insert(0) += 1);
    let counts: Vec<String> = counts.iter().map(|(word, count)| format!("{count} {word}")).collect();
    format!("summary: {}", counts.join(", "))
}

pub fn has(names: &[String], name: &str) -> bool {
    names.iter().any(|one| one == name)
}

pub fn members(document: &Value) -> Vec<(String, Value)> {
    document.dict().unwrap_or_default().to_vec()
}

pub fn member<'a>(items: &'a mut [(String, Value)], name: &str) -> Option<&'a mut Value> {
    items.iter_mut().find(|(known, _)| known == name).map(|(_, value)| value)
}

pub fn put(items: &mut Vec<(String, Value)>, name: &str, value: Value) {
    match member(items, name) {
        Some(found) => *found = value,
        None => items.push((name.into(), value)),
    }
}
