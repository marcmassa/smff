//! prepare and finish run on the planner thread. Only execute crosses into a worker.
use std::collections::{BTreeMap, hash_map::RandomState};
use std::env;
use std::ffi::{OsStr, OsString};
use std::fs::{self, File, OpenOptions};
use std::hash::BuildHasher;
use std::io::{self, Read, Seek, SeekFrom, Write};
use std::os::unix::fs::OpenOptionsExt;
use std::path::Path;
use std::process::Stdio;
use std::sync::Mutex;
use std::time::{Duration, Instant, SystemTime};

use base::error::{Found, Trouble, wrong};
use base::json::Value;
use base::text::{from_os, path};
use kernel::python::{os_error, str_of};
use kernel::{look, optional};
use rustix::fs::{Access, OFlags, access};

use crate::{
    Check, Decides, Judge, Launch, Selected, inputs,
    stacks::{Stacks, Start},
};

/// Digest strings and the corresponding #base records (commit, original command, dirty files).
pub type Cache = BTreeMap<String, Value>;
pub type Environment = BTreeMap<OsString, OsString>;

#[derive(Debug)]
pub struct Result {
    /// Whether this result lets the run continue. An optional failure may still let it continue.
    pub passed: bool,
    pub lines: Vec<String>,
    pub seconds: f64,
    /// Only actual successes satisfy dependencies and can be kept.
    pub succeeded: bool,
}

#[derive(Debug)]
pub struct Ready {
    pub check: Check,
    pub command: Vec<String>,
    pub env: Environment,
    pub lines: Vec<String>,
    pub digest: Option<String>,
    pub selector: Option<String>,
    pub base: Option<Value>,
    /// What `prepare` read, and when. Only for a check that goes on to its command at once.
    seen: Mutex<Option<Box<(Instant, inputs::Hashes)>>>,
}

#[derive(Debug)]
pub enum Prepared {
    Ready(Ready),
    Done(Result),
}

#[derive(Debug)]
pub struct Ran {
    /// A nested command may report a negative signal. A timeout is 124 with a diagnostic note.
    pub code: i32,
    pub seconds: f64,
    pub log: File,
    pub note: String,
}

pub struct Prepare<'a> {
    pub cache: Option<&'a mut Cache>,
    /// With a cache, None asks prepare to list and hash only this check's inputs.
    /// A supplied key will be verified before trusting it.
    pub digest: Option<String>,
    pub quiet_pass: bool,
    /// Expand selectors over the whole project. Independent of reuse for --full without a plan.
    pub whole: bool,
    pub reuse: bool,
    pub stacks: Option<&'a mut Stacks>,
    /// The planner attaches startup and rollback warnings to this item before it hands it to a worker.
    pub report: &'a mut dyn FnMut(String),
    /// Worker limits are defaults only. Project environment overrides them.
    pub extra: Environment,
    pub decides: &'a dyn Decides,
}

/// Substitute part numbers (1/1 without a plan), leaving malformed declarations for validation.
pub fn one_part(check: &Check, part: usize, parts: usize) -> Found<Check> {
    let mut copy = check.clone();
    if check.get("parts").is_some()
        && check.get("command").and_then(Value::list).is_some()
        && let Value::Dict(fields) = &mut copy
    {
        fields.retain(|(key, _)| key != "parts");
        for (key, value) in fields {
            if key == "command"
                && let Value::List(pieces) = value
            {
                for piece in pieces {
                    if let Value::Text(s) = piece {
                        *s = s.replace("{parts}", &parts.to_string()).replace("{part}", &part.to_string());
                    }
                }
            }
        }
    }
    Ok(copy)
}

/// Invalidate the digest and its selector base together.
pub fn forget(cache: &mut Cache, id: &str) -> Found<()> {
    cache.remove(id);
    cache.remove(&format!("{id}#base"));
    Ok(())
}

pub fn environment(root: &Path) -> Found<Environment> {
    let mut env: Environment = env::vars_os().collect();
    let cargo = Path::new("Cargo.toml");
    if inputs::inspect(&root.join(cargo), cargo)?.is_some_and(|meta| meta.is_file()) {
        for key in ["CARGO_BUILD_JOBS", "RUST_TEST_THREADS"] {
            env.entry(key.into()).or_insert("2".into());
        }
    }
    let bin = root.join(".venv/bin");
    if inputs::inspect(&bin, Path::new(".venv/bin"))?.is_some_and(|meta| meta.is_dir()) {
        let path = env.entry("PATH".into()).or_default();
        let mut first = bin.into_os_string();
        first.push(":");
        first.push(&*path);
        *path = first;
        env.insert("VIRTUAL_ENV".into(), root.join(".venv").into_os_string());
    }
    Ok(env)
}

fn executable(root: &Path, program: &str, env: &Environment) -> Found<bool> {
    let found = |place: &Path| -> Found<bool> {
        if access(place, Access::EXEC_OK).is_err() {
            return Ok(false);
        }
        Ok(look::seen(place)?.is_some_and(|meta| meta.is_file()))
    };
    if program.contains('/') {
        return found(&root.join(path(program)));
    }
    if let Some(search) = env.get(OsStr::new("PATH")).filter(|s| !s.is_empty()) {
        for folder in env::split_paths(search) {
            if found(&root.join(folder).join(path(program)))? {
                return Ok(true);
            }
        }
    }
    Ok(false)
}

pub(crate) fn identifier(check: &Check) -> Found<&str> {
    check
        .get("id")
        .and_then(Value::text)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| Trouble::Other("a check needs a nonempty id".into()))
}

fn timeout(check: &Check) -> Found<Option<Duration>> {
    let number = match check.get("timeout_seconds") {
        None | Some(Value::Null) => return Ok(None),
        Some(Value::Int(n)) => *n as f64,
        Some(Value::Float(n)) => *n,
        _ => f64::NAN,
    };
    Duration::try_from_secs_f64(number)
        .map(Some)
        .map_err(|_| Trouble::Other(format!("{}: invalid timeout_seconds", identifier(check).unwrap_or("check"))))
}

pub(crate) fn validate(check: &Check) -> Found<Vec<String>> {
    let id = identifier(check)?;
    let command = check.get("command").and_then(Value::list).filter(|v| !v.is_empty());
    let Some(command) = command.and_then(|v| v.iter().map(|s| s.text().map(String::from)).collect::<Option<Vec<_>>>()) else {
        return wrong(format!("{id}: command must be a nonempty string array"));
    };
    if !matches!(check.get("required"), None | Some(Value::Bool(_))) {
        return wrong(format!("{id}: required must be boolean"));
    }
    inputs::paths_of(check)?;
    inputs::stages_of(check)?;
    timeout(check)?;
    Ok(command)
}

fn required(check: &Check) -> bool {
    check.get("required") != Some(&Value::Bool(false))
}

fn label(check: &Check) -> &'static str {
    if required(check) { "required" } else { "optional" }
}

fn remember(cache: Option<&mut Cache>, ready: &Ready) -> Found<()> {
    let Some(cache) = cache else { return Ok(()) };
    let id = identifier(&ready.check)?;
    if let Some(key) = &ready.digest {
        cache.insert(id.into(), Value::Text(key.clone()));
    }
    if ready.selector.is_some() {
        let name = format!("{id}#base");
        if let Some(base) = &ready.base {
            cache.insert(name, base.clone());
        } else {
            cache.remove(&name);
        }
    }
    Ok(())
}

/// A run can be interrupted between checks. Invalidate the previous on-disk pass before
/// handing work to the worker, even if --fresh supplied an empty in-memory cache.
pub fn prepare(judge: &Judge, check: &Check, mut options: Prepare<'_>) -> Found<Prepared> {
    let prepared = prepare_one(judge, check, &mut options);
    if !matches!(&prepared, Ok(Prepared::Done(result)) if result.succeeded) {
        crate::cache::evict(judge, identifier(check)?, options.report)?;
    }
    prepared
}

fn prepare_one(judge: &Judge, check: &Check, options: &mut Prepare<'_>) -> Found<Prepared> {
    let root = judge.root();
    let began = SystemTime::now();
    let inputs = inputs::Inputs::new(root);
    let id = identifier(check)?;
    let base_key = format!("{id}#base");
    let (old, base) = match options.cache.as_deref_mut() {
        Some(cache) => (cache.remove(id), cache.remove(&base_key)),
        None => (None, None),
    };
    let command = validate(check)?;
    let selector = command.iter().find(|s| optional::SELECTORS.contains(&s.as_str())).cloned();
    let quiet = options.quiet_pass;
    let done = |passed, succeeded, lines| Ok(Prepared::Done(Result { passed, succeeded, lines, seconds: 0.0 }));
    let label = label(check);
    let fail = |why: String, mut lines: Vec<String>| {
        let must = required(check);
        if must || !quiet {
            let status = if must { "FAIL" } else { "SKIP" };
            lines.extend(format!("[{status}] {id} ({label}): {why}").split('\n').map(String::from));
        }
        done(!must, false, lines)
    };
    let pass = |why: &str| {
        let lines = if quiet { vec![] } else { vec![format!("[PASS] {id} ({label}): {why}")] };
        done(true, true, lines)
    };
    if let Some(named) = &selector
        && let Err(error) = optional::gate(judge.home(), "pace", &format!("{id}: {named}"))
    {
        return done(false, false, vec![format!("[FAIL] {error}")]);
    }
    let mut env = match environment(root) {
        Ok(env) => env,
        Err(error) => return fail(error.why(), vec![]),
    };
    env.extend(std::mem::take(&mut options.extra).into_iter().filter(|(k, _)| env::var_os(k).is_none()));
    if !executable(root, &command[0], &env)? {
        return fail(format!("missing executable {}", command[0]), vec![]);
    }

    let supplied = options.digest.is_some();
    let digest = if options.cache.is_some() && !supplied {
        match inputs.digest(check, None) {
            Ok(value) => value,
            Err(error) => return fail(error.why(), vec![]),
        }
    } else {
        options.digest.take().filter(|_| check.get("cache") != Some(&Value::Bool(false)))
    };
    if options.reuse
        && let Some(key) = &digest
        && inputs::hash(key)
        && old.as_ref().and_then(Value::text) == Some(key)
    {
        // A caller may have computed its digest much earlier. The local one was just read here.
        if supplied && let Err(error) = inputs.verified(check, key) {
            return fail(error.why(), vec![]);
        }
        if let Some(cache) = options.cache.as_deref_mut() {
            cache.insert(id.into(), Value::Text(key.clone()));
            if let Some(base) = base {
                cache.insert(base_key, base);
            }
        }
        return pass("inputs unchanged since it last passed");
    }
    let mut ready =
        Ready { check: check.clone(), command, env, lines: vec![], digest, selector, base: None, seen: Mutex::default() };
    if ready.selector.is_some() {
        ready.base = match inputs.base_of(check) {
            Ok(value) => value,
            Err(error) => return fail(error.why(), vec![]),
        };
        let changed = if options.whole {
            None
        } else {
            match inputs.changed_since(check, base.as_ref()) {
                Ok(value) => value,
                Err(error) => return fail(error.why(), vec![]),
            }
        };
        let selection = options.decides.select(check, changed.as_deref())?;
        match selection {
            Selected::Skip => {
                let inputs = inputs::Inputs::new(root);
                match inputs.confirm_base(check, ready.base.as_ref()) {
                    Ok(None) => (),
                    Ok(Some(name)) => return fail(format!("{name} changed during selection"), vec![]),
                    Err(error) => return fail(error.why(), vec![]),
                }
                if let Some(key) = &ready.digest
                    && let Err(error) = inputs.verified(check, key)
                {
                    return fail(error.why(), vec![]);
                }
                remember(options.cache.as_deref_mut(), &ready)?;
                return pass("no package it covers changed since it last passed");
            }
            Selected::Whole { command } => ready.command = command,
            Selected::Packages { command, mut packages } => {
                ready.command = command;
                if !quiet {
                    packages.sort();
                    ready.lines.push(format!("[INFO] {id}: {} affected package(s): {}", packages.len(), packages.join(", ")));
                }
            }
        }
    }
    if let Some(stack) = check.get("stack").filter(|v| v.is_true()) {
        let Some(stacks) = options.stacks.as_deref_mut() else {
            return fail("no stacks were given to this run".into(), ready.lines);
        };
        match stacks.environment(&str_of(stack), options.report)? {
            Start::Started(extra) => ready.env.extend(extra),
            Start::Failed(why) => return fail(why, ready.lines),
        }
    } else {
        ready.seen = Mutex::new(Some(Box::new((Instant::now(), inputs.hashes(began)))));
    }
    Ok(Prepared::Ready(ready))
}

// Both streams share one open file description, unlinked before any child can inherit it.
fn temporary() -> Found<File> {
    let folders = ["TMPDIR", "TEMP", "TMP"].into_iter().filter_map(env::var_os).filter(|s| !s.is_empty());
    for dir in folders.chain(["/tmp", "/var/tmp", "/usr/tmp", "."].map(OsString::from)) {
        let name = Path::new(&dir).join(format!(".check-{:016x}", RandomState::new().hash_one(())));
        if let Ok(file) = OpenOptions::new().create_new(true).mode(0o600).read(true).write(true).open(&name) {
            fs::remove_file(&name).map_err(|e| os_error(&e, &name))?;
            return Ok(file);
        }
    }
    wrong("No usable temporary directory found for check output")
}

/// Only the worker runs the command. Turn a timeout into a diagnostic, propagate other errors.
pub fn execute(ready: &Ready, root: &Path, run: impl FnOnce(Launch, Option<Duration>) -> Found<i32>) -> Found<Ran> {
    let limit = timeout(&ready.check)?;
    let log = temporary()?;
    // Work can wait in a queue: then every byte is read again at dispatch. If not, the files are listed again, and read only
    // if their marks are others. What a mark does not show is seen after the command, which always reads all.
    let seen = ready.seen.lock().unwrap().take().filter(|seen| seen.0.elapsed() < Duration::from_secs(1));
    let inputs = inputs::Inputs::after(root, seen.map(|seen| seen.1).unwrap_or_default());
    let files = match &ready.digest {
        Some(key) => inputs.verified(&ready.check, key),
        None => inputs.snapshot(&ready.check),
    };
    let before = match files {
        Ok(files) => files,
        Err(error) => return Ok(Ran { code: 1, seconds: 0.0, log, note: format!("could not verify inputs: {}", error.why()) }),
    };
    drop(inputs);
    let launch = Launch {
        argv: ready.command.iter().map(|s| path(s).into_os_string()).collect(),
        env: ready.env.clone(),
        cwd: Some(root.into()),
        stdin: Stdio::inherit(),
        stdout: log.try_clone()?.into(),
        stderr: log.try_clone()?.into(),
    };
    let started = Instant::now();
    let (code, mut note) = match run(launch, limit) {
        Err(Trouble::Late(_)) if limit.is_some() => {
            let seconds = str_of(ready.check.get("timeout_seconds").unwrap());
            (124, format!("\ntimed out after {seconds} seconds\n"))
        }
        result => (result?, String::new()),
    };
    let seconds = started.elapsed().as_secs_f64();
    if code == 0 {
        let after = || -> Found<Option<String>> {
            let inputs = inputs::Inputs::new(root);
            let changed = inputs::changed(&before, &inputs.snapshot(&ready.check)?);
            if changed.is_none() && ready.selector.is_some() {
                return inputs.confirm_base(&ready.check, ready.base.as_ref());
            }
            Ok(changed)
        };
        match after() {
            Ok(None) => (),
            Ok(Some(name)) => note = format!("{name} changed during the check, pass not kept"),
            Err(error) => return Ok(Ran { code: 1, seconds, log, note: format!("\ncould not verify inputs: {}", error.why()) }),
        }
    }
    Ok(Ran { code, seconds, log, note })
}

fn keep(folder: &Path, id: &str, ran: &mut Ran) -> (bool, String) {
    let name: String = id.chars().map(|c| if c.is_ascii_alphanumeric() || "._-".contains(c) { c } else { '_' }).collect();
    let file = folder.join(format!("{name}.log"));
    let mut write = || -> Found<()> {
        fs::create_dir_all(folder).map_err(|e| os_error(&e, folder))?;
        ran.log.rewind()?;
        let flags = (OFlags::NOFOLLOW | OFlags::NONBLOCK).bits() as i32;
        let mut whole = OpenOptions::new()
            .write(true)
            .create(true)
            .truncate(true)
            .custom_flags(flags)
            .open(&file)
            .map_err(|e| os_error(&e, &file))?;
        io::copy(&mut ran.log, &mut whole)?;
        whole.write_all(ran.note.as_bytes())?;
        Ok(())
    };
    match write() {
        Ok(()) => (true, format!("[INFO] {id}: whole output in {}", from_os(file.as_os_str()))),
        Err(error) => (false, format!("[WARN] {id}: its output could not be kept: {error}")),
    }
}

/// Read at most four bytes per character and a partial leading character. Preserve the raw full log.
pub fn finish(
    ready: &Ready,
    mut ran: Ran,
    cache: Option<&mut Cache>,
    quiet_pass: bool,
    shown: usize,
    logs: Option<&Path>,
    timed: bool,
) -> Found<Result> {
    let id = identifier(&ready.check)?;
    let mut lines = ready.lines.clone();
    let mut tail = Vec::new();
    let succeeded = ran.code == 0;
    if succeeded && ran.note.is_empty() {
        remember(cache, ready)?;
    } else if succeeded {
        if let Some(cache) = cache {
            forget(cache, id)?;
        }
        tail.push(format!("[INFO] {id}: {}", ran.note));
    } else {
        if let Some(cache) = cache {
            forget(cache, id)?;
        }
        let size = ran.log.seek(SeekFrom::End(0))?;
        let limit = (shown as u64).saturating_mul(4).saturating_add(4).min(size);
        ran.log.seek(SeekFrom::Start(size - limit))?;
        let mut bytes = vec![0; limit as usize];
        ran.log.read_exact(&mut bytes)?;
        let mut output = String::from_utf8_lossy(&bytes).replace("\r\n", "\n").replace('\r', "\n");
        // Only child output and its timeout notice have a tail limit. A gate diagnostic
        // must always include the input name, even if the caller displays no output.
        if ran.code == 124 {
            output.push_str(&ran.note);
        }
        let start = output.char_indices().rev().nth(shown.wrapping_sub(1)).map_or(0, |(at, _)| at);
        let text = &output[start..];
        tail.extend(text.strip_suffix('\n').unwrap_or(text).split('\n').map(String::from));
        if ran.code != 124 && !ran.note.is_empty() {
            tail.push(ran.note.trim_start().to_owned());
        }
        if let Some(folder) = logs {
            let (kept, where_to) = keep(folder, id, &mut ran);
            if kept {
                tail.push(where_to);
            } else {
                lines.push(where_to);
            }
        }
    }
    if !succeeded || !quiet_pass {
        let status = if succeeded { "PASS" } else { "FAIL" };
        let elapsed = if timed { format!(" ({:.1} s)", ran.seconds) } else { String::new() };
        lines.push(format!("[{status}] {id} ({}): exit {}{elapsed}", label(&ready.check), ran.code));
    }
    lines.extend(tail);
    Ok(Result { passed: succeeded || !required(&ready.check), lines, seconds: ran.seconds, succeeded })
}

#[cfg(test)]
#[path = "../tests/unit/run.rs"]
mod tests;
