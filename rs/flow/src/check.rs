//! Revalidate stored state without replaying transitions. Keep independent faults in workflow-check order.
use std::collections::BTreeSet;
use std::mem::discriminant;

use base::error::{Found, Trouble, wrong};
use base::json::Value::{self, Bool, Null};
use kernel::python::str_of;
use kernel::safe_fs::{self, Kind, Name};
use kernel::workflow_store::refuse_incomplete;
use proofs::Judge;

use crate::rules::{active, identity, limit, manifest, read_list, spec, validate_feature_list};

pub fn work_record_names(j: &Judge) -> Found<Vec<String>> {
    let mut records = vec![];
    let mut invalid = vec![];
    for (name, kind) in safe_fs::list(j.root(), &Name::new("progress/work")?)? {
        if name.starts_with('.') || !name.ends_with(".json") {
            continue;
        }
        if kind != Kind::File {
            let what = if kind == Kind::Link { "symlink" } else { "other" };
            invalid.push(format!("progress/work/{name} must be a regular file, not a {what}"));
        } else {
            records.push(name);
        }
    }
    if invalid.is_empty() { Ok(records) } else { wrong(invalid.join("\n")) }
}

#[derive(Default)]
struct Faults(Vec<Trouble>);

impl Faults {
    fn note(&mut self, message: impl Into<String>) {
        self.0.push(Trouble::Other(message.into()));
    }

    fn collect<T>(&mut self, answer: Found<T>) -> Option<T> {
        match answer {
            Ok(value) => Some(value),
            Err(error) => {
                if !self.0.contains(&error) {
                    self.0.push(error);
                }
                None
            }
        }
    }

    fn finish(mut self, report: String) -> Found<String> {
        match self.0.len() {
            0 => Ok(report),
            1 => Err(self.0.remove(0)),
            _ => {
                let message = self.0.iter().map(ToString::to_string).collect::<Vec<_>>().join("\n");
                let first = &self.0[0];
                if self.0.iter().any(|e| discriminant(e) != discriminant(first)) {
                    return wrong(message);
                }
                Err(match first {
                    Trouble::Late(_) => Trouble::Late(message),
                    Trouble::Refused(_) => Trouble::Refused(message),
                    Trouble::Missing(_) => Trouble::Missing(message),
                    Trouble::Other(_) => Trouble::Other(message),
                    Trouble::Stopped(signal) => Trouble::Stopped(*signal),
                })
            }
        }
    }
}

#[test]
fn r4_fault_kinds() {
    use Trouble::{Late, Missing, Other, Refused};
    for kind in [Late, Refused, Missing, Other] {
        let faults = Faults(vec![kind("one".into()), kind("two".into())]);
        assert_eq!(faults.finish(String::new()), Err(kind("one\ntwo".into())));
    }
    let mixed = Faults(vec![Late("one".into()), Missing("two".into()), Refused("three".into())]);
    assert_eq!(mixed.finish(String::new()), Err(Other("one\ntwo\nthree".into())));
}

fn id(f: &Value) -> String {
    str_of(f.get("id").unwrap_or(&Null))
}

/// A request for changes holds a place on entry, but must not prevent the project from checking the fix.
fn capacity(j: &Judge, data: &Value, features: &[Value], faults: &mut Faults) {
    let max = faults.collect(limit(data));
    let mut building = vec![];
    for f in features.iter().filter(|f| active(f)) {
        if let Some(None) = faults.collect(proofs::decision(j, f)) {
            building.push(id(f));
        }
    }
    if let Some(max) = max
        && building.len() > max
    {
        faults.note(format!("maxConcurrent {max} exceeded: {}", building.join(", ")));
    }
}

fn approved(j: &Judge, features: &[Value], faults: &mut Faults) -> usize {
    let (mut seen, mut duplicates) = (BTreeSet::new(), BTreeSet::new());
    for name in features.iter().filter_map(|f| f.get("id")?.text()) {
        if !seen.insert(name) {
            duplicates.insert(name);
        }
    }
    let mut bound = 0;
    for f in features.iter().filter(|f| active(f) && f.get("sdd") != Some(&Bool(false))) {
        if matches!(f.get("spec_approval"), None | Some(Null)) {
            continue;
        }
        let Some((name, _)) = faults.collect(identity(f)) else { continue };
        if duplicates.contains(name) {
            faults.collect::<()>(wrong(format!("feature not found or duplicated: {name}")));
        } else if faults.collect(spec(j, f).and_then(|texts| texts.verify(f))).is_some() {
            bound += 1;
        }
    }
    bound
}

// A damaged proof can stop exceptions before it reports the other unclosed features.
// Retain the original refusal even if the damaged file changes during diagnosis.
fn exceptions(j: &Judge, features: &[Value], faults: &mut Faults) -> String {
    if let Some(report) = faults.collect(proofs::exceptions(j, features)) {
        return report;
    }
    let mut damaged = false;
    let mut readable = vec![];
    for f in features
        .iter()
        .filter(|f| f.get("status").and_then(Value::text) == Some("done") && f.get("proofs").is_some_and(Value::is_true))
    {
        if faults.collect(proofs::noted(j, f)).is_some() {
            readable.push(f.clone());
        } else {
            damaged = true;
        }
    }
    if damaged && !readable.is_empty() {
        faults.collect(proofs::exceptions(j, &readable));
    }
    String::new()
}

/// An incomplete transaction or a managed project has no unmanaged snapshot to judge.
pub fn check_repository(j: &Judge) -> Found<String> {
    refuse_incomplete(j.root())?;
    manifest(j)?;
    let mut faults = Faults::default();
    let records = faults.collect(work_record_names(j)).is_some_and(|names| !names.is_empty());
    let Some(state) = faults.collect(read_list(j)) else { return faults.finish(String::new()) };
    let Some((_, data)) = state else {
        if records {
            return wrong("work records exist without feature_list.json");
        }
        return faults.finish("[SKIP] strict workflow (no feature_list.json and no team_policy)".into());
    };
    let features = validate_feature_list(&data)?;
    let hooks: Vec<_> = features.iter().filter(|f| f.get("pending_hook").is_some_and(Value::is_true)).map(id).collect();
    if !hooks.is_empty() {
        faults.note(format!("failed lifecycle hook for {} requires explicit recovery (workflow-recover)", hooks.join(", ")));
    }
    capacity(j, &data, features, &mut faults);
    if records {
        faults.note("work records require team_policy; examples are not active defaults");
    }
    let unusual = exceptions(j, features, &mut faults);
    let bound = approved(j, features, &mut faults);
    let warning = if unusual.is_empty() { String::new() } else { format!("\n  [WARN] not as usual: {unusual}") };
    faults.finish(format!(
        "[SKIP] strict workflow (no team_policy opt-in; declared in .agents/agentic.json); {bound} in-progress approved spec(s) unchanged{warning}"
    ))
}
