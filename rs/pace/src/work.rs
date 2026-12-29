//! A phase takes one shared turn. Its private journal carries complete Outcomes to
//! checks::phase, which owns ordering diagnostics, truncating tails and grouping parts.
use std::collections::HashMap;
use std::env;
use std::fs::{self, DirBuilder, OpenOptions};
use std::io::{BufRead, BufReader, Read, Write};
use std::os::unix::fs::{DirBuilderExt, MetadataExt, OpenOptionsExt};
use std::path::{Path, PathBuf};
use std::process::Stdio;

use base::error::{Found, Trouble, wrong};
use base::files::{LIST, mark_of};
use base::json::{
    Json,
    Value::{self, Bool, Dict, Float, List, Text},
    parse,
};
use base::text::path;
use checks::{Asked, Check, Judge, Launch, Outcome, Stage, inputs, judge, limits::Pool, quality, run::Result, turns};
use kernel::{look, python::os_error};
use rustix::fs::OFlags;

use crate::{plan, planner};

pub(super) fn declared(asked: &Asked) -> Found<Vec<Check>> {
    let mut checks = quality::declared_checks(&asked.declarations, true)?;
    if asked.stage == Stage::Phase {
        if let Some(reason) = plan::wrong(&checks)? {
            return wrong(reason);
        }
        for check in &mut checks {
            if inputs::stages_of(check)?.iter().any(|s| s == "phase")
                && let Dict(fields) = check
            {
                fields.retain(|(k, _)| k != "required");
                fields.push(("required".into(), Bool(true)));
            }
        }
    }
    Ok(checks)
}

struct Folder(PathBuf);

impl Folder {
    fn new() -> Found<Self> {
        let configured = ["TMPDIR", "TEMP", "TMP"].into_iter().filter_map(env::var_os).filter(|s| !s.is_empty());
        for place in configured.chain(["/tmp", "/var/tmp", "/usr/tmp", "."].map(Into::into)) {
            let folder = std::path::absolute(place)?.join(format!("harness-phase-{}", turns::nonce()));
            if DirBuilder::new().mode(0o700).create(&folder).is_ok() {
                return Ok(Self(folder));
            }
        }
        wrong("No usable temporary directory found for the phase checks")
    }
}

impl Drop for Folder {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

type Expected = HashMap<String, (String, bool)>;

/// A signal takes precedence over any verdict. A limit can interrupt a record,
/// but does not erase the reports that the planner finished writing before it.
pub fn run(judge: &Judge, asked: &Asked, tell: &mut dyn FnMut(Outcome) -> Found<()>) -> Found<bool> {
    if asked.stage != Stage::Phase {
        return crate::run::run(judge, asked, tell);
    }
    let mut pending = Expected::new();
    for check in declared(asked)? {
        if plan::in_run(&check, Stage::Phase)? {
            let id = check.get("id").and_then(Value::text).expect("validated check");
            let required = check.get("required").is_none_or(Value::is_true);
            for name in plan::names_of(&check) {
                pending.insert(name, (id.to_owned(), required));
            }
        }
    }
    if pending.is_empty() {
        return Ok(true);
    }
    let folder = Folder::new()?;
    let said = folder.0.join("said");
    let command = Launch {
        argv: vec![
            env::current_exe()?.into(),
            turns::WORKER.into(),
            "phase".into(),
            asked.declarations.clone().into(),
            judge.root().into(),
            said.clone().into(),
        ],
        cwd: None,
        env: env::vars_os().collect(),
        stdin: Stdio::inherit(),
        stdout: Stdio::null(),
        stderr: Stdio::inherit(),
    };
    let code = match turns::run(command, None, false, Pool::Checks, &*planner(judge.root())) {
        Ok(code) => code,
        Err(stop @ Trouble::Stopped(_)) => return Err(stop),
        Err(error) => {
            // The supervisor itself may lose its process list during cleanup.
            // Report the earlier outcomes, but keep the original cause of failure.
            let _ = read(&said, 1, pending, tell);
            return Err(error);
        }
    };
    if matches!(code - 128, 1 | 2 | 15) {
        return Err(Trouble::Stopped(code - 128));
    }
    read(&said, code, pending, tell)
}

fn encode(outcome: Outcome) -> Value {
    let lines = |v: Vec<String>| List(v.into_iter().map(Text).collect());
    match outcome {
        Outcome::Lines(v) => List(vec![lines(v)]),
        Outcome::Check { id, name, required, result } => List(vec![
            Text(id),
            Text(name),
            Bool(required),
            Bool(result.passed),
            Bool(result.succeeded),
            Float(result.seconds),
            lines(result.lines),
        ]),
    }
}

fn strings(lines: &[Value]) -> Found<Vec<String>> {
    lines.iter().map(|s| s.text().map(String::from).ok_or_else(|| Trouble::Other("invalid phase output".into()))).collect()
}

// Bound individual records, not the number of checks. A partial last line,
// even a parseable one, cannot authorize success. Never accept a second end.
fn read(said: &Path, code: i32, mut pending: Expected, tell: &mut dyn FnMut(Outcome) -> Found<()>) -> Found<bool> {
    let limit = code == 125;
    if limit {
        // The supervisor gives details on stderr. JSON callers see only the
        // phase findings, even when the last record was interrupted.
        tell(Outcome::Lines(vec!["[FAIL] the checks of the phase did not end well: exit 125 (resource limit exceeded)".into()]))?;
    }
    let cut = || Trouble::Other(format!("exit {code}, incomplete phase result in {}", said.display()));
    let Some(before) = look::entry(said)? else {
        return if limit { Ok(false) } else { Err(cut()) };
    };
    if !before.is_file() || before.nlink() != 1 {
        return Err(cut());
    }
    let flags = (OFlags::NOFOLLOW | OFlags::NONBLOCK | OFlags::NOCTTY).bits() as i32;
    let file = OpenOptions::new().read(true).custom_flags(flags).open(said).map_err(|e| os_error(&e, said))?;
    let same = |m: &fs::Metadata| before.dev() == m.dev() && mark_of(&before) == mark_of(m);
    if !same(&file.metadata()?) {
        return Err(cut());
    }
    let mut input = BufReader::new(&file);
    let mut line = Vec::new();
    let mut end = None;
    let mut passed = code == 0;
    let mut size = 0;
    loop {
        line.clear();
        let n = (&mut input).take(LIST + 1).read_until(b'\n', &mut line)? as u64;
        if n == 0 {
            break;
        }
        size += n;
        if n > LIST || !line.ends_with(b"\n") || end.is_some() {
            if limit {
                return Ok(false);
            }
            return Err(cut());
        }
        let Some(List(fields)) = std::str::from_utf8(&line).ok().and_then(parse) else { return Err(cut()) };
        match fields.as_slice() {
            [Bool(ok)] => end = Some(*ok),
            [List(lines)] => tell(Outcome::Lines(strings(lines)?))?,
            [Text(id), Text(name), Bool(required), Bool(ok), Bool(succeeded), Float(seconds), List(lines)]
                if seconds.is_finite() && *seconds >= 0. =>
            {
                if pending.remove(name) != Some((id.clone(), *required)) {
                    return Err(cut());
                }
                passed &= *ok && (!required || *succeeded);
                let result = Result { passed: *ok, succeeded: *succeeded, seconds: *seconds, lines: strings(lines)? };
                tell(Outcome::Check { id: id.clone(), name: name.clone(), required: *required, result })?;
            }
            _ => return Err(cut()),
        }
    }
    if limit {
        return Ok(false);
    }
    if end.is_none()
        || !pending.is_empty()
        || size != before.len()
        || !same(&file.metadata()?)
        || !look::entry(said)?.as_ref().is_some_and(same)
    {
        return Err(cut());
    }
    Ok(passed && end == Some(true))
}

/// Write a final verdict only after the workers, their groups and stacks have finished.
pub(crate) fn main(args: &[String], running: Option<&str>) -> Found<u8> {
    turns::listen()?;
    let [root, where_, file] = args else { return wrong("check-worker phase needs ROOT WHERE FILE") };
    let asked = Asked::new(path(root), Stage::Phase);
    let judge = judge::of(&asked.declarations, running.unwrap_or_default())?.for_worktree(&path(where_))?;
    let said = path(file);
    let mut out = OpenOptions::new().write(true).create_new(true).mode(0o600).open(&said).map_err(|e| os_error(&e, &said))?;
    let mut write = |v: Value| -> Found<()> {
        let mut line = v.to_json();
        line.push('\n');
        out.write_all(line.as_bytes()).map_err(|e| os_error(&e, &said))
    };
    let passed = crate::run::run(&judge, &asked, &mut |outcome| write(encode(outcome)))?;
    turns::proceed()?;
    write(List(vec![Bool(passed)]))?;
    Ok(u8::from(!passed))
}
