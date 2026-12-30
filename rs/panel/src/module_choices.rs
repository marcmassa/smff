//! What a project asks of each module and what can be installed, taken out or repaired.
use std::collections::HashSet;

use kernel::optional::asked;

use crate::catalogue::{Module, Present, listed};
use crate::files::{LIST, MANIFEST, join, load, read_bytes};
use crate::inventory::{INVENTORY, selected};
use crate::json::{Value, parse};
use crate::text::{cut, visible};
use crate::values::dict;

const FEW: usize = 5;
const LONG: usize = 80;

fn asks(manifest: &Value, module: &Module) -> Option<Value> {
    let all = listed(std::slice::from_ref(module));
    let mut seen = HashSet::new();
    let mut reasons = asked(manifest, &all, &all.modules[0]).unwrap_or_default();
    reasons.retain(|reason| seen.insert(reason.clone()));
    let short = |reason: &String| {
        let start = cut(reason, LONG);
        visible(&format!("{start}{}", if start.len() < reason.len() { "…" } else { "" }), false)
    };
    let by: Vec<String> = reasons.iter().take(FEW).map(short).collect();
    (!by.is_empty()).then(|| dict!("by" => by, "more" => reasons.len().saturating_sub(FEW)))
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
    let Some((has, manifest)) = has.and_then(|has| Some((has, manifest(root)?))) else { return (Value::Dict(Vec::new()), None) };
    let needs = modules.iter().filter_map(|module| Some((module.name.clone(), asks(&manifest, module)?)));
    (Value::Dict(needs.collect()), can(root, modules, has, &manifest))
}
