//! A planned turn. The supervisor owns an unreaped session leader, not necessarily
//! the planner (check.sh can stand between them). Notes give names and priorities,
//! never permission to signal. A daemon with a new session is outside the run.
use std::collections::HashSet;
use std::fs::{File, OpenOptions, remove_file};
use std::io::{self, BufRead, BufReader, Read, Seek, SeekFrom, Write};
use std::os::unix::fs::OpenOptionsExt;
use std::os::unix::process::ExitStatusExt;
use std::path::PathBuf;
use std::process::{Child, id};
use std::sync::mpsc;
use std::thread::{self, sleep};
use std::time::{Duration, Instant};

use base::error::{Found, Trouble, wrong};
use base::files::LIST;
use base::json::{self, Value};
use base::process::ended;
use checks::{Launch, Limits, limits, stacks, turns};
use kernel::python::os_error;
use rustix::fs::{FlockOperation, fcntl_lock};
use rustix::process::{self, Pid, Signal, kill_process_group};

const NOTES: &str = "HARNESS_CHECK_GROUPS";
const INSIDE: &str = "HARNESS_CHECK_INSIDE";
const GRACE: Duration = Duration::from_secs(2);
const CHECKS_GRACE: Duration = Duration::from_secs(3);
const STACKS_GRACE: Duration = Duration::from_secs(20);
const FORCE: Duration = Duration::from_secs(5);
const STEP: Duration = Duration::from_millis(40);

#[path = "planner.rs"]
mod planner;
pub use planner::{Groups, Stats};

// A terminal that no longer reads must not hold up cleanup or the machine lock.
fn warn(line: String) {
    let (sent, received) = mpsc::channel();
    if thread::Builder::new()
        .spawn(move || {
            let _ = writeln!(io::stderr(), "{line}");
            let _ = sent.send(());
        })
        .is_ok()
    {
        let _ = received.recv_timeout(STEP);
    }
}

struct Notes {
    path: PathBuf,
    reader: BufReader<File>,
    partial: Vec<u8>,
    planners: Vec<(Pid, Option<String>)>,
    checks: Vec<(Pid, String)>,
}

impl Drop for Notes {
    fn drop(&mut self) {
        let _ = remove_file(&self.path);
    }
}

fn number(n: i64) -> Option<Pid> {
    Pid::from_raw(i32::try_from(n).ok()?.max(0)).filter(|pid| pid.as_raw_pid() > 1)
}

impl Notes {
    fn create() -> Found<Self> {
        let path = limits::lock_folder()?.join(format!("groups-{}-{}", id(), turns::nonce()));
        let file = OpenOptions::new()
            .read(true)
            .append(true)
            .create_new(true)
            .mode(0o600)
            .open(&path)
            .map_err(|e| os_error(&e, &path))?;
        let notes = Self { path, reader: BufReader::new(file), partial: vec![], planners: vec![], checks: vec![] };
        // The planner checks the lock holder, not just contention on an old file.
        fcntl_lock(notes.reader.get_ref(), FlockOperation::NonBlockingLockExclusive).map_err(io::Error::from)?;
        Ok(notes)
    }

    // Only read the new suffix. The planner may still be appending the last line.
    fn update(&mut self, sid: Pid) -> Found<()> {
        let mut budget = LIST;
        while budget > 0 {
            let n = (&mut self.reader).take(budget).read_until(b'\n', &mut self.partial)?;
            if n == 0 {
                break;
            }
            budget -= n as u64;
            if self.partial.len() as u64 > LIST {
                return wrong(format!("{}: oversized planner note", self.path.display()));
            }
            if !self.partial.ends_with(b"\n") {
                break;
            }
            let note = json::parse_bytes(&self.partial);
            self.partial.clear();
            let Some(Value::List(fields)) = note else { continue };
            let [Value::Text(what), value, rest @ ..] = fields.as_slice() else { continue };
            if what == "planner" && value == &Value::Null {
                // Python's unkeyed end cannot complete a Rust planner.
                self.planners.retain(|(_, token)| token.is_some());
                continue;
            }
            let Value::Int(n) = value else { continue };
            let Some(pid) = number(*n) else { continue };
            match what.as_str() {
                "planner" if pid == sid || process::getsid(Some(pid)) == Ok(sid) => {
                    // A planner below a shell cannot assume that it owns its
                    // session. Confirm the reservation before it starts work.
                    if let [Value::Text(token)] = rest
                        && token.len() == 32
                        && token.bytes().all(|c| c.is_ascii_hexdigit())
                    {
                        self.planners.push((pid, Some(token.clone())));
                        let offset = self.reader.stream_position()?;
                        self.reader.get_mut().write_all(receipt(token, sid).as_bytes())?;
                        self.reader.seek(SeekFrom::Start(offset))?;
                    } else {
                        self.planners.push((pid, None));
                    }
                }
                "finished" if let [Value::Text(token)] = rest => {
                    self.planners.retain(|(p, t)| *p != pid || t.as_ref() != Some(token));
                }
                "check" if let [Value::Text(name)] = rest => self.checks.push((pid, name.clone())),
                "ended" => self.checks.retain(|(group, _)| *group != pid),
                _ => (),
            }
        }
        Ok(())
    }

    fn blame(&self) -> String {
        if self.checks.is_empty() {
            return String::new();
        }
        let names = self.checks.iter().map(|(_, name)| name.as_str()).collect::<Vec<_>>().join(", ");
        format!("; checks that were running: {names}")
    }

    fn active(&self, child: &Child) -> bool {
        let sid = Pid::from_child(child);
        self.planners.iter().any(
            |&(pid, _)| {
                if pid == sid { !ended(child).unwrap_or(false) } else { process::getsid(Some(pid)) == Ok(sid) }
            },
        )
    }

    fn signal_planners(&self, sid: Pid, sig: Signal) {
        let _ = kill_process_group(sid, sig);
        // A wrapper may have put the planner in another group. A note
        // alone cannot establish that the group still belongs to this run.
        for &(pid, _) in &self.planners {
            if let Ok(group) = process::getpgid(Some(pid))
                && group != sid
                && turns::belongs(pid, group.as_raw_pid(), sid)
            {
                let _ = kill_process_group(group, sig);
            }
        }
    }

    // A check may outlive a killed planner. With no list we can only find a
    // recorded group while its own leader still proves both identities.
    // Force the group in this one verified window. TERM could remove our
    // only witness and leave a child that ignores it out of reach.
    fn force_known(&self, sid: Pid) {
        for &(group, _) in &self.checks {
            if group != sid && turns::belongs(group, group.as_raw_pid(), sid) {
                let _ = kill_process_group(group, Signal::KILL);
            }
        }
    }

    fn recorded(&self, sid: Pid) -> HashSet<i32> {
        self.checks.iter().filter(|(g, _)| *g != sid).map(|(g, _)| g.as_raw_pid()).collect()
    }

    fn force_checks(&self, sid: Pid) -> Found<()> {
        self.force_known(sid);
        let groups = self.recorded(sid);
        let until = Instant::now() + FORCE;
        let result = turns::members(sid).and_then(|mut rows| {
            rows.retain(|row| groups.contains(&row.group));
            turns::signal_members(sid, &rows, Signal::KILL, until, groups)
        });
        match result {
            Ok(_) | Err(Trouble::Missing(_)) => Ok(()),
            Err(e) => Err(e),
        }
    }

    // The request to the planner is TERM even for a deadline, INT or HUP.
    // It must be free to reap Cargo, drain workers and run down uninterrupted.
    fn stop(&mut self, child: &Child) -> Found<()> {
        let sid = Pid::from_child(child);
        self.update(sid)?;
        self.signal_planners(sid, Signal::TERM);
        let start = Instant::now();
        while self.active(child) && !self.checks.is_empty() {
            if start.elapsed() >= CHECKS_GRACE {
                self.force_checks(sid)?;
                break;
            }
            sleep(STEP);
            self.update(sid)?;
        }
        let start = Instant::now();
        while self.active(child) {
            if start.elapsed() >= STACKS_GRACE {
                self.signal_planners(sid, Signal::KILL);
                warn(format!("[WARN] the run did not stop by itself in {} s: it is forced", STACKS_GRACE.as_secs()));
                break;
            }
            sleep(STEP);
            self.update(sid)?;
        }
        Ok(())
    }
}

fn receipt(token: &str, sid: Pid) -> String {
    format!("[\"session\", {}, \"{token}\"]\n", sid.as_raw_pid())
}

// The orphaned planner itself lives in this session until cleanup returns.
fn survivors(sid: Pid) -> Found<Vec<turns::Member>> {
    let mut rows = turns::members(sid)?;
    rows.retain(|r| r.pid != process::getpid());
    Ok(rows)
}

fn sweep(
    sid: Pid,
    notes: Option<&Notes>,
    mut rows: Vec<turns::Member>,
    sig: Signal,
    until: Instant,
) -> Found<Vec<turns::Member>> {
    // Only the supervisor with the unreaped child may signal the leader's
    // group directly. An orphaned planner must verify each peer instead.
    if notes.is_some() {
        if rows.iter().all(|r| r.group == sid.as_raw_pid()) {
            return Ok(rows);
        }
        rows.retain(|r| r.group != sid.as_raw_pid());
    }
    let groups = if sig == Signal::KILL { notes.map(|n| n.recorded(sid)).unwrap_or_default() } else { HashSet::new() };
    let mut fresh = turns::signal_members(sid, &rows, sig, until, groups)?;
    fresh.retain(|r| r.pid != process::getpid());
    Ok(fresh)
}

fn clean(sid: Pid, notes: Option<&Notes>, asked: bool) -> Found<()> {
    let send = |sig| notes.is_some() && kill_process_group(sid, sig).is_ok();
    let term = !asked && send(Signal::TERM);
    let grace = Instant::now() + GRACE;
    let mut found = survivors(sid).and_then(|rows| sweep(sid, notes, rows, Signal::TERM, grace));
    while found.as_ref().is_ok_and(|rows| !rows.is_empty()) && Instant::now() < grace {
        sleep(STEP);
        found = survivors(sid);
    }
    if found.is_err() {
        if let Some(n) = notes {
            n.force_known(sid);
        }
        if term || asked {
            sleep(grace.saturating_duration_since(Instant::now()));
        }
    }
    send(Signal::KILL);
    let until = Instant::now() + FORCE;
    // The last TERM list can nominate candidates, but each still needs
    // fresh proof. Even after an empty list look again for a racing fork.
    let mut pending = None;
    let mut first = None;
    match found {
        Ok(rows) if !rows.is_empty() => pending = Some(rows),
        Err(e) if !matches!(e, Trouble::Missing(_)) => first = Some(e),
        _ => (),
    }
    loop {
        // Always observe after the last KILL, even if its second list alone
        // took us past the deadline. Only this observation judges survivors.
        let result = match pending.take().map_or_else(|| survivors(sid), Ok) {
            Ok(rows) if rows.is_empty() => break,
            Ok(_) if Instant::now() >= until => return wrong("check processes could not be stopped"),
            Ok(rows) => sweep(sid, notes, rows, Signal::KILL, until),
            Err(Trouble::Missing(_)) if Instant::now() >= until => {
                warn("[WARN] ps unavailable, could not inspect the check session during cleanup".into());
                break;
            }
            Err(e) => Err(e),
        };
        match result {
            Ok(_) => (),
            Err(e) => {
                if let Some(n) = notes {
                    n.force_known(sid);
                }
                if !matches!(e, Trouble::Missing(_)) {
                    return Err(e);
                }
            }
        }
        sleep(STEP);
    }
    first.map_or(Ok(()), Err)
}

/// Keep the leader uncollected through every session signal and owner-specific stack sweep.
pub fn supervise(mut run: Launch, limits: &Limits) -> Found<u8> {
    turns::listen()?;
    turns::proceed()?;
    let mut notes = Notes::create()?;
    let mut watch = turns::Watch::new(limits, 0.5)?;
    watch.report = warn;
    run.env.insert(NOTES.into(), notes.path.clone().into());
    run.env.insert(limits::SESSION.into(), id().to_string().into());
    let mut child = turns::spawn_planned(run)?;
    let sid = Pid::from_child(&child);
    let result = turns::monitor(&child, limits.timeout, || {
        notes.update(sid)?;
        watch.exceeded(|| turns::measure(&child, true), || notes.blame())
    });
    let updated = notes.update(sid);
    let asked = result != Ok(None) || notes.active(&child);
    let stop = if asked { notes.stop(&child) } else { Ok(()) };
    let cleanup = clean(sid, Some(&notes), asked);
    if !ended(&child).unwrap_or(false) {
        let _ = child.kill();
    }
    let last = notes.update(sid);
    if !notes.planners.is_empty() {
        match turns::recovery_stop() {
            Ok(stop) => {
                let recover = move |cmd, time, action| stacks::run(cmd, time, action, true, &stop);
                for &(pid, _) in &notes.planners {
                    if pid == sid || !stacks::alive(pid.as_raw_pid()).unwrap_or(true) {
                        let _ = stacks::sweep(&mut warn, Some(pid.as_raw_pid() as u32), Some(&recover));
                    }
                }
            }
            Err(e) => warn(format!("[WARN] stack recovery: {e}")),
        }
    }
    let status = child.wait()?;
    turns::proceed()?;
    updated?;
    stop?;
    cleanup?;
    last?;
    let code = result?.or(status.code()).unwrap_or_else(|| 128 + status.signal().unwrap());
    if code == 0 && !notes.planners.is_empty() {
        return wrong("the planner did not finish");
    }
    Ok(code as u8)
}
