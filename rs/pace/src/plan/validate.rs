//! Keep the order of diagnostics: all ids, then each declaration, then edges, then a cycle.
//! Even a check outside the requested run reserves its names and must be valid.
use std::collections::{HashMap, HashSet};

use base::error::{Found, Trouble, wrong};
use base::json::Value;
use base::text::strip;
use checks::{Check, Stage};

use super::{id, in_run, is_heavy, names_of, strings, words};

fn name(value: &Value) -> bool {
    value.text().is_some_and(|s| !strip(s).is_empty())
}

fn positive(value: &Value) -> bool {
    match value {
        Value::Int(n) => *n > 0,
        Value::Big(s) => !s.starts_with('-'),
        Value::Float(x) => *x > 0.0,
        _ => false,
    }
}

fn own(check: &Check) -> Found<()> {
    let bad = |reason: &str| wrong(format!("{}: {reason}", id(check)));
    let Some(command) =
        check.get("command").and_then(Value::list).filter(|args| !args.is_empty() && args.iter().all(|arg| arg.text().is_some()))
    else {
        return bad("`command` must be a nonempty array of strings");
    };
    for key in ["required", "cache", "timeout_seconds", "heavy", "cores", "parts", "uses", "needs", "group"] {
        let Some(value) = check.get(key) else { continue };
        let names = || value.list().is_some_and(|a| a.iter().all(name));
        let reason = match key {
            "required" | "cache" | "heavy" if !matches!(value, Value::Bool(_)) => "true or false",
            "timeout_seconds" if !positive(value) => "a number of seconds over 0",
            "cores" if !matches!(value, Value::Int(1..=64)) => "a whole number from 1 to 64",
            "parts" if !matches!(value, Value::Int(2..=16)) => "a whole number from 2 to 16",
            "uses" if !names() => "an array of names",
            "needs" if !names() => "an array of check ids",
            "group" if !name(value) => "a name",
            _ => continue,
        };
        return bad(&format!("`{key}` must be {reason}"));
    }
    let has = |word: &str| command.iter().any(|arg| arg.text().is_some_and(|s| s.contains(word)));
    if check.get("parts").is_some() && !has("{part}") {
        return bad("it has `parts`, and its command has no {part}");
    }
    if has("{file}") && !stages(check)?.iter().all(|s| *s == "edit") {
        return bad("its command has {file}, which is only for a check whose `when` is `edit` alone");
    }
    scoped(check)?;
    Ok(())
}

pub(super) fn scoped(check: &Check) -> Found<bool> {
    match check.get("paths") {
        None | Some(Value::Null) => Ok(false),
        Some(Value::List(list)) if !list.is_empty() && list.iter().all(|v| v.text().is_some_and(|s| !s.is_empty())) => Ok(true),
        _ => wrong(format!("{}: paths must be a nonempty array of glob strings", id(check))),
    }
}

// As in Python, validation consults 'when' only for {file} and dependencies.
// Building the plan asks it of every declaration, before filtering by group.
pub(super) fn stages(check: &Check) -> Found<Vec<&str>> {
    let Some(when) = check.get("when") else { return Ok(vec!["delivery"]) };
    if let Some(list) = when.list()
        && !list.is_empty()
        && list.iter().all(|v| matches!(v.text(), Some("edit" | "phase" | "delivery" | "full")))
    {
        return Ok(list.iter().filter_map(Value::text).collect());
    }
    wrong(format!("{}: when must be a nonempty array of edit, phase, delivery, full", id(check)))
}

fn edge(check: &Check, need: &Check) -> Found<()> {
    let (a, b) = (id(check), id(need));
    if is_heavy(need)? && !is_heavy(check)? {
        return wrong(format!("{a}: it is light and needs {b}, which is heavy and runs later"));
    }
    for run in [Stage::Phase, Stage::Delivery, Stage::Full] {
        if in_run(check, run)? && !in_run(need, run)? {
            let more = if run == Stage::Phase { ", where the light checks of `delivery` with `paths` also run" } else { "" };
            return wrong(format!("{a}: it needs {b}, which is not part of {}{more}", words(run)));
        }
    }
    Ok(())
}

pub(super) fn validate(checks: &[Check]) -> Found<()> {
    let mut declared = HashMap::new();
    for (place, check) in checks.iter().enumerate() {
        if !check.get("id").is_some_and(name) {
            return wrong(format!("check number {}: it must be an object with an `id`", place + 1));
        }
        if declared.insert(id(check), check).is_some() {
            return wrong(format!("{}: another check has the same id", id(check)));
        }
    }
    for check in checks {
        own(check)?;
        if check.get("parts").is_some()
            && let Some(part) = names_of(check).iter().find(|n| declared.contains_key(n.as_str()))
        {
            return wrong(format!("{}: its part {part} has the id of another check", id(check)));
        }
    }
    let mut waiting = HashMap::<_, Vec<_>>::new();
    let mut counts = HashMap::new();
    for check in checks {
        let needs = strings(check, "needs");
        for &need in &needs {
            let Some(other) = declared.get(need) else {
                return wrong(format!("{}: it needs {need}, which `quality_checks` does not declare", id(check)));
            };
            edge(check, other)?;
            waiting.entry(need).or_default().push(id(check));
        }
        counts.insert(id(check), needs.len());
    }

    // Peel off all free vertices in linear time. Among the survivors follow the
    // first surviving edge, in declaration order, to print exactly Python's cycle.
    let mut free: Vec<_> = counts.iter().filter_map(|(&k, &v)| (v == 0).then_some(k)).collect();
    while let Some(done) = free.pop() {
        for user in waiting.remove(done).unwrap_or_default() {
            let count = counts.entry(user).or_default();
            *count -= 1;
            if *count == 0 {
                free.push(user);
            }
        }
    }
    let mut seen = HashSet::new();
    let mut path = vec![];
    let Some(mut at) = checks.iter().map(id).find(|key| counts[key] != 0) else { return Ok(()) };
    while seen.insert(at) {
        path.push(at);
        at = strings(declared[at], "needs")
            .into_iter()
            .find(|key| counts[key] != 0)
            .ok_or_else(|| Trouble::Other("lost a dependency in a circle".into()))?;
    }
    path.push(at);
    let circle = path.iter().copied().skip_while(|&key| key != at).collect::<Vec<_>>().join(" -> ");
    wrong(format!("{at}: its `needs` form a circle: {circle}"))
}
