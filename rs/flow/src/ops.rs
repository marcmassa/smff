//! Operations only. The command boundary guards human decisions and publishes events.
use base::error::{Found, Trouble, wrong};
use base::json::Value::{self, *};
use kernel::python::str_of;
use kernel::workflow_store::{self as store, locked};
use kernel::{approval, optional};
use proofs::{Judge, Review};

use crate::rules::{self, identity};
use crate::state::{self, Proof, State, object, remove, set, text};
use crate::{Services, Transition};

pub const COMMAND_EVENTS: [&str; 5] =
    ["on_check_pass", "on_implementation_complete", "on_implementation_start", "on_review_complete", "on_review_start"];

fn lifecycle(target: &str) -> Option<&'static str> {
    match target {
        "spec_ready" => Some("on_spec_created"),
        "in_progress" => Some("on_spec_approved"),
        "done" => Some("on_feature_done"),
        _ => None,
    }
}

pub fn registered_hooks(j: &Judge, event: &str) -> Found<Vec<Value>> {
    let manifest = rules::manifest(j)?;
    let Some(hooks) = manifest.get("hooks") else { return Ok(vec![]) };
    let Some(items) = hooks.list().filter(|items| items.iter().all(|hook| hook.dict().is_some())) else {
        return wrong(".agents/agentic.json hooks must be an array of objects");
    };
    Ok(items.iter().filter(|hook| hook.get("event").and_then(Value::text) == Some(event)).cloned().collect())
}

const RECOVERY: &str = "human-confirmation-required";

/// Use the original arguments and failure policy even if a hook edits the project.
struct Pending {
    id: String,
    name: String,
    event: String,
    marker: Value,
    hooks: Vec<Value>,
}

impl Pending {
    fn new(j: &Judge, feature: &Value, event: &str) -> Found<Option<Self>> {
        let hooks = registered_hooks(j, event)?;
        if hooks.is_empty() {
            return Ok(None);
        }
        hooks::inspect(j)?;
        let (id, name) = identity(feature)?;
        let status = feature.get("status").unwrap_or(&Null).clone();
        let marker =
            object([("event", text(event)), ("target", status), ("state", text("started")), ("recovery", text(RECOVERY))]);
        Ok(Some(Self { id: id.into(), name: name.into(), event: event.into(), marker, hooks }))
    }

    fn settle(self, j: &Judge, outcome: &mut Value) -> Found<()> {
        let event = &self.event;
        let (code, output) = hooks::run(j, event, &self.id, &self.name)?;
        let required = self.hooks.iter().any(|hook| hook.get("on_failure").and_then(Value::text) == Some("error"));
        locked(j.root(), || {
            let mut state = State::read(j, &self.id)?;
            let f = &mut state.feature;
            let mut record = state::read_record_text(j, f)?;
            let in_record = record.is_some();
            let holder = record.as_mut().map_or(&mut *f, |(_, value)| value);
            let marker = holder.get("pending_hook").unwrap_or(&Null);
            // Value::get also rejects a non-object. Other fields, including target,
            // can legitimately change while the lock is released.
            if marker.get("event").and_then(Value::text) != Some(event)
                || marker.get("state").and_then(Value::text) != Some("started")
            {
                return Err(Trouble::Late(format!(
                    "workflow state changed while the {event} hook ran (exit {code}); its outcome was not recorded, inspect and run workflow-recover"
                )));
            }
            let target = marker.get("target").unwrap_or(&Null).clone();
            set(outcome, "hook_failed", Bool(code != 0 && required));
            if code == 0 || !required {
                remove(holder, "pending_hook");
            }
            if code != 0 {
                let failure = object([
                    ("event", text(event)),
                    ("state", text("failed")),
                    ("error", Text(output)),
                    ("recovery", text(RECOVERY)),
                    ("target", target),
                ]);
                if required {
                    set(holder, "pending_hook", failure.clone());
                    set(outcome, "event", text(event));
                } else {
                    set(outcome, "hook_warning", text(event));
                }
                if in_record {
                    let key = if required { "hook_failures" } else { "hook_warnings" };
                    let mut history = holder.get(key).cloned().unwrap_or_else(|| List(vec![]));
                    let List(rows) = &mut history else { return wrong(format!("{key} must be an array")) };
                    rows.push(failure);
                    set(holder, key, history);
                }
            }
            match record {
                Some((before, updated)) => save_record(j, f, &before, &updated),
                None => state.save(j),
            }
        })
    }
}

fn save_record(j: &Judge, f: &Value, before: &str, updated: &Value) -> Found<()> {
    state::check_record(j, updated)?;
    let name = state::record_relative(f)?;
    let after = store::render_json(updated)?;
    let Some(bytes) = base::text::utf8(&after) else {
        return wrong(format!("{} contains a surrogate that cannot be written in UTF-8", name.as_str()));
    };
    if bytes.len() as u64 > base::files::LIST {
        return wrong(format!("{} would be too large to read back", name.as_str()));
    }
    kernel::safe_fs::replace_if_unchanged(j.root(), &name, Some(before), &after)
}

fn finish(j: &Judge, (mut result, pending): (Value, Option<Pending>)) -> Found<Value> {
    if let Some(hook) = pending {
        hook.settle(j, &mut result)?;
    }
    Ok(result)
}

pub fn run_lifecycle_hook(j: &Judge, id: &str, event: &str) -> Found<Value> {
    if !COMMAND_EVENTS.contains(&event) {
        return wrong(format!("unsupported command hook event: {event}"));
    }
    let started = locked(j.root(), || {
        let mut state = State::begin(j, id)?;
        let f = &mut state.feature;
        let record = state::read_record_text(j, f)?;
        let holder = record.as_ref().map_or(&*f, |(_, r)| r);
        rules::manifest(j)?;
        if holder.get("pending_hook").is_some_and(Value::is_true) {
            return wrong("a failed lifecycle hook is pending; run workflow-recover first");
        }
        let pending = Pending::new(j, f, event)?;
        let count = pending.as_ref().map_or(0, |p| p.hooks.len());
        if let Some(hook) = &pending {
            if let Some((before, mut updated)) = record {
                set(&mut updated, "pending_hook", hook.marker.clone());
                save_record(j, f, &before, &updated)?;
            } else {
                set(f, "pending_hook", hook.marker.clone());
                state.save(j)?;
            }
        }
        Ok((object([("event", text(event)), ("hooks", Int(count as i64)), ("hook_failed", Bool(false))]), pending))
    })?;
    finish(j, started)
}

pub fn mutate_transition(
    j: &Judge,
    id: &str,
    target: &str,
    reason: Option<&str>,
    revision: Option<&str>,
    services: &Services<'_>,
) -> Found<Value> {
    let started = locked(j.root(), || {
        let mut state = State::begin(j, id)?;
        rules::manifest(j)?;
        optional::require_configured(j.root())?;
        let original = rules::find_feature(&state.data, id)?;
        let same = original.get("status").and_then(Value::text) == Some(target);
        if same && (target != "in_progress" || proofs::noted(j, original)?) {
            return wrong("transition must change status");
        }
        if state::read_record(j, original)?.is_some() {
            return wrong("work records exist but team_policy is not active");
        }
        let proof = matches!(target, "in_progress" | "done").then(|| Proof::read(j, original)).transpose()?;
        let asked = Transition {
            feature: original,
            target,
            record: None,
            evidence: None,
            policy: &Null,
            feature_data: &state.data,
            reason,
            revision,
            recorded_state: false,
            trusted_review: None,
        };
        // This includes check_start. An inspection error is not missing evidence.
        let validation = rules::validate_transition(j, &asked, services)?;
        let f = &mut state.feature;
        set(f, "status", text(target));
        remove(f, "blocked_from");
        if target == "blocked" {
            set(f, "blocked_from", original.get("status").unwrap().clone());
        }
        if target == "in_progress" && f.get("sdd") != Some(&Bool(false)) && f.get("spec_approval").is_none() {
            let mut approval = rules::spec(j, original)?.state(None)?;
            set(&mut approval, "assurance", text("recorded-at-transition-not-a-human-decision"));
            set(f, "spec_approval", approval);
        }
        let mut pending = None;
        if !same && let Some(event) = lifecycle(target) {
            pending = Pending::new(j, f, event)?;
            if let Some(hook) = &pending {
                set(f, "pending_hook", hook.marker.clone());
            }
        }
        let mut result = object([
            ("status", text(target)),
            ("hook_failed", Bool(false)),
            ("legacy", validation.get("legacy").unwrap().clone()),
            ("assurance", validation.get("assurance").unwrap().clone()),
        ]);
        if let Some(proof) = proof {
            proof.check(j)?;
            if target == "in_progress" {
                let version = proofs::start(j, original)?;
                set(f, "proofs", Int(version));
            } else {
                let closed = validation.get("closed").ok_or_else(|| Trouble::Other("missing closing proof".into()))?;
                proofs::close(j, original, closed)?;
                set(&mut result, "closed", closed.clone());
            }
        }
        // As in Python, a cut here leaves the list at the retryable starting state.
        state.save(j)?;
        Ok((result, pending))
    })?;
    finish(j, started)
}

/// Only the presence of --pull-request matters outside a team. Roles have no meaning here.
pub fn record_approval(
    j: &Judge,
    id: &str,
    reviewer: &str,
    evidence: &str,
    pull_request: bool,
    read: Option<&str>,
) -> Found<Value> {
    locked(j.root(), || {
        rules::manifest(j)?;
        state::approve(j, id, reviewer, evidence, pull_request, read)
    })
}

pub fn recover_hook(j: &Judge, id: &str, event: &str, author: &str, evidence: &str) -> Found<Value> {
    locked(j.root(), || {
        rules::manifest(j)?;
        state::recover(j, id, event, author, evidence)
    })
}

pub fn review_unmanaged(j: &Judge, id: &str, review: &Review<'_>) -> Found<Value> {
    locked(j.root(), || {
        rules::manifest(j)?;
        let state = State::begin(j, id)?;
        let f = &state.feature;
        if !rules::active(f) {
            let status = str_of(f.get("status").unwrap_or(&Null));
            return wrong(format!("{id} is {status}: only a feature in progress is reviewed"));
        }
        proofs::review(j, f, review)
    })
}

pub fn spec_digest_for(j: &Judge, relative: &str) -> Found<String> {
    approval::digest_from_spec_dir(&store::repository_path(j.root(), &text(relative), "spec directory")?)
}

mod hooks {
    //! Run the installed runner itself. It owns script selection, bash, per-hook
    //! deadlines and policies. A custom runner gets the same argv and environment.
    use std::ffi::OsStr;
    use std::io::{self, Read};
    use std::os::unix::ffi::OsStrExt;
    use std::os::unix::fs::PermissionsExt;
    use std::os::unix::process::ExitStatusExt;
    use std::path::Path;
    use std::process::{Command, Stdio};

    use base::error::{Found, wrong};
    use base::text::from_system;
    use kernel::safe_fs::{self, Name};
    use kernel::{look, python};
    use proofs::Judge;

    const RUNNER: &str = "hooks/run-hooks.sh";

    // read_start opens nonblocking and verifies identity and length while
    // reading. Resolve links as exec does, including a linked runner.
    fn header(file: &Path) -> Found<Option<Vec<u8>>> {
        let Some(meta) = look::seen(file)? else { return Ok(None) };
        if !meta.is_file() {
            return wrong(format!("{} is not a regular file", file.display()));
        }
        let real = file.canonicalize().map_err(|e| python::os_error(&e, file))?;
        let changed = || base::error::Trouble::Late(format!("{} changed while reading its header", file.display()));
        let name = Name::new(&base::text::from_os(real.file_name().ok_or_else(changed)?))?;
        // read_start returns one more byte than its limit.
        let bytes = safe_fs::read_start(real.parent().ok_or_else(changed)?, &name, Some(511))?.ok_or_else(changed)?;
        Ok(Some(bytes))
    }

    pub(super) fn inspect(j: &Judge) -> Found<()> {
        header(&j.root().join(RUNNER))?;
        Ok(())
    }

    // Command can retry ENOEXEC under /bin/sh. Require an executable
    // image header, not just its first word (which text can also contain).
    fn native(b: &[u8]) -> bool {
        if cfg!(target_os = "linux") {
            return b.len() >= 52
                && b.starts_with(b"\x7fELF")
                && matches!(b[4], 1 | 2)
                && matches!(b[5], 1 | 2)
                && b[6] == 1
                && b[9..16] == [0; 7];
        }
        if b.len() < 28 {
            return false;
        }
        for word in [u32::from_be_bytes, u32::from_le_bytes] {
            let at = |i| word(b[i..][..4].try_into().unwrap());
            match at(0) {
                0xfeedface | 0xfeedfacf if at(12) == 2 && at(16) > 0 && at(20) >= 8 => return true,
                0xcafebabe | 0xcafebabf if (1..=64).contains(&at(4)) && at(8) != 0 => return true,
                _ => {}
            }
        }
        false
    }

    // Darwin accepts only native interpreters and requires a newline or
    // comment within 512 bytes. Linux needs a complete name in 256 bytes
    // but may truncate optional arguments and follow another script.
    fn executable(root: &Path, b: &[u8], depth: usize) -> Found<bool> {
        if !b.starts_with(b"#!") {
            return Ok(native(b));
        }
        let linux = cfg!(target_os = "linux");
        let end = if linux { b.len().min(256) } else { b.len() };
        let line = &b[2..end];
        let ends_line = |&c: &u8| c == b'\n' || (!linux && c == b'#');
        if !linux && (depth > 0 || !line.iter().any(ends_line)) {
            return Ok(false);
        }
        let Some(start) = line.iter().position(|c| !matches!(c, b' ' | b'\t')) else { return Ok(false) };
        let text = &line[start..];
        let n = text.iter().position(|c| matches!(c, b' ' | b'\t' | 0) || ends_line(c)).unwrap_or(text.len());
        if n == 0 || linux && n == text.len() && end == 256 {
            return Ok(false);
        }
        // A missing interpreter or a recursion loop gets its own OS error.
        let path = root.join(OsStr::from_bytes(&text[..n]));
        if depth < 5
            && let Some(bytes) = header(&path)?
        {
            return executable(root, &bytes, depth + 1);
        }
        Ok(true)
    }

    // Drain a single merged pipe. Validate even the discarded prefix and keep enough
    // UTF-8 bytes for 2000 characters after universal newline conversion.
    fn tail(mut reader: io::PipeReader) -> Found<String> {
        let mut buffer = [0; 32768];
        let mut pending = 0;
        let mut last = String::new();
        loop {
            let n = reader.read(&mut buffer[pending..])?;
            if n == 0 {
                if pending != 0 {
                    return wrong("hooks/run-hooks.sh: incomplete UTF-8 output; inspect and run workflow-recover");
                }
                break;
            }
            let data = &buffer[..pending + n];
            let valid = match std::str::from_utf8(data) {
                Ok(s) => s,
                Err(e) if e.error_len().is_none() => std::str::from_utf8(&data[..e.valid_up_to()]).unwrap(),
                Err(_) => {
                    io::copy(&mut reader, &mut io::sink())?;
                    return wrong("hooks/run-hooks.sh: invalid UTF-8 output; inspect and run workflow-recover");
                }
            };
            last.push_str(valid);
            if last.len() > 16384 {
                last.drain(..last.floor_char_boundary(last.len() - 8000));
            }
            let end = valid.len();
            pending = data.len() - end;
            buffer.copy_within(end..end + pending, 0);
        }
        let out = last.replace("\r\n", "\n").replace('\r', "\n");
        let start = out.char_indices().rev().nth(1999).map_or(0, |(at, _)| at);
        Ok(from_system(&out.as_bytes()[start..]))
    }

    pub(super) fn run(j: &Judge, event: &str, id: &str, name: &str) -> Found<(i32, String)> {
        let root = j.root().canonicalize()?;
        let runner = root.join(RUNNER);
        if let Some(bytes) = header(&runner)?
            && look::seen(&runner)?.is_some_and(|meta| meta.permissions().mode() & 0o111 != 0)
        {
            // The mark already exists. An unreadable interpreter fails the
            // hook just like a spawn error, so settle it under the lock.
            match executable(&root, &bytes, 0) {
                Ok(true) => {}
                Ok(false) => return Ok((1, python::os_error(&io::Error::from_raw_os_error(8), &runner).to_string())),
                Err(error) => return Ok((1, error.to_string())),
            }
        }
        let (reader, writer) = io::pipe()?;
        let mut child = match Command::new(&runner)
            .args([event, "--feature-id", id, "--feature-name", name])
            .current_dir(root)
            .stdin(Stdio::null())
            .stdout(writer.try_clone()?)
            .stderr(writer)
            .spawn()
        {
            Ok(child) => child,
            Err(e) => return Ok((1, python::os_error(&e, &runner).to_string())),
        };
        // A notifier can still own the pipe after its parent exits.
        let output = tail(reader);
        let status = child.wait()?;
        let code = status.code().unwrap_or_else(|| -status.signal().unwrap_or(1));
        Ok((code, output?))
    }
}
