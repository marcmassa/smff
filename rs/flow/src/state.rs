//! Workflow state. Keep the text for CAS and the ordered JSON object for editing.
use base::error::{Found, Trouble, wrong};
use base::files::LIST;
use base::json::Value::{self, *};
use base::text::{strip, utf8};
use kernel::safe_fs::{self, Name};
use kernel::workflow_store::{self as store, FEATURE_LIST};
use proofs::Judge;

use crate::rules::{self, find_feature, identity};

pub fn load_state_text(j: &Judge) -> Found<(String, Value)> {
    rules::read_list(j)?.ok_or_else(|| Trouble::Other("feature_list.json not found".into()))
}

pub fn load_state(j: &Judge) -> Found<Value> {
    Ok(load_state_text(j)?.1)
}

pub fn record_relative(feature: &Value) -> Found<Name> {
    let (_, name) = identity(feature)?;
    Name::new(&format!("progress/work/{name}.json"))
}

pub fn check_record(j: &Judge, record: &Value) -> Found<()> {
    rules::manifest(j)?;
    if record.dict().is_none() {
        return wrong("work record must be an object");
    }
    Ok(())
}

pub fn read_record_text(j: &Judge, feature: &Value) -> Found<Option<(String, Value)>> {
    let record = store::read_state_json(j.root(), &record_relative(feature)?)?;
    if let Some((_, value)) = &record {
        check_record(j, value)?;
    }
    Ok(record)
}

pub fn read_record(j: &Judge, feature: &Value) -> Found<Option<Value>> {
    Ok(read_record_text(j, feature)?.map(|(_, record)| record))
}

pub(crate) fn object<const N: usize>(items: [(&str, Value); N]) -> Value {
    Dict(items.into_iter().map(|(key, value)| (key.into(), value)).collect())
}

pub(crate) fn text(s: &str) -> Value {
    Text(s.into())
}

pub(crate) fn set(object: &mut Value, key: &str, value: Value) {
    let Dict(items) = object else { unreachable!() };
    if let Some((_, slot)) = items.iter_mut().find(|(k, _)| k == key) {
        *slot = value;
    } else {
        items.push((key.into(), value));
    }
}

pub(crate) fn remove(object: &mut Value, key: &str) {
    let Dict(items) = object else { unreachable!() };
    items.retain(|(k, _)| k != key);
}

pub(crate) struct State {
    before: String,
    pub data: Value,
    pub feature: Value,
}

impl State {
    pub fn read(j: &Judge, id: &str) -> Found<Self> {
        let (before, data) = load_state_text(j)?;
        let feature = find_feature(&data, id)?.clone();
        Ok(Self { before, data, feature })
    }

    /// These three operations refuse an interrupted team transaction before making a decision.
    pub fn begin(j: &Judge, id: &str) -> Found<Self> {
        let state = Self::read(j, id)?;
        store::refuse_incomplete(j.root())?;
        Ok(state)
    }

    pub fn save(mut self, j: &Judge) -> Found<()> {
        let Dict(entries) = &mut self.data else { unreachable!() };
        let Some((_, List(items))) = entries.iter_mut().find(|(key, _)| key == "features") else { unreachable!() };
        let same = |other: &&mut Value| other.get("id") == self.feature.get("id");
        let slot = items.iter_mut().find(same).expect("feature selected by find_feature");
        *slot = self.feature;
        let after = store::render_json(&self.data)?;
        let Some(bytes) = utf8(&after) else {
            return wrong("feature_list.json contains a surrogate that cannot be written in UTF-8");
        };
        if bytes.len() as u64 > LIST {
            return wrong(format!("{FEATURE_LIST} would be larger than {LIST} bytes"));
        }
        safe_fs::replace_if_unchanged(j.root(), &Name::new(FEATURE_LIST)?, Some(&self.before), &after)
    }
}

/// Remember the proof used for validation. The proof writer does its own
/// compare-and-replace, but a hand edit need not take the workflow lock.
pub(crate) struct Proof {
    path: Name,
    before: Option<String>,
}

impl Proof {
    pub fn read(j: &Judge, feature: &Value) -> Found<Self> {
        let (_, name) = identity(feature)?;
        let path = Name::new(&format!("progress/proofs/{name}.json"))?;
        let before = safe_fs::read_text(j.root(), &path).map_err(|e| Trouble::Other(format!("{}: {e}", path.as_str())))?;
        Ok(Self { path, before })
    }

    pub fn check(self, j: &Judge) -> Found<()> {
        if safe_fs::read_text(j.root(), &self.path)? != self.before {
            return wrong(format!("{} changed after validation; rerun the transition", self.path.as_str()));
        }
        Ok(())
    }
}

const DECLARED: &str = "declared-unmanaged-no-roles";

pub(crate) fn approve(
    j: &Judge,
    id: &str,
    reviewer: &str,
    evidence: &str,
    pull_request: bool,
    read: Option<&str>,
) -> Found<Value> {
    let mut state = State::read(j, id)?;
    let f = &mut state.feature;
    if f.get("sdd") == Some(&Bool(false)) {
        return wrong("non-sdd work has no spec approval");
    }
    if !matches!(f.get("status").and_then(Value::text), Some("spec_ready" | "in_progress" | "blocked" | "done")) {
        return wrong("approval requires a spec_ready, in_progress, blocked, or done feature");
    }
    if pull_request {
        return wrong("--pull-request applies only to repository review mode");
    }
    if strip(reviewer).is_empty() || strip(evidence).is_empty() {
        return wrong("approval requires a declared reviewer and evidence reference");
    }
    let mut decision = rules::spec(j, f)?.state(read)?;
    let digest = decision.get("spec_digest").unwrap().clone();
    set(&mut decision, "reviewer", text(reviewer));
    set(&mut decision, "evidence_ref", text(evidence));
    set(&mut decision, "assurance", text(DECLARED));
    set(f, "spec_approval", decision);
    state.save(j)?;
    Ok(object([("approved", text(id)), ("spec_digest", digest), ("assurance", text(DECLARED))]))
}

pub(crate) fn recover(j: &Judge, id: &str, event: &str, author: &str, evidence: &str) -> Found<Value> {
    let mut state = State::read(j, id)?;
    let f = &mut state.feature;
    if f.get("pending_hook").and_then(|m| m.get("event")).and_then(Value::text) != Some(event) {
        return wrong("matching failed hook event is not pending");
    }
    if strip(author).is_empty() || strip(evidence).is_empty() {
        return wrong("recovery requires a declared authorizer and evidence reference");
    }
    remove(f, "pending_hook");
    let decision = object([
        ("event", text(event)),
        ("authorized_by", text(author)),
        ("evidence_ref", text(evidence)),
        ("decision", text("human-confirmed-no-automatic-rerun")),
        ("assurance", text(DECLARED)),
    ]);
    set(f, "last_hook_recovery", decision);
    state.save(j)?;
    Ok(object([("recovered", text(event)), ("side_effects", text("not-rerun")), ("assurance", text(DECLARED))]))
}
