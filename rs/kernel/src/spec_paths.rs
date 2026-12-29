//! `spec_paths.py`: where the spec of a feature is. `<ID>-<name>/` is the form of today; `<name>/`, the one of before, is
//! found only while the other is not there. A feature is its entry of `feature_list.json`, which can lack anything.
use std::path::{Path, PathBuf};

use base::error::{Found, Trouble, wrong};
use base::files::real;
use base::json::Value;
use base::text::{from_os, path, quoted, strip};

use crate::look;
use crate::optional::{below, there};
use crate::python::{Broken, loads, read_text};

const LIST: &str = "feature_list.json";

pub const SPEC_BASES: [&str; 2] = ["specs", ".kiro/specs"];
pub const PRIMARY_BASE: &str = SPEC_BASES[0];

/// Whether a relative path is there. A verification asks a revision of Git, which can fail; the rest, the working tree, where
/// a link counts (`in_tree`). A gate stops at an error: to take it as "not there" would let the folder of before pass.
pub type Exists<'a> = &'a dyn Fn(&str) -> Found<bool>;

pub fn in_tree(root: &Path) -> impl Fn(&str) -> Found<bool> {
    move |relative| {
        let Some(place) = below(root, &[relative]) else { return Ok(false) };
        // A link counts wherever it leads.
        Ok(there(look::entry, &place)?.is_some())
    }
}

pub fn spec_dir_name(feature: &Value) -> Found<String> {
    match (text(feature, "id"), text(feature, "name")) {
        (Some(id), Some(name)) => Ok(format!("{id}-{name}")),
        _ => wrong("a spec directory needs the feature id and name from feature_list.json"),
    }
}

pub fn dir_names(feature: &Value) -> Vec<String> {
    let mut names: Vec<String> = spec_dir_name(feature).into_iter().collect();
    names.extend(text(feature, "name").map(String::from)); // never the same: the first is longer
    names
}

pub fn spec_dir_relative(feature: &Value, base: &str) -> Found<String> {
    Ok(format!("{base}/{}", spec_dir_name(feature)?))
}

pub fn spec_dir_forms(feature: &Value, base: &str) -> Found<(String, String)> {
    Ok((spec_dir_relative(feature, base)?, format!("{base}/{}", text(feature, "name").unwrap_or_default())))
}

/// The folder that is there; with `marker`, only one that has that file.
pub fn find_spec_dir(root: &Path, feature: &Value, bases: &[&str], marker: Option<&str>) -> Found<Option<PathBuf>> {
    let marker = marker.filter(|marker| !marker.is_empty());
    for name in dir_names(feature) {
        for base in bases {
            let Some(folder) = below(root, &[base, &name]) else { continue };
            let place = marker.map_or_else(|| Some(folder.clone()), |marker| below(&folder, &[marker]));
            let Some(place) = place else { continue };
            let found = there(look::seen, &place)?;
            if found.is_some_and(|found| if marker.is_some() { found.is_file() } else { found.is_dir() }) {
                return Ok(Some(folder));
            }
        }
    }
    Ok(None)
}

pub fn resolve_spec_dir(root: &Path, feature: &Value, bases: &[&str], marker: Option<&str>) -> Found<PathBuf> {
    if let Some(found) = find_spec_dir(root, feature, bases, marker)? {
        return Ok(found);
    }
    let Some(base) = bases.first() else { return wrong("a new spec needs a folder to be in") };
    let name = spec_dir_name(feature)?;
    below(root, &[base, &name]).map_or_else(|| wrong(format!("no folder can have the name {}", quoted(&name))), Ok)
}

/// The folders that a gate accepts: the form of today, and the one of before while the other is not there.
pub fn accepted_spec_dirs(feature: &Value, base: &str, exists: Exists) -> Found<Vec<String>> {
    let (new, old) = spec_dir_forms(feature, base)?;
    Ok(if exists(&new)? { vec![new] } else { vec![new, old] })
}

pub fn gate_spec_dir(feature: &Value, base: &str, exists: Exists) -> Found<String> {
    let mut accepted = accepted_spec_dirs(feature, base, exists)?;
    Ok(if accepted.len() == 2 && exists(&accepted[1])? { accepted.remove(1) } else { accepted.remove(0) })
}

pub fn feature_for_dir<'a>(features: &'a [Value], name: &str) -> Option<&'a Value> {
    let named = |feature: &&Value| spec_dir_name(feature).is_ok_and(|found| found == name);
    let before = |feature: &&Value| feature.get("name").and_then(Value::text) == Some(name);
    features.iter().find(named).or_else(|| features.iter().find(before))
}

/// The entries of `feature_list.json`; none when it is missing. For one that is broken or cannot be read, Python gives none too.
pub fn load_features(root: &Path) -> Found<Vec<Value>> {
    let said = match read_text(&root.join(LIST)) {
        Ok(said) => said,
        Err(Trouble::Missing(_)) => return Ok(Vec::new()),
        Err(why) => return Err(why),
    };
    let data = match loads(&said) {
        Ok(data) => data,
        Err(Broken::Deep) => return wrong(format!("{LIST} is nested too deep")),
        Err(Broken::Said(why)) => return wrong(format!("{LIST} is not valid JSON: {why}")),
    };
    let features = data.get("features").and_then(Value::list).unwrap_or_default();
    Ok(features.iter().filter(|feature| feature.dict().is_some()).cloned().collect())
}

/// What the file prints when a hook runs it: the folder of the feature with this ID or name, relative to the root.
pub fn printed(root: &Path, asked: &str) -> Found<String> {
    let root = path(&real(&from_os(root.as_os_str())));
    let features = load_features(&root)?;
    let is_it = |feature: &&Value| ["id", "name"].iter().any(|key| feature.get(key).and_then(Value::text) == Some(asked));
    let Some(feature) = features.iter().find(is_it) else { return wrong(format!("no feature {asked} in {LIST}")) };
    let found = resolve_spec_dir(&root, feature, &SPEC_BASES, None)?;
    let said = |place: &Path| from_os(place.as_os_str());
    match found.strip_prefix(&root).map(said) {
        Ok(inside) if inside.is_empty() => Ok(".".into()),
        Ok(inside) => Ok(inside),
        Err(_) => wrong(format!("{} is not in the subpath of {}", quoted(&said(&found)), quoted(&said(&root)))),
    }
}

fn text<'a>(feature: &'a Value, name: &str) -> Option<&'a str> {
    feature.get(name).and_then(Value::text).filter(|said| !strip(said).is_empty())
}

#[cfg(test)]
#[path = "../tests/unit/spec_paths.rs"]
mod tests;
