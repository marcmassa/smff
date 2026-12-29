//! A user's private registry lets the next project stop stacks left by any of their runs.
//! Someone who can write as that user can already run commands as that user and is outside this protection.
use std::collections::BTreeMap;
use std::env;
use std::fs::{File, Metadata, OpenOptions};
use std::io::{self, Read, Seek, Write};
use std::os::unix::fs::{MetadataExt, OpenOptionsExt};
use std::os::unix::process::ExitStatusExt;
use std::path::{Path, PathBuf};
use std::process::{Output, Stdio, id};
use std::time::Duration;

use base::error::{Found, Trouble, wrong};
use base::files::LIST;
use base::json::{self, Value};
use base::text::{decoded, from_os, lines, path, strip};
use kernel::{look, python};
use rustix::fs::OFlags;
use rustix::io::Errno;
use rustix::process::{Pid, getuid, test_kill_process};

use crate::{Launch, limits, run::Environment, turns};

#[path = "stack_process.rs"]
mod process;
use process::ordinary;
pub use process::run;

const NAME: &str = "HARNESS_STACK_NAME";
const DEFAULT: u64 = 180;

/// Up returns assignments on stdout and diagnostics on stderr. Down merges stderr into stdout.
/// A nonzero exit is still Output. A timeout is Trouble::Late after cleanup, a spawn failure is an error.
pub type Runner = dyn Fn(Launch, Duration, Action) -> Found<Output> + Send + Sync;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Action {
    Up,
    Down,
    Hook,
}

pub type Declarations = BTreeMap<String, Value>;

pub enum Start {
    Started(Environment),
    Failed(String),
}

fn parts<'a>(stack: &'a Value, key: &str) -> Option<&'a [Value]> {
    stack.get(key)?.list().filter(|v| !v.is_empty() && v.iter().all(|s| s.text().is_some()))
}

fn command<'a>(stack: &'a Value, key: &str) -> Option<&'a [Value]> {
    parts(stack, key).filter(|v| v.iter().all(|s| !s.text().unwrap().contains('\0')))
}

fn seconds(value: Option<&Value>) -> Option<u64> {
    match value {
        None => Some(DEFAULT),
        Some(Value::Int(n)) if *n > 0 => Some(*n as u64),
        Some(Value::Big(n)) => n.parse().ok(),
        _ => None,
    }
}

/// Validate test_stacks before any command runs, including unused declarations. Duplicate ids are errors.
pub fn declared(manifest: &Value) -> Found<Declarations> {
    let mut found = Declarations::new();
    if manifest.dict().is_none() {
        return wrong("expected a manifest object");
    }
    let Some(stacks) = manifest.get("test_stacks") else { return Ok(found) };
    let Some(stacks) = stacks.list() else { return wrong("test_stacks must be an array") };
    for stack in stacks {
        let identifier = stack.get("id").unwrap_or(&Value::Null);
        let valid = |s: &str| {
            let s = s.strip_suffix('\n').unwrap_or(s); // Python's $ also matches before the final LF.
            !s.is_empty() && !s.starts_with('-') && s.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
        };
        let Some(name) = identifier.text().filter(|s| valid(s) && !found.contains_key(*s)) else {
            return wrong(format!("test_stacks: each needs a unique lowercase id: {}", python::str_of(identifier)));
        };
        for key in ["up", "down"] {
            if parts(stack, key).is_none() {
                return wrong(format!("test_stacks {name}: {key} must be a nonempty string array"));
            }
        }
        // Python checks the shape here. Only a stack we use needs to fit argv and Duration.
        let timeout = stack.get("timeout_seconds");
        if seconds(timeout).is_none() && !matches!(timeout, Some(Value::Big(n)) if !n.starts_with('-')) {
            return wrong(format!("test_stacks {name}: timeout_seconds must be a positive integer"));
        }
        found.insert(name.to_owned(), stack.clone());
    }
    Ok(found)
}

fn slug(root: &Path) -> String {
    let name = from_os(root.file_name().unwrap_or_default()).to_lowercase();
    let parts = name.split(|c: char| !c.is_ascii_lowercase() && !c.is_ascii_digit()).filter(|p| !p.is_empty());
    let mut slug = parts.collect::<Vec<_>>().join("-");
    slug.truncate(24);
    if slug.is_empty() { "project".into() } else { slug }
}

fn assignments(values: &mut Environment, output: &[u8]) {
    for line in lines(&decoded(output)) {
        if let Some((key, value)) = strip(line).split_once('=')
            && !key.is_empty()
            && key.bytes().enumerate().all(|(i, b)| b == b'_' || b.is_ascii_uppercase() || i > 0 && b.is_ascii_digit())
        {
            values.insert(key.into(), value.into());
        }
    }
}

fn tail(bytes: &[u8]) -> String {
    let text = decoded(bytes);
    let at = text.char_indices().rev().nth(1499).map_or(0, |(at, _)| at);
    text[at..].to_owned()
}

fn code(out: &Output) -> i32 {
    out.status.code().unwrap_or_else(|| -out.status.signal().unwrap())
}

struct Entry<'a> {
    name: &'a str,
    root: PathBuf,
    down: &'a [Value],
    timeout: u64,
}

enum Stop {
    Done,
    Failed,
    Retry,
}

impl<'a> Entry<'a> {
    fn read(value: &'a Value) -> Option<Self> {
        let text = |key| value.get(key)?.text().filter(|s| !s.is_empty() && !s.contains('\0'));
        let root = path(text("root")?);
        if !root.is_absolute() {
            return None;
        }
        Some(Self { name: text("name")?, root, down: command(value, "down")?, timeout: seconds(value.get("timeout"))? })
    }

    fn launch(&self, args: &[Value]) -> Launch {
        let mut env: Environment = env::vars_os().collect();
        env.insert(NAME.into(), self.name.into());
        Launch {
            argv: args.iter().map(|s| path(s.text().unwrap()).into_os_string()).collect(),
            cwd: Some(self.root.clone()),
            env,
            stdin: Stdio::inherit(),
            stdout: Stdio::piped(),
            stderr: Stdio::piped(),
        }
    }

    fn stop(&self, runner: &Runner, report: &mut dyn FnMut(String)) -> Found<Stop> {
        let name = self.name;
        match look::seen(&self.root) {
            Ok(Some(m)) if m.is_dir() => (),
            Ok(_) => {
                report(format!("[WARN] stack {name} left running: its project {} is gone", self.root.display()));
                return Ok(Stop::Done);
            }
            Err(e) => {
                report(format!("[WARN] stack {name} could not be stopped: {e}"));
                return Ok(Stop::Retry);
            }
        }
        let failure = match runner(self.launch(self.down), Duration::from_secs(self.timeout), Action::Down) {
            Ok(out) if out.status.success() => return Ok(Stop::Done),
            Ok(out) => format!("stop exited {}:\n{}", code(&out), tail(&out.stdout)),
            Err(e @ Trouble::Stopped(_)) => return Err(e),
            Err(Trouble::Late(_)) => {
                let cmd = python::repr(&Value::List(self.down.to_vec()));
                format!("could not be stopped: Command '{cmd}' timed out after {} seconds", self.timeout)
            }
            Err(e) => format!("could not be stopped: {e}"),
        };
        report(format!("[WARN] stack {name} {failure}"));
        Ok(if turns::stopped().is_some() { Stop::Retry } else { Stop::Failed })
    }
}

#[non_exhaustive]
pub struct Stacks {
    pub declarations: Declarations,
    root: PathBuf,
    runner: Box<Runner>,
    started: Vec<(String, Value, Environment)>,
    failed: BTreeMap<String, String>,
}

impl Stacks {
    /// Register only on first use, so cache hits never start services.
    pub fn new(root: &Path, declarations: Declarations) -> Found<Self> {
        Ok(Self {
            declarations,
            root: std::path::absolute(root)?,
            runner: Box::new(ordinary),
            started: Vec::new(),
            failed: BTreeMap::new(),
        })
    }

    pub fn set_runner(&mut self, run: Box<Runner>) -> Found<()> {
        self.runner = run;
        Ok(())
    }

    /// Keep a cut start registered for the planner or next run to sweep.
    pub fn environment(&mut self, key: &str, report: &mut dyn FnMut(String)) -> Found<Start> {
        proceed()?;
        if let Some((_, _, values)) = self.started.iter().find(|(k, ..)| k == key) {
            return Ok(Start::Started(values.clone()));
        }
        if let Some(why) = self.failed.get(key) {
            return Ok(Start::Failed(why.clone()));
        }
        let Some(stack) = self.declarations.get(key) else {
            return wrong(format!("a check names an undeclared stack: {key}"));
        };
        let Some(up) = command(stack, "up") else { return wrong("invalid stack up") };
        let name = format!("{}-{key}-{}", slug(&self.root), id());
        let value = Value::Dict(vec![
            ("down".into(), stack.get("down").cloned().unwrap_or(Value::Null)),
            ("name".into(), Value::Text(name.clone())),
            ("pid".into(), Value::Int(id().into())),
            ("root".into(), Value::Text(from_os(self.root.as_os_str()))),
            ("timeout".into(), stack.get("timeout_seconds").cloned().unwrap_or(Value::Int(DEFAULT as i64))),
        ]);
        let entry = Entry::read(&value).ok_or_else(|| Trouble::Other("invalid stack entry".into()))?;
        registry(report, |entries, _| {
            entries.push(value.clone());
            Ok(())
        })?;
        proceed()?;
        let result = (self.runner)(entry.launch(up), Duration::from_secs(entry.timeout), Action::Up);
        proceed()?;
        let (exit, why) = match result {
            Ok(out) if out.status.success() => {
                let mut values = Environment::from([(NAME.into(), name.into())]);
                assignments(&mut values, &out.stdout);
                self.started.push((key.to_owned(), value, values.clone()));
                return Ok(Start::Started(values));
            }
            Ok(out) => (code(&out), tail(&out.stderr)),
            Err(e @ Trouble::Stopped(_)) => return Err(e),
            Err(Trouble::Late(_)) => (124, format!("timed out after {} seconds", entry.timeout)),
            Err(e) => (127, e.to_string()),
        };
        let message = format!("stack {key} did not start (exit {exit}):\n{why}");
        self.failed.insert(key.to_owned(), message.clone());
        self.release(&value, report)?;
        proceed()?;
        Ok(Start::Failed(message))
    }

    fn release(&self, value: &Value, report: &mut dyn FnMut(String)) -> Found<()> {
        if matches!(Entry::read(value).unwrap().stop(&*self.runner, report)?, Stop::Retry) {
            return Ok(());
        }
        registry(report, |entries, _| {
            entries.retain(|item| item != value);
            Ok(())
        })
    }

    /// Down failures warn. Registry errors and signals still fail the run after all cleanup.
    pub fn close(&mut self, report: &mut dyn FnMut(String)) -> Found<()> {
        let mut result = Ok(());
        for (_, value, _) in std::mem::take(&mut self.started) {
            if let Err(e) = self.release(&value, report) {
                report(format!("[WARN] stack cleanup: {e}"));
                result = Err(e);
            }
        }
        proceed()?;
        result
    }
}

fn proceed() -> Found<()> {
    turns::stopped().map_or(Ok(()), |sig| Err(Trouble::Stopped(sig)))
}

/// EPERM means alive. A reused PID defers cleanup to another run.
pub fn alive(pid: i32) -> Found<bool> {
    let Some(pid) = Pid::from_raw(pid.max(0)) else { return wrong("invalid stack owner") };
    match test_kill_process(pid) {
        Ok(()) | Err(Errno::PERM) => Ok(true),
        Err(Errno::SRCH) => Ok(false),
        Err(e) => Err(io::Error::from(e).into()),
    }
}

fn trusted(meta: &Metadata, uid: u32) -> Found<()> {
    if !meta.is_file() || meta.nlink() != 1 {
        return wrong("expected a regular file with one link");
    }
    if meta.uid() != uid || meta.mode() & 0o022 != 0 {
        return wrong("registry has another owner or is writable by others");
    }
    if meta.len() > LIST {
        return wrong(format!("registry is larger than {LIST} bytes"));
    }
    Ok(())
}

#[test]
fn r7_another_users_registry_is_refused_even_with_private_mode() {
    let place = env::temp_dir().join(format!("stacks-{}.json", id()));
    let file = OpenOptions::new().write(true).create_new(true).mode(0o600).open(&place).unwrap();
    let meta = file.metadata().unwrap();
    std::fs::remove_file(place).unwrap();
    trusted(&meta, getuid().as_raw()).unwrap();
    assert!(same_file(&meta, meta.dev(), meta.ino()));
    assert!(!same_file(&meta, meta.dev() ^ 1, meta.ino()));
    assert!(!same_file(&meta, meta.dev(), meta.ino() ^ 1));
    assert!(trusted(&meta, meta.uid() ^ 1).is_err());
}

#[test]
fn r2_slug_is_the_last_component_in_at_most_24_ascii_bytes() {
    assert_eq!(slug(Path::new("/_/  HTTP___db..42----")), "http-db-42");
    assert_eq!(slug(Path::new("/a/北")), "project");
    assert_eq!(slug(Path::new("/a/abcdefghijklmnopqrstuvw  xyz")), "abcdefghijklmnopqrstuvw-");
}

fn same_file(meta: &Metadata, device: u64, inode: u64) -> bool {
    meta.dev() == device && meta.ino() == inode
}

fn inspect(file: &File, place: &Path) -> Found<Metadata> {
    let meta = file.metadata()?;
    trusted(&meta, getuid().as_raw())?;
    if look::entry(place)?.is_some_and(|p| same_file(&meta, p.dev(), p.ino())) {
        return Ok(meta);
    }
    wrong("registry was replaced")
}

fn locked(place: &Path) -> Found<File> {
    let flags = OFlags::NOFOLLOW | OFlags::NONBLOCK | OFlags::NOCTTY;
    let file =
        OpenOptions::new().read(true).write(true).create(true).mode(0o600).custom_flags(flags.bits() as i32).open(place)?;
    inspect(&file, place)?;
    // A cleanup that begins after a signal waits, or its stack would stay up.
    let cleaning = turns::stopped().is_some();
    loop {
        match file.try_lock() {
            Ok(()) => return Ok(file),
            Err(std::fs::TryLockError::WouldBlock) => {
                if !cleaning {
                    proceed()?;
                }
                std::thread::sleep(Duration::from_millis(10));
            }
            Err(std::fs::TryLockError::Error(e)) => return Err(e.into()),
        }
    }
}

// Keep the lock on Python's inode from read through rewrite, including down during sweep.
fn update(
    place: &Path,
    report: &mut dyn FnMut(String),
    change: impl FnOnce(&mut Vec<Value>, &mut dyn FnMut(String)) -> Found<()>,
) -> Found<()> {
    let mut file = locked(place)?;
    let before = inspect(&file, place)?;
    let mut bytes = vec![];
    (&file).take(LIST + 1).read_to_end(&mut bytes)?;
    let verify = || -> Found<()> {
        let after = inspect(&file, place)?;
        if bytes.len() as u64 != before.len()
            || before.len() != after.len()
            || before.mtime() != after.mtime()
            || before.mtime_nsec() != after.mtime_nsec()
            || before.ctime() != after.ctime()
            || before.ctime_nsec() != after.ctime_nsec()
        {
            return wrong("registry changed during use");
        }
        Ok(())
    };
    verify()?;
    let mut entries = match bytes.as_slice() {
        [] => Vec::new(),
        _ => match std::str::from_utf8(&bytes).ok().and_then(json::parse) {
            Some(Value::List(items)) => items,
            _ => {
                report(format!("[WARN] {}: expected a JSON array, starting with an empty registry", place.display()));
                Vec::new()
            }
        },
    };
    change(&mut entries, report)?;
    let mut output = crate::records::encode(&Value::List(entries), "registry", false)?;
    let size = output.len();
    // If killed between write and truncate, no old suffix can corrupt the JSON.
    output.resize(size.max(bytes.len()), b' ');
    verify()?;
    file.rewind()?;
    file.write_all(&output)?;
    file.set_len(size as u64)?;
    Ok(())
}

fn registry(
    report: &mut dyn FnMut(String),
    change: impl FnOnce(&mut Vec<Value>, &mut dyn FnMut(String)) -> Found<()>,
) -> Found<()> {
    let place = limits::lock_folder()?.join("stacks.json");
    update(&place, report, change).map_err(|e| match e {
        Trouble::Stopped(_) => e,
        _ => Trouble::Other(format!("{}: {e}", place.display())),
    })
}

/// Only dead owners, or just this planner (even while it is shutting down).
/// An unavailable registry warns here. Registration itself has to succeed before any up.
pub fn sweep(report: &mut dyn FnMut(String), owner: Option<u32>, run: Option<&Runner>) -> Found<()> {
    let result = registry(report, |entries, report| {
        let mut left = vec![];
        for item in std::mem::take(entries) {
            if item.get("failed") == Some(&Value::Bool(true)) {
                // Python discards these after one unsuccessful sweep.
                report("[WARN] stacks.json: discarding a failed stop".into());
                continue;
            }
            let pid = match item.get("pid") {
                Some(Value::Int(n)) if (1..=i32::MAX as i64).contains(n) => *n as i32,
                _ => {
                    report("[WARN] stacks.json: invalid stack owner".into());
                    if item.dict().is_some() {
                        left.push(item);
                    }
                    continue;
                }
            };
            let skip = match owner {
                Some(one) => pid as u32 != one,
                None => alive(pid)?,
            };
            let Some(entry) = Entry::read(&item) else {
                report(format!("[WARN] stacks.json: invalid stack entry for pid {pid}"));
                left.push(item);
                continue;
            };
            if skip {
                left.push(item);
            } else {
                if owner.is_none() {
                    proceed()?;
                }
                match entry.stop(run.unwrap_or(&ordinary), report)? {
                    Stop::Retry => left.push(item),
                    Stop::Failed => (),
                    Stop::Done => {
                        report(format!("[NOTE] stopped stack {}, left by a run that ended without stopping it", entry.name))
                    }
                }
            }
        }
        *entries = left;
        Ok(())
    });
    match result {
        Err(e @ Trouble::Stopped(_)) => return Err(e),
        Err(e) => report(format!("[WARN] stack registry unavailable: {e}")),
        Ok(()) => (),
    }
    proceed()
}
