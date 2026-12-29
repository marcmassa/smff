//! Read-only workflow gates. The caller owns the list snapshot and the lock through any later write.
use base::error::{Found, Trouble, wrong};
use base::files::{LIST, MANIFEST};
use base::json::Value::{self, *};
use base::text::strip;
use kernel::python::{str_of, utf8};
use kernel::safe_fs::{self, Name};
use kernel::workflow_store::{self as store, FEATURE_LIST};
use kernel::{approval, look, spec_paths, spec_text};
use proofs::{Decision, Judge, Verdict};

use crate::{Services, Transition};

pub(crate) fn unsupported<T>(policy: &Value) -> Found<T> {
    wrong(format!("team_policy {} requires the team module, which is not supported here", kernel::python::repr(policy)))
}

/// An empty setting is no policy. A declared policy cannot fall back to structural gates.
pub fn manifest(j: &Judge) -> Found<Value> {
    let path = j.root().join(MANIFEST);
    let Some(bytes) = look::read(&path, LIST)? else {
        if look::entry(&path)?.is_some() {
            return wrong(format!("cannot read {MANIFEST} through a broken link"));
        }
        return Ok(Dict(vec![]));
    };
    let text = utf8(bytes).map_err(|why| Trouble::Other(format!("{MANIFEST}: {why}")))?;
    let data = store::parse_json(&text, MANIFEST)?;
    if data.dict().is_none() {
        return wrong(format!("{MANIFEST} must be an object"));
    }
    if let Some(policy) = data.get("team_policy").filter(|p| p.is_true()) {
        return unsupported(policy);
    }
    Ok(data)
}

fn full_required(manifest: &Value) -> Found<bool> {
    let Some(settings) = manifest.get("verification").filter(|v| v.is_true()) else { return Ok(false) };
    if settings.dict().is_none() {
        return wrong("verification must be an object");
    }
    match settings.get("require_full_before_done") {
        None => Ok(false),
        Some(Bool(required)) => Ok(*required),
        _ => wrong("verification.require_full_before_done must be a boolean"),
    }
}

pub fn validate_feature_list(data: &Value) -> Found<&[Value]> {
    match data.get("features").and_then(Value::list) {
        Some(features) if features.iter().all(|f| f.dict().is_some()) => Ok(features),
        _ => wrong("feature_list.json must be an object with a features array of objects"),
    }
}

/// Retain the original text for compare-and-swap and the entire object, including project-specific keys.
pub fn read_list(j: &Judge) -> Found<Option<(String, Value)>> {
    let state = store::read_state_json(j.root(), &Name::new(FEATURE_LIST)?)?;
    if let Some((_, data)) = &state {
        validate_feature_list(data)?;
    }
    Ok(state)
}

fn safe(field: &str) -> bool {
    // Python re.match with '$' accepts a single final LF. It remains part of the name on disk.
    let text = field.strip_suffix('\n').unwrap_or(field);
    text.as_bytes().first().is_some_and(u8::is_ascii_alphanumeric)
        && text.bytes().all(|b| b.is_ascii_alphanumeric() || b"._-".contains(&b))
}

pub(crate) fn identity(feature: &Value) -> Found<(&str, &str)> {
    let field = |key| {
        feature
            .get(key)
            .and_then(Value::text)
            .filter(|s| safe(s))
            .ok_or_else(|| Trouble::Other(format!("feature {key} is not a safe identifier")))
    };
    Ok((field("id")?, field("name")?))
}

pub fn find_feature<'a>(data: &'a Value, id: &str) -> Found<&'a Value> {
    let mut matching = validate_feature_list(data)?.iter().filter(|f| f.get("id").and_then(Value::text) == Some(id));
    let (Some(feature), None) = (matching.next(), matching.next()) else {
        return wrong(format!("feature not found or duplicated: {id}"));
    };
    identity(feature)?;
    Ok(feature)
}

/// A single reading binds both approval and the later check for unfinished tasks.
pub struct Spec {
    requirements: Vec<u8>,
    design: Vec<u8>,
    tasks: Vec<u8>,
}

pub fn spec(j: &Judge, feature: &Value) -> Found<Spec> {
    identity(feature)?;
    let root = j.root();
    let base = spec_paths::PRIMARY_BASE;
    let linked = |folder: &str| -> Found<bool> { Ok(look::entry(&root.join(folder))?.is_some_and(|m| m.is_symlink())) };
    let redirected = "spec directory must not be redirected by a symlink";
    if linked(base)? {
        return wrong(redirected);
    }
    let dir = spec_paths::gate_spec_dir(feature, base, &|name| safe_fs::exists(root, &Name::new(name)?))?;
    if linked(&dir)? {
        return wrong(redirected);
    }
    let read = |name| {
        let path = Name::new(&format!("{dir}/{name}"))?;
        let missing = || Trouble::Other(format!("missing spec artifact: {name}"));
        let entry = look::entry(&root.join(path.as_str()))?.ok_or_else(missing)?;
        if entry.is_symlink() {
            return Err(missing());
        }
        if !entry.is_file() {
            return wrong(format!("{dir}/{name} must be a regular file"));
        }
        safe_fs::read(root, &path, Some(LIST))?.ok_or_else(missing)
    };
    Ok(Spec { requirements: read("requirements.md")?, design: read("design.md")?, tasks: read("tasks.md")? })
}

impl Spec {
    pub fn state(&self, read: Option<&str>) -> Found<Value> {
        let digest = approval::spec_digest(&self.requirements, &self.design);
        if read.is_some_and(|d| d != digest) {
            return wrong("this is not the text that was read: requirements.md or design.md changed; read them again");
        }
        Ok(Dict(vec![
            ("spec_digest".into(), Text(digest)),
            ("task_digest".into(), Text(approval::task_structure_digest(&self.tasks))),
        ]))
    }

    pub(crate) fn verify<'a>(&self, feature: &'a Value) -> Found<Option<&'a Value>> {
        let Some(approval) = feature.get("spec_approval").filter(|v| **v != Null) else { return Ok(None) };
        if approval.dict().is_none() {
            return wrong("spec_approval must be an object");
        }
        let current = self.state(None)?;
        for (key, why) in [
            ("spec_digest", "approved requirements/design changed"),
            ("task_digest", "tasks.md changed beyond completion markers"),
        ] {
            if approval.get(key) != current.get(key) {
                let (id, _) = identity(feature)?;
                return wrong(format!("{id}: {why}; a human must re-approve (workflow-approve)"));
            }
        }
        Ok(Some(approval))
    }

    fn finished(self) -> Found<()> {
        let text = utf8(self.tasks)?;
        spec_text::validate_tasks(&text.replace("\r\n", "\n").replace('\r', "\n"))
    }
}

pub(crate) fn limit(data: &Value) -> Found<usize> {
    let Some(rules) = data.get("rules") else { return Ok(1) };
    if rules.dict().is_none() {
        return wrong("rules must be an object");
    }
    match rules.get("maxConcurrent") {
        None => Ok(1),
        Some(Int(n)) if *n > 0 => Ok(usize::try_from(*n).unwrap_or(usize::MAX)),
        Some(Big(n)) if !n.starts_with('-') => Ok(usize::MAX),
        _ => wrong("rules.maxConcurrent must be a positive integer"),
    }
}

pub(crate) fn active(feature: &Value) -> bool {
    feature.get("status").and_then(Value::text) == Some("in_progress")
}

fn concurrency(j: &Judge, data: &Value, feature: &Value) -> Found<()> {
    let id = feature.get("id");
    let mut others = vec![];
    for f in validate_feature_list(data)?.iter().filter(|f| active(f)) {
        // Only the feature being started needs a safe identity. Format the others after comparing ids.
        let other = f.get("id");
        if other != id && !matches!(proofs::decision(j, f)?, Some(Decision::Approved | Decision::Waived)) {
            others.push(str_of(other.unwrap_or(&Null)));
        }
    }
    let max = limit(data)?;
    if others.len() >= max {
        return wrong(format!("maxConcurrent {max} exceeded; already in_progress: {}", others.join(", ")));
    }
    Ok(())
}

fn gated(status: &str) -> bool {
    matches!(status, "spec_ready" | "in_progress" | "done")
}

fn known(status: &str) -> bool {
    gated(status) || matches!(status, "pending" | "blocked")
}

fn edge(a: &Transition<'_>, current: &str, sdd: bool) -> Found<()> {
    let to = a.target;
    let explained = a.reason.is_some_and(|v| !strip(v).is_empty());
    let illegal = || wrong(format!("illegal SDD transition: {current} -> {to}"));
    match (current, to) {
        _ if current == to => {
            if !gated(to) {
                return wrong("transition must change status");
            }
        }
        ("done", "in_progress") => {
            if !explained {
                return wrong("reopening done requires a reason");
            }
        }
        ("done", _) => return wrong("done work may only reopen to in_progress"),
        ("blocked", _) => {
            if let Some(from) = a.feature.get("blocked_from").and_then(Value::text) {
                if from != to {
                    return wrong("blocked work may only return to its previous status");
                }
            } else if to != "pending" && !(sdd && to == "spec_ready") {
                let more = if sdd { " or spec_ready" } else { "" };
                return wrong(format!("blocked work with no recorded origin may only return to pending{more}"));
            }
            if !matches!(to, "pending" | "spec_ready" | "in_progress") {
                return illegal();
            }
        }
        (_, "blocked") if sdd || current != "spec_ready" => {
            if !explained {
                return wrong("blocked transition requires a reason");
            }
        }
        ("pending", "spec_ready") | ("spec_ready", "in_progress") if sdd => {}
        ("pending", "in_progress") if !sdd => {}
        ("in_progress", "done") => {}
        _ => return illegal(),
    }
    Ok(())
}

/// Use the feature from the caller's project snapshot. A supplied managed policy (never a CLI argument)
/// requires HEAD verification when configured. Without one only proofs::judge may certify a full run.
pub fn validate_transition(j: &Judge, a: &Transition<'_>, services: &Services<'_>) -> Found<Value> {
    let f = a.feature;
    let target = a.target;
    if !known(target) {
        return wrong("unsupported target status");
    }
    let Some(current) = f.get("status").and_then(Value::text).filter(|s| known(s)) else {
        return wrong("feature status is invalid");
    };
    let (id, _) = identity(f)?;
    let listed = find_feature(a.feature_data, id)?;
    if !std::ptr::eq(listed, f) && listed != f {
        return wrong(format!("{id} differs from its entry in {FEATURE_LIST}"));
    }
    store::refuse_incomplete(j.root())?;
    let settings = manifest(j)?;
    let managed = a.policy != &Null;
    if managed && target == "done" && full_required(&settings)? {
        let (ok, why) = services.verified.passed(j, "HEAD")?;
        if !ok {
            return wrong(why);
        }
    }
    if let Some(pending) = f.get("pending_hook").filter(|v| **v != Null)
        && target != "blocked"
    {
        let event = str_of(if pending.dict().is_some() { pending.get("event").unwrap_or(&Null) } else { pending });
        return wrong(format!("failed lifecycle hook {event} requires explicit recovery (workflow-recover)"));
    }
    if managed {
        return services.policy.validate(j, a);
    }
    if a.record.is_some() {
        return wrong("work records require an active team_policy");
    }
    unmanaged(j, a, id, current, &settings)
}

fn unmanaged(j: &Judge, a: &Transition<'_>, id: &str, current: &str, settings: &Value) -> Found<Value> {
    let (f, target) = (a.feature, a.target);
    let sdd = f.get("sdd") != Some(&Bool(false));
    edge(a, current, sdd)?;
    if target == "in_progress" && (current != target || proofs::noted(j, f)?) {
        concurrency(j, a.feature_data, f)?;
    }
    let mut approval = None;
    if sdd && gated(target) {
        let texts = spec(j, f)?;
        if target != "spec_ready" {
            approval = texts.verify(f)?;
        }
        if target == "done" {
            texts.finished()?;
        }
    }
    let mut result =
        vec![("legacy".into(), Bool(true)), ("current".into(), Text(current.into())), ("target".into(), Text(target.into()))];
    if target == "in_progress" {
        proofs::check_start(j, f, approval)?;
    } else if target == "done" && current != "done" {
        match proofs::judge(j, f, full_required(settings)?, a.revision)? {
            Verdict::Missing(lacks) => return wrong(format!("{id} cannot be done yet:\n  - {}", lacks.join("\n  - "))),
            Verdict::Closed(closed) => result.push(("closed".into(), closed)),
        }
    }
    let label = if approval.is_some() { "unchanged-since-approval" } else { "not-recorded" };
    result.push(("assurance".into(), Text("no-team-policy-structural-gates-only".into())));
    result.push(("spec_approval".into(), Text(label.into())));
    Ok(Dict(result))
}
