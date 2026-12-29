//! The workflow command boundary. Parse first, then protect human decisions even
//! from checks and hooks which re-enter the program with an order's environment.
use std::env;
use std::fs::File;
use std::io::{self, Write};
use std::os::fd::AsFd;

use base::error::{Found, Trouble};
use base::json::{Json, Value};
use base::text::{path, utf8};
use kernel::{events, judge};
use proofs::{Judge, Review};

use crate::state::{self, text};
use crate::{Services, Transition, check, ops, rules};

#[path = "args.rs"]
mod args;
use args::Options;

fn human(name: &str, a: &Options<'_>) -> Option<&'static str> {
    if env::var_os("SMFF_ORDER").is_none_or(|v| v.is_empty()) {
        return None;
    }
    Some(match name {
        "approve" => "approve a spec: the person does it, in the panel or in their own terminal",
        "review" if a["--decision"] == "waived" => {
            "waive a review: the owner does it outside the order, in their own terminal or conversation"
        }
        _ => return None,
    })
}

fn validate(j: &Judge, id: &str, a: &Options<'_>, services: &Services<'_>) -> Found<Value> {
    let data = state::load_state(j)?;
    let feature = rules::find_feature(&data, id)?;
    let record = state::read_record(j, feature)?;
    let asked = Transition {
        feature,
        target: a["--target"],
        record: record.as_ref(),
        evidence: record.as_ref().and_then(|r| r.get("evidence")),
        policy: &Value::Null,
        feature_data: &data,
        reason: a.get("--reason").copied(),
        revision: a.get("--revision").copied(),
        recorded_state: false,
        trusted_review: None,
    };
    rules::validate_transition(j, &asked, services)
}

fn transition(j: &Judge, id: &str, a: &Options<'_>, services: &Services<'_>) -> Found<Value> {
    // Like _status_of, this snapshot is only for the event. The operation reads
    // again under the lock and refuses any failure to see its inputs.
    let before = state::load_state(j)
        .ok()
        .and_then(|data| rules::find_feature(&data, id).ok()?.get("status").cloned())
        .unwrap_or(Value::Null);
    let to = a["--target"];
    let result = ops::mutate_transition(j, id, to, a.get("--reason").copied(), a.get("--revision").copied(), services)?;
    if before.text() != Some(to) {
        events::emit(
            j.root(),
            "feature transitioned",
            Some(&[("feature_id".into(), text(id)), ("from_status".into(), before.clone()), ("to_status".into(), text(to))]),
            Some(&[("feature".into(), text(id)), ("from".into(), before), ("to".into(), text(to))]),
            services.listeners,
        );
    }
    Ok(result)
}

fn run(name: &str, j: &Judge, a: &Options<'_>, services: &Services<'_>) -> Found<Value> {
    let get = |key: &str| a.get(key).copied();
    match name {
        "digest" => return ops::spec_digest_for(j, a["--spec-dir"]).map(Value::Text),
        "check" => return check::check_repository(j).map(Value::Text),
        _ => {}
    }
    let id = a["--feature-id"];
    match name {
        "validate" => validate(j, id, a, services),
        "transition" => transition(j, id, a, services),
        "approve" => {
            let result = ops::record_approval(
                j,
                id,
                a["--reviewer"],
                a["--evidence-ref"],
                get("--pull-request").is_some(),
                get("--spec-digest"),
            )?;
            events::emit(j.root(), "approval recorded", None, Some(&[("feature".into(), text(id))]), services.listeners);
            Ok(result)
        }
        "review" => ops::review_unmanaged(
            j,
            id,
            &Review {
                decision: a["--decision"],
                reviewer: a["--reviewer"],
                evidence_ref: a["--evidence-ref"],
                reason: get("--reason"),
                named: get("--revision"),
                only_records: get("--only-records").is_some(),
            },
        ),
        "run-hook" => ops::run_lifecycle_hook(j, id, a["--event"]),
        "recover" => ops::recover_hook(j, id, a["--event"], a["--authorized-by"], a["--evidence-ref"]),
        _ => unreachable!(),
    }
}

// json.dumps(sort_keys=True) sorts nested dictionaries as well, including Closed.
fn sort(value: &mut Value) {
    match value {
        Value::Dict(items) => {
            items.sort_by(|x, y| x.0.cmp(&y.0));
            for (_, child) in items {
                sort(child);
            }
        }
        Value::List(items) => items.iter_mut().for_each(sort),
        _ => {}
    }
}

// Python stderr uses backslashreplace for argv bytes decoded with surrogateescape.
fn diagnostic(message: &str) {
    if let Some(line) = utf8(message) {
        let _ = writeln!(io::stderr(), "{line}");
    } else {
        let mut line = String::new();
        for part in path(message).as_os_str().as_encoded_bytes().utf8_chunks() {
            line.push_str(part.valid());
            for byte in part.invalid() {
                line.push_str(&format!("\\udc{byte:02x}"));
            }
        }
        let _ = writeln!(io::stderr(), "{line}");
    }
}

fn fail(message: &str) -> Found<u8> {
    diagnostic(&format!("[FAIL] workflow: {message}"));
    Ok(1)
}

const UNCHANGED: &str = "no change was made";

// Stdout can discard EBADF (including a read-only descriptor). Duplicate
// the descriptor without reopening the destination, and check the write.
fn output(line: &str, status: &str, code: u8) -> Found<u8> {
    let write = || -> io::Result<()> {
        let mut out = File::from(io::stdout().as_fd().try_clone_to_owned()?);
        out.write_all(format!("{line}\n").as_bytes())?;
        out.flush()
    };
    if let Err(e) = write() {
        return fail(&format!("cannot write stdout ({e}), {status}"));
    }
    Ok(code)
}

fn usage(message: &str) -> Found<u8> {
    diagnostic(message);
    Ok(2)
}

fn project(root: &str, running: Option<&str>) -> Found<Judge> {
    let root = path(if root.is_empty() { "." } else { root });
    let root = root.canonicalize().map_err(|e| kernel::python::os_error(&e, &root))?;
    // Keep the digest and remedy even on a long checkout path.
    judge::of(&root, running.unwrap_or_default()).map_err(|error| match error {
        Trouble::Stopped(_) | Trouble::Refused(_) => error,
        _ => Trouble::Refused(base::text::visible(error.said(), false)),
    })
}

pub(crate) fn team(command: &str, argv: &[String], running: Option<&str>) -> Found<u8> {
    let name = command.strip_prefix("workflow-").unwrap();
    let (root, _) = match args::project(argv) {
        Ok(request) => request,
        Err(message) => return usage(&message),
    };
    let j = project(root, running)?;
    if let Err(reason) = kernel::optional::require_command(j.root(), command) {
        return fail(reason.said());
    }
    match args::parse(name, argv) {
        Ok(None) => output(&args::help(name), UNCHANGED, 0),
        Err(message) => usage(&message),
        Ok(Some(_)) => match rules::manifest(&j) {
            Ok(_) => fail("this operation requires an active team_policy in .agents/agentic.json"),
            Err(reason) => fail(reason.said()),
        },
    }
}

/// Guard human decisions before any project lookup. Keep a stop intact
/// for the dispatcher's 128 + signal, even when a pending hook remains.
pub(crate) fn main(command: &str, argv: &[String], running: Option<&str>, services: &Services<'_>) -> Found<u8> {
    let name = command.strip_prefix("workflow-").unwrap_or("digest");
    let (root, a) = match args::parse(name, argv) {
        Ok(Some(request)) => request,
        Ok(None) => return output(&args::help(name), UNCHANGED, 0),
        Err(message) => return usage(&message),
    };
    if let Some(what) = human(name, &a) {
        return fail(&format!("an order cannot {what}"));
    }
    let j = project(root, running)?;
    if name == "review" && ["--role", "--acceptance-evidence"].iter().any(|key| a.get(key).is_some_and(|s| !s.is_empty())) {
        if let Err(reason) = rules::manifest(&j) {
            return fail(reason.said());
        }
        return fail("--role and --acceptance-evidence are for a project with a team_policy: take them out");
    }
    // Only these values become decision text. Paths still accept raw OS bytes.
    for field in ["--reviewer", "--authorized-by", "--evidence-ref", "--reason"] {
        if (field != "--reason" || name == "review") && a.get(field).is_some_and(|s| utf8(s).is_none()) {
            return fail(&format!("{field} is not valid UTF-8"));
        }
    }
    match run(name, &j, &a, services) {
        Err(stop @ Trouble::Stopped(_)) => Err(stop),
        Err(e) if name == "check" => fail(&e.to_string().replace('\n', "\n[FAIL] workflow: ")),
        Err(e) => fail(&e.to_string()),
        Ok(Value::Text(line)) => output(&line, UNCHANGED, 0),
        Ok(mut result) => {
            sort(&mut result);
            let code = u8::from(result.get("hook_failed").is_some_and(Value::is_true));
            let status = match name {
                "validate" => UNCHANGED,
                "run-hook" if code != 0 => "a hook failed",
                "run-hook" if result.get("hooks").is_some_and(Value::is_true) => "the hooks ran",
                "run-hook" => UNCHANGED,
                "transition" if code != 0 => "the change was made but a hook failed",
                _ => "the change was made",
            };
            output(&result.to_json(), status, code)
        }
    }
}
