//! What a project asks of each module and what can be installed, taken out or repaired.
use std::collections::HashSet;

use crate::catalogue::{Module, Present};
use crate::files::{LIST, MANIFEST, join, load, read_bytes};
use crate::inventory::{INVENTORY, selected, written};
use crate::json::{Value, parse};
use crate::text::{cut, visible};
use crate::values::dict;

const FEW: usize = 5;
const LONG: usize = 80;
const SELECTORS: [&str; 2] = ["{affected:cargo}", "{owners:cargo}"];

fn on(mut value: &Value, setting: &str, default: bool) -> bool {
    let mut parts = setting.split('.');
    let name = parts.next_back().unwrap();
    for holder in parts {
        let Some(inner) = value.get(holder) else { return false };
        if inner.dict().is_none() {
            return inner.is_true();
        }
        value = inner;
    }
    let Some(value) = value.get(name) else { return default };
    match value.dict() {
        Some(items) => items.iter().any(|(_, one)| one.is_true() || one.dict() == Some(&[])),
        None => value.is_true(),
    }
}

fn asks(manifest: &Value, module: &Module) -> Option<Value> {
    let mut seen = HashSet::new();
    let mut by = Vec::new();
    let mut add = |reason: String| {
        if seen.contains(&reason) {
            return;
        }
        if by.len() < FEW {
            let start = cut(&reason, LONG);
            let mut shown = start.to_string();
            if start.len() < reason.len() {
                shown.push('…');
            }
            by.push(Value::Text(visible(&shown, false)));
        }
        seen.insert(reason);
    };
    for (key, default) in &module.settings {
        if on(manifest, key, *default) {
            add(key.clone());
        }
    }
    if module.paths.iter().any(|path| path == ".agents/lib/affected.py") {
        for check in manifest.get("quality_checks").and_then(Value::list).unwrap_or_default() {
            let Some(command) = check.get("command").and_then(Value::list) else { continue };
            let mut used = [false; SELECTORS.len()];
            for part in command.iter().filter_map(Value::text) {
                if let Some(i) = SELECTORS.iter().position(|&selector| part == selector)
                    && !std::mem::replace(&mut used[i], true)
                {
                    let id = check.get("id");
                    let name = id.and_then(Value::text).map_or_else(|| written(id), str::to_string);
                    add(format!("{name}: {part}"));
                }
            }
        }
    }
    (!by.is_empty()).then(|| dict!("by" => by, "more" => seen.len().saturating_sub(FEW)))
}

fn can(root: &str, modules: &[Module], has: &Present, manifest: &Value) -> Option<Value> {
    let selection = selected(manifest, modules).ok()?;
    // Only membership in the record counts here. An old installation need not
    // have the versions and file digests required for a full update plan.
    let record = load(&join(root, INVENTORY), &[root.to_string()]).ok()?;
    let files = record.get("files")?;
    let recorded = |path: &String| match files {
        Value::Dict(_) => files.get(path).is_some(),
        Value::List(items) => items.iter().any(|one| one.text() == Some(path)),
        Value::Text(text) => text.contains(path),
        _ => false,
    };
    if !matches!(files, Value::Dict(_) | Value::List(_) | Value::Text(_)) {
        return None;
    }
    let (mut put, mut take, mut part) = (Vec::new(), Vec::new(), Vec::new());
    for (module, (name, [here, all])) in modules.iter().zip(&has.0) {
        let chosen = selection.as_ref().is_none_or(|names| names.contains(name));
        let ours = module.paths.iter().any(recorded);
        if !chosen || !ours && here < all {
            put.push(name);
        } else if here < all {
            part.push(name);
        }
        if *here > 0 && (chosen || ours) {
            take.push(name);
        }
    }
    Some(dict!("put" => put, "take" => take, "part" => part))
}

fn manifest(root: &str) -> Option<Value> {
    let bytes = read_bytes(&join(root, MANIFEST), LIST, &[root.to_string()]).ok()?;
    parse(std::str::from_utf8(&bytes).ok()?).filter(|value| value.dict().is_some())
}

pub fn of(root: &str, modules: &[Module], has: Option<&Present>) -> (Value, Option<Value>) {
    let Some((has, manifest)) = has.zip(manifest(root)) else { return (Value::Dict(Vec::new()), None) };
    let needs = modules.iter().filter_map(|module| Some((module.name.clone(), asks(&manifest, module)?)));
    (Value::Dict(needs.collect()), can(root, modules, has, &manifest))
}
