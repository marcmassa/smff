//! `verify.py`, one commit: its full check in the verification tree, and what is kept of it.
use std::collections::hash_map::RandomState;
use std::fs::{File, OpenOptions, TryLockError, create_dir_all, remove_dir_all};
use std::hash::BuildHasher;
use std::io::{Read, Seek, SeekFrom, Write};
use std::os::unix::fs::{MetadataExt, OpenOptionsExt};
use std::os::unix::process::ExitStatusExt;
use std::path::{Path, PathBuf};
use std::process::{Child, Command};
use std::thread::sleep;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use base::error::{Found, Trouble, wrong};
use base::files::LIST;
use base::json::{Json, Value, parse_bytes};
use base::text::{decoded, from_os, lines, path};
use checks::limits::{Pool, SESSION};
use checks::turns::stopped;
use kernel::events::{self, Fields, Listener};
use kernel::git_state::{moment, process_start};
use kernel::judge::{self, Judge, Kind};
use kernel::look;
use kernel::python::os_error;
use kernel::safe_fs::{self, Name};
use rustix::fs::OFlags;
use rustix::process::{Pid, Signal, kill_process};

use crate::candidate::{self, Candidate, Failure, Part, environment};
use crate::tree::{self, commit_of, home, put, spelled, tree_of};

pub(crate) const RESULTS: &str = "verified.json";
const TAIL: usize = 40;
/// Of the end of a log.
const LAST: u64 = 1 << 20;
const STEP: Duration = Duration::from_millis(50);
/// How long a check has to stop what it started. A terminal gives its signal to both: first it is only waited for.
const GRACE: [Duration; 2] = [Duration::from_secs(3), Duration::from_secs(15)];

pub(crate) fn replacements(root: &Path) -> Found<String> {
    Ok(tree::git(root, &["for-each-ref", "--format=%(refname:strip=2)", "refs/replace/"])?.text())
}

// An old checkout may contain replacement bytes with a clean index.
// Invalidate old notes once, and always rewrite with replacement refs.
pub(crate) fn rules(tree: &Path, id: &str) -> Found<Option<String>> {
    if !replacements(tree)?.is_empty() {
        return Ok(None);
    }
    Ok(crate::written::rules(tree, id)?.map(|hash| format!("original {hash}")))
}

/// Who asks: a program that is that of the project `asked`, for the commits of the worktree `root`. It is asked again before a
/// result is written, for an update can have begun meanwhile.
pub struct Caller {
    asked: PathBuf,
    judge: Judge,
}

impl Caller {
    /// An error if the program that runs is not the one that `asked` needs, or `root` is no worktree of its repository.
    pub fn new(asked: &Path, running: &str, root: &Path) -> Found<Self> {
        Ok(Self { asked: asked.into(), judge: judge::of(asked, running)?.for_worktree(root)? })
    }

    pub(crate) fn again(&self) -> Found<()> {
        judge::of(&self.asked, self.judge.program())?.for_worktree(self.judge.root()).map(|_| ())
    }

    pub(crate) fn root(&self) -> &Path {
        self.judge.root()
    }

    pub(crate) fn worktree(&self, top: &Path) -> Found<()> {
        self.judge.for_worktree(top).map(drop)
    }
}

/// The verification tree, for one at a time: a run, or an integration around it. Python takes the same lock.
pub(crate) struct Held {
    pub(crate) place: PathBuf,
    pub(crate) integrating: bool,
    /// Only the suites of what changed since this commit: that is never a pass.
    pub(crate) zones: Option<String>,
    _lock: File,
}

pub(crate) fn proceed() -> Found<()> {
    stopped().map_or(Ok(()), |signal| Err(Trouble::Stopped(signal)))
}

/// The advisory lock `name` of a verification place; None if another still has it after `wait`. Without `wait` there is no end.
pub(crate) fn lock(place: &Path, name: &str, wait: Option<Duration>) -> Found<Option<File>> {
    create_dir_all(place).map_err(|error| os_error(&error, place))?;
    let file = place.join(name);
    let flags = OFlags::NOFOLLOW | OFlags::NONBLOCK | OFlags::NOCTTY;
    let mut how = OpenOptions::new();
    let taken =
        how.append(true).create(true).custom_flags(flags.bits() as i32).open(&file).map_err(|error| os_error(&error, &file))?;
    let began = Instant::now();
    loop {
        proceed()?;
        match taken.try_lock() {
            Ok(()) => break,
            Err(TryLockError::WouldBlock) if wait.is_some_and(|wait| began.elapsed() >= wait) => return Ok(None),
            Err(TryLockError::WouldBlock) => sleep(STEP),
            Err(TryLockError::Error(error)) => return Err(os_error(&error, &file)),
        }
    }
    let mine = taken.metadata().map_err(|error| os_error(&error, &file))?;
    if !mine.is_file() || !look::entry(&file)?.is_some_and(|there| (there.dev(), there.ino()) == (mine.dev(), mine.ino())) {
        return wrong(format!("{} is no lock, or was changed for another", from_os(file.as_os_str())));
    }
    Ok(Some(taken))
}

/// As Python does: `7_200` is a number.
fn number(said: &str) -> Option<i64> {
    let split = said.split('_').all(|part| part.ends_with(|one: char| one.is_ascii_digit()));
    split.then(|| said.replace('_', "").parse().ok())?
}

/// `holding`: waits for the tree as long as `HARNESS_VERIFY_WAIT_SECONDS` says, two hours without it.
pub(crate) fn holding(root: &Path) -> Found<Held> {
    let wait = match std::env::var_os("HARNESS_VERIFY_WAIT_SECONDS") {
        None => 7200,
        Some(said) => match number(from_os(&said).trim()) {
            Some(seconds) => seconds.max(0) as u64,
            None => return wrong(format!("HARNESS_VERIFY_WAIT_SECONDS must be a whole number: {}", from_os(&said))),
        },
    };
    let place = home(root)?;
    tree::outside(root, &place)?;
    match lock(&place, "tree.lock", Some(Duration::from_secs(wait)))? {
        Some(lock) => Ok(Held { place, _lock: lock, integrating: false, zones: None }),
        None => wrong(format!("the verification tree is busy: {}", from_os(place.as_os_str()))),
    }
}

/// A record of a verification place. None without it, or if it is not JSON: then nothing that it had counts. One that cannot be
/// looked at is an error.
pub(crate) fn kept(place: &Path, name: &str) -> Found<Option<Value>> {
    Ok(safe_fs::read(place, &Name::new(name)?, Some(LIST))?.and_then(|said| parse_bytes(&said)))
}

/// Changes a record whole, in the turn that Python takes too, by what it has then. None leaves it as it is.
pub(crate) fn update(place: &Path, name: &str, change: impl FnOnce(Option<Value>) -> Found<Option<Value>>) -> Found<()> {
    let _turn = lock(place, "state.lock", None)?;
    let Some(value) = change(kept(place, name)?)? else { return Ok(()) };
    let mut text = String::new();
    render(&value, 1, &mut text);
    text.push('\n');
    safe_fs::replace(place, &Name::new(name)?, text.as_bytes())
}

/// `json.dumps(value, indent=1, sort_keys=True)`.
pub(crate) fn render(value: &Value, deep: usize, out: &mut String) {
    let line = |out: &mut String, first: bool, deep: usize| {
        out.push_str(if first { "\n" } else { ",\n" });
        out.extend(std::iter::repeat_n(' ', deep));
    };
    let end = match value {
        Value::Dict(items) if !items.is_empty() => {
            let mut items: Vec<_> = items.iter().collect();
            items.sort_by(|a, b| a.0.cmp(&b.0));
            out.push('{');
            for (place, (name, value)) in items.into_iter().enumerate() {
                line(out, place == 0, deep);
                name.write(out);
                out.push_str(": ");
                render(value, deep + 1, out);
            }
            '}'
        }
        Value::List(items) if !items.is_empty() => {
            out.push('[');
            for (place, value) in items.iter().enumerate() {
                line(out, place == 0, deep);
                render(value, deep + 1, out);
            }
            ']'
        }
        _ => return value.write(out),
    };
    line(out, true, deep - 1);
    out.push(end);
}

pub(crate) fn kind_name(kind: Kind) -> &'static str {
    match kind {
        Kind::Commit => "commit",
        Kind::Installation => "installation",
    }
}

/// The full check of a revision, when the tree is free. Its exit code, or an error if nobody knows how it is.
pub fn run(caller: &Caller, rev: &str, fresh: bool, listeners: &[&dyn Listener], out: &mut dyn Write) -> Found<i32> {
    let held = holding(caller.root())?;
    run_held(caller, &held, rev, fresh, listeners, out).map_err(Trouble::from)
}

/// For who already has the tree.
pub(crate) fn run_held(
    caller: &Caller,
    held: &Held,
    rev: &str,
    fresh: bool,
    listeners: &[&dyn Listener],
    out: &mut dyn Write,
) -> Result<i32, Failure> {
    let root = caller.root();
    let Some(commit) = commit_of(root, rev)? else {
        return Err(Failure::Invalid(Trouble::Other(format!("not a commit: {rev}"))));
    };
    let text = |said: &str| Value::Text(said.into());
    let run = &format!("{:016x}", RandomState::new().hash_one(()))[..12];
    let told = |more: Vec<(&str, Value)>| -> Vec<(String, Value)> {
        let both = [("run", text(run)), ("commit", text(&commit))];
        both.into_iter().chain(more).map(|(name, value)| (name.to_owned(), value)).collect()
    };
    let emit = |event: &str, fields: &Fields| events::emit(root, event, None, Some(fields), listeners);
    let pid = i64::from(std::process::id());
    let since = process_start(pid).ok().flatten().map_or(Value::Null, Value::Text);
    let began = Instant::now();
    emit("verification started", &told(vec![("pid", Value::Int(pid)), ("since", since)]));
    let result = candidate::of(root, &commit)
        .and_then(|candidate| run_commit(caller, held, &commit, &candidate, fresh, out).map_err(Failure::Shared));
    let said = match result {
        Ok(0) if held.zones.is_none() => "pass",
        Ok(0) | Err(_) => "unknown",
        Ok(_) => "fail",
    };
    let seconds = (began.elapsed().as_secs_f64() * 10.0).round() / 10.0;
    emit("verification finished", &told(vec![("result", text(said)), ("seconds", Value::Float(seconds))]));
    result
}

/// `_run_commit`: the program of the candidate first, then its tree, its check, and the result once it is known.
fn run_commit(caller: &Caller, held: &Held, commit: &str, candidate: &Candidate, fresh: bool, out: &mut dyn Write) -> Found<i32> {
    let place = &held.place;
    caller.again()?;
    let root = caller.root();
    let whole = tree_of(root, commit)?;
    let tree = place.join("tree");
    tree::checkout(root, commit, place)?;
    let copied = tree::furnish(root, &tree, candidate)?;
    let (outputs, log, mut said) = logs(place, commit)?;
    let fresh = fresh || !replacements(root)?.is_empty();
    let mut command = Command::new("./check.sh");
    command.args(["--full", "--quiet"]).args(fresh.then_some("--fresh")).current_dir(spelled(&tree));
    environment(&mut command);
    tree::originals(&mut command)?;
    command.env("HARNESS_CHECK_POOL", "verify").env("HARNESS_CHECK_BACKGROUND", "1").env_remove(SESSION);
    if let Some(tip) = &held.zones {
        command.env("SMFF_ZONES", tip).env("SMFF_ZONES_FROM", root);
    }
    command.env("HARNESS_CHECK_LOG_DIR", &outputs).env("CARGO_TARGET_DIR", tree.join("target"));
    if std::env::var_os("HARNESS_CHECK_WAIT_SECONDS").is_none() {
        command.env("HARNESS_CHECK_WAIT_SECONDS", Pool::Verify.wait_limit().to_string());
    }
    command.stdout(said.try_clone()?).stderr(said.try_clone()?);
    let (short, log_name) = (&commit[..12], from_os(log.as_os_str()));
    writeln!(out, "[INFO] full verification of {short} in {} ({copied} harness files copied)", tree.display())?;
    writeln!(out, "[INFO] {}", judged(candidate))?;
    out.flush()?;
    // What is judged again has not passed until it ends: one that is killed does not leave the pass of before. A failure stays.
    let revoked = update(place, RESULTS, |data| {
        caller.again()?;
        let Some(Value::Dict(mut items)) = data else { return Ok(None) };
        let all = items.len();
        items.retain(|(name, record)| name != commit || record.get("result").and_then(Value::text) == Some("fail"));
        Ok((items.len() < all).then_some(Value::Dict(items)))
    });
    if let Err(why) = &revoked {
        if !held.integrating {
            return Err(why.clone());
        }
        caller.again()?;
    }
    proceed()?;
    let (started, began) = (now()?, Instant::now());
    let code = if held.integrating {
        crate::integrate::check(command)?
    } else {
        ended(command.spawn().map_err(|error| os_error(&error, Path::new("./check.sh")))?)?
    };
    let seconds = began.elapsed().as_secs();
    // An unreadable cache cannot excuse the run or authorize publication.
    revoked.map_err(|why| Trouble::Other(format!("{RESULTS}: {why}")))?;
    let good = if held.zones.is_some() { "zones" } else { "pass" };
    let result = if code == 0 { good } else { "fail" };
    let text = |said: &str| Value::Text(said.into());
    let record = [
        ("result", text(result)),
        ("exit", Value::Int(code.into())),
        ("log", text(&log_name)),
        ("tree", Value::Text(whole)),
        ("started", Value::Text(started)),
        ("finished", Value::Text(now()?)),
        ("judge", text(kind_name(candidate.judge.kind()))),
        ("program", text(candidate.judge.program())),
    ];
    let record = Value::Dict(record.into_iter().map(|(name, value)| (name.into(), value)).collect());
    // Its lock is refused if this program was told to stop: the check was not whole, whatever it says.
    update(place, RESULTS, |data| {
        caller.again()?;
        let mut items = if let Some(Value::Dict(items)) = data { items } else { Vec::new() };
        items.retain(|(name, _)| name != commit);
        items.push((commit.into(), record));
        Ok(Some(Value::Dict(items)))
    })?;
    let (mark, all) = (if code == 0 { "PASS" } else { "FAIL" }, good.replace("pass", "full"));
    writeln!(out, "[{mark}] {all} verification of {short}: exit {code} in {seconds} s, log {}", log.display())?;
    if code != 0 {
        out.write_all(tail(&mut said)?.as_bytes())?;
        for (name, _) in safe_fs::list(place, &Name::new(&format!("logs/{commit}"))?)? {
            if name.ends_with(".log") {
                writeln!(out, "[INFO] whole output of a failed check: {}", outputs.join(path(&name)).display())?;
            }
        }
    }
    out.flush()?;
    Ok(code)
}

pub(crate) const INSTALLATION: &str = "judged by the installation of this computer, not by the commit, with";

pub(crate) fn judged(candidate: &Candidate) -> String {
    let program = candidate.judge.program();
    match candidate.judge.kind() {
        Kind::Commit => format!("judged by the commit, with its own program {program}"),
        Kind::Installation => format!("{INSTALLATION} the program {program}"),
    }
}

fn now() -> Found<String> {
    let Ok(since) = SystemTime::now().duration_since(UNIX_EPOCH) else { return wrong("the clock is before 1970") };
    Ok(moment(since.as_secs() as i64).replace('Z', "+00:00"))
}

/// The folder for the outputs of a commit, empty, and its log, new and open. A link in their place is taken away; `logs` may not be one.
fn logs(place: &Path, commit: &str) -> Found<(PathBuf, PathBuf, File)> {
    let folder = place.join("logs");
    create_dir_all(&folder).map_err(|error| os_error(&error, &folder))?;
    let name = Name::new(&format!("logs/{commit}"))?;
    let outputs = folder.join(commit);
    if safe_fs::exists(place, &name)? {
        if look::entry(&outputs)?.is_some_and(|found| found.is_dir()) {
            remove_dir_all(&outputs).map_err(|error| os_error(&error, &outputs))?;
        } else {
            safe_fs::remove(place, &name)?;
        }
    }
    let file = format!("logs/{commit}.log");
    put(place, &Part { name: file.clone(), bytes: Vec::new(), mode: 0o666, modified: None })?;
    let log = place.join(file);
    let flags = (OFlags::NOFOLLOW | OFlags::NONBLOCK).bits() as i32;
    let said =
        OpenOptions::new().read(true).append(true).custom_flags(flags).open(&log).map_err(|error| os_error(&error, &log))?;
    Ok((outputs, log, said))
}

fn tail(log: &mut File) -> Found<String> {
    let size = log.metadata()?.len();
    log.seek(SeekFrom::Start(size.saturating_sub(LAST)))?;
    let mut said = Vec::new();
    log.take(LAST).read_to_end(&mut said)?;
    let text = decoded(&said);
    let all: Vec<_> = lines(&text).collect();
    Ok(all[all.len().saturating_sub(TAIL)..].join("\n") + "\n")
}

/// How a check ended, as Python counts it: below zero if a signal killed it. If this program is told to stop, the check is too, and
/// has time to stop what it started.
fn ended(mut child: Child) -> Found<i32> {
    let mut told: Option<(Instant, usize)> = None;
    loop {
        if let Some(status) = child.try_wait()? {
            return Ok(status.code().or_else(|| status.signal().map(|signal| -signal)).unwrap_or(-1));
        }
        if stopped().is_some() {
            let (since, step) = *told.get_or_insert((Instant::now(), 0));
            if since.elapsed() >= GRACE[step.min(1)] {
                if step == 0 {
                    let _ = kill_process(Pid::from_child(&child), Signal::TERM); // it can have ended
                } else {
                    child.kill()?;
                }
                told = Some((Instant::now(), step + 1));
            }
        }
        sleep(STEP);
    }
}

/// Whether a revision, or a commit with the same files, passed its full check, and why. The program of the candidate is asked for before
/// any result is read, and one that the other kind of judge gave does not count. A result of Python, without a kind, is of the kind of
/// its commit, which one with the same files shares. The result of the commit decides; that of another counts only without one.
pub fn passed(judge: &Judge, revision: &str) -> Found<(bool, String)> {
    let root = judge.root();
    let Some(commit) = commit_of(root, revision)? else { return Ok((false, format!("not a commit: {revision}"))) };
    let candidate = candidate::of(root, &commit)?;
    passed_by(&candidate.judge, &commit, &home(root)?, false)
}

pub(crate) fn passed_by(judge: &Judge, commit: &str, place: &Path, merging: bool) -> Found<(bool, String)> {
    let kind = kind_name(judge.kind());
    let whole = tree_of(judge.root(), commit)?;
    let data = kept(place, RESULTS)?;
    let records = data.as_ref().and_then(Value::dict).unwrap_or_default();
    let known = records.iter().any(|(verified, _)| *verified == commit);
    let mut other = String::new();
    for (verified, record) in records {
        let has = |name: &str, said: &str| record.get(name).and_then(Value::text) == Some(said);
        if !has("result", "pass") || if known { *verified != commit } else { !has("tree", &whole) } {
            continue;
        }
        let name = base::text::cut(verified, 12);
        if merging && !has("tree", &whole) || !crate::integrate::program(record, judge, merging) {
            continue;
        }
        match record.get("judge") {
            None => {}
            Some(Value::Text(judge)) if judge == kind => {}
            Some(judge) => {
                other = format!("; {name} passed, judged by {}, and this one is judged by the {kind}", judge.to_json());
                continue;
            }
        }
        return Ok((true, format!("full verification passed for {name}")));
    }
    let short = &commit[..12];
    Ok((
        false,
        format!(
            "the full verification of {short} has not passed: run ./.agents/bootstrap.sh verify (or queue it and drain the queue){other}"
        ),
    ))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn r7_a_record_is_written_as_python_writes_it() {
        let value = base::json::parse(r#"{"b": [1, {"z": null, "a": "\u00e9"}], "a": {}, "c": []}"#).unwrap();
        let mut out = String::new();
        render(&value, 1, &mut out);
        assert_eq!(out, "{\n \"a\": {},\n \"b\": [\n  1,\n  {\n   \"a\": \"\\u00e9\",\n   \"z\": null\n  }\n ],\n \"c\": []\n}");
    }
}
