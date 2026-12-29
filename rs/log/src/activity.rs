//! `activity.py`: what happens in the flow, one JSON object in each line of a file that the worktrees of a repository share. A
//! line that cannot be written is lost.
use std::env;
use std::fs::{self, DirBuilder, File, OpenOptions};
use std::io::{self, Read, Seek, SeekFrom, Write};
use std::os::unix::ffi::OsStrExt;
use std::os::unix::fs::{DirBuilderExt, FileExt, OpenOptionsExt};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use base::error::{Found, Trouble, wrong};
use base::files::real;
use base::json::{Json, Value};
use base::text::{from_os, from_system, path};
use kernel::events::{Fields, Kind, Listener};
use kernel::{git_state, optional};
use rustix::fs::{FlockOperation, OFlags, flock};
use rustix::io::Errno;

use crate::turn::Turn;

const FORMAT: i64 = 1;
/// Bytes of each file.
const LIMIT: u64 = 2_000_000;
/// The time that the cutting of a file can take on a slow disk. With less left it does not begin, for it is never left half done.
const CUT: Duration = Duration::from_millis(250);

/// The listener of the module `insight` that writes the log.
pub struct Activity<'a> {
    /// The CLI that a hook names. A program that the environment names goes before it.
    pub agent: Option<&'a str>,
    pub turn: &'a Turn,
}

impl Listener for Activity<'_> {
    fn place(&self) -> (&'static str, &'static str) {
        ("insight", ".agents/lib/activity.py")
    }

    /// In a verification tree, only the results of the tests: the run that owns the tree tells the rest.
    fn receive(&self, root: &Path, event: &str, _properties: Option<&Fields>, log: Option<&Fields>) -> Found<()> {
        let tests = event == "tests finished";
        let Some(log) = log else { return Ok(()) };
        // A mark that cannot be looked at is none: a line too many harms nobody.
        if !enabled(root)? || !tests && git_state::in_verification_tree(root).unwrap_or(false) {
            return Ok(());
        }
        let said = |text: &str| Value::Text(text.into());
        let agent = Value::Text(agent(self.agent));
        let mut line = vec![
            ("v".into(), Value::Int(FORMAT)),
            ("at".into(), Value::Text(now())),
            ("event".into(), said(event)),
            ("feature".into(), Value::Null),
            ("agent".into(), if Kind::Word.holds(&agent) { agent } else { said("unknown") }),
        ];
        let worktree = path(&real(&from_os(root.as_os_str())));
        let worktree = Value::Text(worktree.file_name().map(from_os).unwrap_or_default());
        if Kind::Name.holds(&worktree) {
            line.push(("worktree".into(), worktree));
        }
        for (name, value) in log {
            match line.iter_mut().find(|(field, _)| field == name) {
                Some((_, old)) => *old = value.clone(),
                None => line.push((name.clone(), value.clone())),
            }
        }
        let file = folder(root, self.turn)?.join(if tests { "tests.jsonl" } else { "activity.jsonl" });
        append(&file, Value::Dict(line).to_json() + "\n", self.turn)
    }
}

/// Whether a project keeps a log. A manifest that cannot be read is an error, never a yes.
fn enabled(root: &Path) -> Found<bool> {
    // A link to itself is no manifest for `Path.exists`.
    let looked = fs::metadata(root.join(optional::MANIFEST));
    if looked.is_err_and(|error| error.raw_os_error() == Some(Errno::LOOP.raw_os_error())) {
        return Ok(true);
    }
    Ok(match optional::manifest(root)?.get("activity") {
        None => true,
        Some(setting @ Value::Dict(_)) => setting.get("enabled").is_none_or(Value::is_true),
        Some(setting) => setting.is_true(),
    })
}

/// `telemetry.agent`, after what `on-agent` puts in `HARNESS_AGENT` when it is not there, not even empty.
fn agent(given: Option<&str>) -> String {
    let set = |name: &str| env::var_os(name).filter(|value| !value.is_empty());
    let named = match env::var_os("HARNESS_AGENT") {
        Some(value) => from_os(&value),
        None => given.unwrap_or_default().into(),
    };
    if !named.is_empty() {
        named
    } else if set("CLAUDECODE").is_some() {
        "claude-code".into()
    } else if env::vars_os().any(|(name, _)| name.as_bytes().starts_with(b"CODEX_")) {
        "codex".into()
    } else if set("GEMINI_CLI").is_some() {
        "gemini".into()
    } else {
        "unknown".into()
    }
}

fn now() -> String {
    git_state::moment(SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |since| since.as_secs() as i64))
}

/// Where the log of the repository of `root` is. `git_state::common_folder` asks the same, but its Git has no limit and would stay
/// behind when the time is over.
fn folder(root: &Path, turn: &Turn) -> Found<PathBuf> {
    let mut git = Command::new("git");
    git.args(["--literal-pathspecs", "-C"]).arg(root).args(["rev-parse", "--git-common-dir"]);
    for (name, _) in env::vars_os().filter(|(name, _)| name.as_bytes().starts_with(b"GIT_")) {
        git.env_remove(name);
    }
    let said = from_system(&turn.ask(&mut git)?);
    let shared = said.strip_suffix('\n').unwrap_or(&said);
    if shared.is_empty() {
        return Ok(root.join(".harness"));
    }
    Ok(path(&real(&from_os(root.join(path(shared)).as_os_str()))).join("smff"))
}

fn lock(log: &File, turn: &Turn) -> Found<()> {
    loop {
        match flock(log, FlockOperation::NonBlockingLockExclusive) {
            Ok(()) => return Ok(()),
            Err(Errno::INTR) => {}
            Err(Errno::WOULDBLOCK) if Instant::now() < turn.until => thread::sleep(Duration::from_millis(10)),
            Err(error) => return Err(io::Error::from(error).into()),
        }
    }
}

fn options() -> OpenOptions {
    let mut options = OpenOptions::new();
    options.read(true).mode(0o600).custom_flags((OFlags::NOFOLLOW | OFlags::NONBLOCK).bits() as i32);
    options
}

/// Leaves the newest lines, up to half of the limit. In the same file, because another program can have it open.
fn halve(place: &Path) -> Found<u64> {
    let mut log = options().write(true).open(place)?;
    let size = log.seek(SeekFrom::End(0))?;
    log.seek(SeekFrom::Start(size.saturating_sub(LIMIT / 2)))?;
    let mut last = Vec::new();
    log.read_to_end(&mut last)?;
    let kept = last.iter().position(|byte| *byte == b'\n').map_or(&[][..], |end| &last[end + 1..]);
    log.seek(SeekFrom::Start(0))?;
    log.write_all(kept)?;
    log.set_len(kept.len() as u64)?;
    Ok(kept.len() as u64)
}

/// The part of a line that a full disk took, unless one that does not look at the lock wrote after it.
fn take_back(log: &File, size: u64, written: u64) -> Found<()> {
    if log.metadata()?.len() == size + written {
        log.set_len(size)?;
    }
    Ok(())
}

/// Adds a line with one write, under the lock of the file. A folder that is a link would take it to another place.
fn append(place: &Path, mut line: String, turn: &Turn) -> Found<()> {
    let folder = place.parent().unwrap_or(place);
    if folder.is_symlink() {
        return wrong("the folder of the log is a link");
    }
    match DirBuilder::new().mode(0o700).create(folder) {
        Err(error) if error.kind() != io::ErrorKind::AlreadyExists => return Err(error.into()),
        _ => {}
    }
    let mut log = options().append(true).create(true).open(place)?;
    if !log.metadata()?.is_file() {
        return wrong("the log is not a file");
    }
    lock(&log, turn)?;
    let full = |size: u64| size + line.len() as u64 >= LIMIT;
    if full(log.metadata()?.len()) && Instant::now() + CUT > turn.until {
        return wrong("there is no time to cut the log");
    }
    let Some(_writing) = turn.may_write() else {
        return Err(Trouble::Late("the time is over".into()));
    };
    let mut size = log.metadata()?.len();
    if full(size) {
        size = halve(place)?;
    }
    if size > 0 {
        let mut last = [0];
        log.read_at(&mut last, size - 1)?;
        if last[0] != b'\n' {
            line.insert(0, '\n'); // after a line that its writer did not finish
        }
    }
    let written = log.write(line.as_bytes())? as u64;
    if written < line.len() as u64 {
        take_back(&log, size, written)?;
        return wrong("the line does not fit");
    }
    Ok(())
}

#[cfg(test)]
#[path = "../tests/unit/activity.rs"]
mod tests;
