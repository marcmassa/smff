//! The planner side of check_groups. Only the worker which started a check
//! signals its reserved group and collects it. A nested run stays in that group.
use std::collections::HashMap;
use std::env;
use std::ffi::OsStr;
use std::fs::{File, OpenOptions};
use std::io::{self, Write};
use std::os::unix::fs::{FileExt, MetadataExt, OpenOptionsExt};
use std::os::unix::process::ExitStatusExt;
use std::path::PathBuf;
use std::process::{Child, Output, id};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Mutex, mpsc};
use std::thread::{self, sleep};
use std::time::{Duration, Instant};

use base::error::{Found, Trouble, wrong};
use base::files::LIST;
use base::json::{self, Json, Value};
use base::process::ended;
use checks::stacks::{self, Action, Stacks};
use checks::{Launch, limits, turns};
use rustix::fs::OFlags;
use rustix::process::{self, Pid, Signal, kill_process_group};

use super::{GRACE, INSIDE, NOTES, STEP, clean, warn};

fn stack(command: Launch, timeout: Duration, action: Action) -> Found<Output> {
    match action {
        // A stack never gives a hook here. If one came, a stop would end it as an up.
        Action::Up | Action::Hook => stacks::run(command, timeout, action, false, &turns::stopped),
        // Separate group, same session. Only after the planner is gone or
        // forced may the supervisor sweep a hung down with its other peers.
        Action::Down => stacks::run(command, timeout, action, false, &|| None),
    }
}

struct Link {
    notes: File,
    finish: String,
    confirmed: Option<Pid>,
    done: mpsc::Sender<()>,
    watcher: Option<thread::JoinHandle<bool>>,
}

fn held(file: &File, owner: Pid) -> bool {
    let write = process::FlockType::WriteLock;
    process::fcntl_getlk(file, &write.into()).is_ok_and(|r| r.is_some_and(|l| l.pid == Some(owner) && l.typ == write))
}

// Other planners may append both requests and replies between ours. Read
// only complete new lines and require our own nonce, session and lock holder.
fn confirm(notes: &File, mut offset: u64, owner: Pid, sid: Pid, token: &str) -> Found<()> {
    let start = Instant::now();
    let mut partial = Vec::new();
    let mut buffer = [0; 4096];
    while start.elapsed() < Duration::from_secs(5) {
        turns::proceed()?;
        if !held(notes, owner) {
            break;
        }
        let count = notes.read_at(&mut buffer, offset)?;
        if count == 0 {
            sleep(STEP);
            continue;
        }
        offset += count as u64;
        for chunk in buffer[..count].split_inclusive(|&c| c == b'\n') {
            partial.extend_from_slice(chunk);
            if partial.len() as u64 > LIST {
                return wrong("oversized planner note");
            }
            if partial.ends_with(b"\n") {
                if let Some(Value::List(fields)) = json::parse_bytes(&partial)
                    && let [Value::Text(tag), Value::Int(number), Value::Text(key)] = fields.as_slice()
                    && tag == "session"
                    && key == token
                {
                    if super::number(*number) != Some(sid) || !held(notes, owner) {
                        return wrong("wrong planner session");
                    }
                    return Ok(());
                }
                partial.clear();
            }
        }
    }
    wrong("planner session was not confirmed")
}

impl Link {
    fn open(path: PathBuf, sid: Pid) -> Found<Option<Self>> {
        let uid = process::getuid().as_raw();
        let name = path.file_name().unwrap_or_default().to_string_lossy();
        let parts = name.strip_prefix("groups-").and_then(|s| s.split_once('-'));
        let owner = env::var(limits::SESSION).ok().and_then(|v| v.parse().ok()).and_then(super::number);
        // A wrapper may unset SESSION. Only a verifiable lease can replace it.
        let Some(pid) = owner.or_else(|| super::number(parts?.0.parse().ok()?)) else { return Ok(None) };
        let number = pid.as_raw_pid();
        let lease = parts
            .is_some_and(|(p, key)| p == number.to_string() && key.len() == 32 && key.bytes().all(|c| c.is_ascii_hexdigit()));
        let folder = path.parent().unwrap_or(std::path::Path::new(""));
        if (!lease && name != format!("groups-{number}"))
            || folder.file_name() != Some(OsStr::new(&format!("harness-checks-{uid}")))
            || !kernel::look::entry(folder)?.is_some_and(|m| m.is_dir() && m.uid() == uid && m.mode() & 0o077 == 0)
        {
            return wrong(format!("invalid planner notes: {}", path.display()));
        }
        let flags = (OFlags::NOFOLLOW | OFlags::NONBLOCK | OFlags::NOCTTY).bits() as i32;
        let mut notes = OpenOptions::new().read(true).append(true).custom_flags(flags).open(&path)?;
        let m = notes.metadata()?;
        if !m.is_file() || m.nlink() != 1 || m.uid() != uid || (lease && m.mode() & 0o077 != 0) {
            return wrong(format!("invalid planner notes: {}", path.display()));
        }
        let mut confirmed = None;
        let finish = if lease {
            if !held(&notes, pid) {
                return wrong("planner session was not confirmed");
            }
            let token = turns::nonce();
            notes.write_all(format!("[\"planner\", {}, \"{token}\"]\n", id()).as_bytes())?;
            if sid != process::getpid() {
                confirm(&notes, m.len(), pid, sid, &token)?;
            }
            confirmed = Some(sid);
            format!(r#"["finished", {}, "{token}"]"#, id())
        } else {
            // Python's numeric notes give no authority over a shell's session.
            writeln!(notes, r#"["planner", {}]"#, id())?;
            if sid == process::getpid() {
                confirmed = Some(sid);
            }
            r#"["planner", null]"#.into()
        };
        let lock = notes.try_clone()?;
        let (done, wait) = mpsc::channel();
        // The supervisor's lock disappears even if its parent never waits or
        // its PID is reused. A Python supervisor uses the old numeric name.
        let watcher = thread::Builder::new().spawn(move || {
            let mut finishing = false;
            loop {
                let alive = if lease { held(&lock, pid) } else { stacks::alive(number).unwrap_or(false) };
                if !alive {
                    let _ = process::kill_process(process::getpid(), Signal::TERM);
                    warn("[FAIL] the supervisor of this run is gone: the run stops".into());
                    return true;
                }
                if finishing {
                    return false;
                }
                finishing = !matches!(wait.recv_timeout(STEP), Err(mpsc::RecvTimeoutError::Timeout));
            }
        })?;
        Ok(Some(Self { notes, finish, confirmed, done, watcher: Some(watcher) }))
    }
}

impl Drop for Link {
    fn drop(&mut self) {
        let _ = self.done.send(());
        if matches!(self.watcher.take().unwrap().join(), Ok(true))
            && let Some(sid) = self.confirmed
            && process::getsid(None) == Ok(sid)
        {
            let _ = clean(sid, None, false);
        }
    }
}

#[derive(Clone, Copy, Default)]
pub struct Stats {
    pub left: usize,
    /// A fault after spawning, distinct from a command failure or timeout.
    pub(crate) supervision_failed: bool,
    /// No wait4 rusage in safe std. A process-wide peak could belong to
    /// another check. Leave a peak between samples unknown.
    pub mib: Option<u64>,
}

#[derive(Default)]
struct Samples {
    next: Option<Instant>,
    peaks: HashMap<i32, Option<u64>>,
    finished: HashMap<String, Stats>,
}

pub struct Groups {
    link: Option<Link>,
    cancelled: AtomicBool,
    separate: bool,
    sid: Pid,
    samples: Mutex<Samples>,
}

impl Groups {
    /// Enter before preparing the first check, including its selector.
    pub fn enter(stacks: &mut Stacks) -> Found<Self> {
        turns::listen()?;
        turns::proceed()?;
        stacks.set_runner(Box::new(stack))?;
        let nested = env::var_os(INSIDE).is_some_and(|s| !s.is_empty());
        let sid = process::getsid(None).map_err(io::Error::from)?;
        let path = env::var_os(NOTES).filter(|s| !nested && !s.is_empty());
        // A direct library caller can outlive a failed run. Without an
        // enclosing turn there is nobody else to collect its descendants.
        let standalone = !nested && env::var_os(limits::SESSION).is_none_or(|s| s.is_empty());
        let separate = path.is_some() || standalone;
        let link = path.map(|s| Link::open(s.into(), sid)).transpose()?.flatten();
        Ok(Self { link, cancelled: AtomicBool::new(false), separate, sid, samples: Mutex::default() })
    }

    /// Wake this plan's workers without changing the process-wide signal state.
    pub(crate) fn cancel(&self) {
        self.cancelled.store(true, Ordering::Relaxed);
    }

    fn proceed(&self) -> Found<()> {
        turns::proceed()?;
        if self.cancelled.load(Ordering::Relaxed) {
            return wrong("check run cancelled");
        }
        Ok(())
    }

    fn note(&self, mut line: String) -> Found<()> {
        if let Some(link) = &self.link {
            line.push('\n');
            (&link.notes).write_all(line.as_bytes())?;
        }
        Ok(())
    }

    /// Call after joining all workers, also on failure. Sweep a cut stack start.
    pub fn finish(self, stacks: &mut Stacks, report: &mut dyn FnMut(String)) -> Found<()> {
        let closed = stacks.close(report);
        if turns::stopped().is_some() {
            stacks::sweep(report, Some(id()), Some(&stack))?;
        }
        closed?;
        if let Some(link) = &self.link {
            self.note(link.finish.clone())?;
        }
        drop(self);
        turns::proceed()
    }

    // Samples are estimates. A failed worker cannot excuse another worker
    // from waiting for the child it has already spawned.
    fn samples(&self) -> std::sync::MutexGuard<'_, Samples> {
        self.samples.lock().unwrap_or_else(std::sync::PoisonError::into_inner)
    }

    pub fn stats(&self, name: &str) -> Stats {
        self.samples().finished.get(name).copied().unwrap_or_default()
    }

    fn measure(&self) -> Found<bool> {
        let mut samples = self.samples();
        let now = Instant::now();
        if samples.next.is_some_and(|next| next > now) {
            return Ok(false);
        }
        samples.next = Some(now + turns::POLL);
        drop(samples);
        let rows = match turns::members(self.sid) {
            Err(Trouble::Missing(_)) => return Ok(false),
            other => other?,
        };
        let mut sums = HashMap::<_, u64>::new();
        for row in rows {
            let sum = sums.entry(row.group).or_default();
            *sum = sum.saturating_add(row.kib);
        }
        for (group, peak) in &mut self.samples().peaks {
            if let Some(kib) = sums.get(group) {
                *peak = (*peak).max(Some(kib.div_ceil(1024).max(1)));
            }
        }
        Ok(false)
    }

    /// The callback for checks::run::execute. A killed check gives a negative
    /// signal here, unlike the exit of the supervised turn.
    pub fn run(&self, name: &str, mut launch: Launch, timeout: Option<Duration>) -> Found<i32> {
        self.proceed()?;
        launch.env.remove(OsStr::new(NOTES));
        launch.env.insert(INSIDE.into(), "1".into());
        let separate = self.separate;
        let mut child = turns::spawn_check(launch, separate)?;
        let group = Pid::from_child(&child).as_raw_pid();
        if separate {
            self.samples().peaks.insert(group, None);
            // Diagnostic names are optional. Only registration and a
            // successful finish determine whether the planner returned.
            let _ = self.note(format!(r#"["check", {group}, {}]"#, name.to_json()));
        }
        let waited = turns::monitor(&child, timeout, || {
            self.proceed()?;
            if separate { self.measure() } else { Ok(false) }
        });
        let mut stats = Stats::default();
        let result = if separate {
            let left = stop_group(&child, self.sid);
            let _ = self.note(format!(r#"["ended", {group}]"#));
            stats.mib = self.samples().peaks.remove(&group).flatten();
            stats.left = left.as_ref().copied().unwrap_or(0);
            left.and(waited)
        } else {
            waited
        };
        // Always collect the child before propagating a monitor or waitid error.
        let done = ended(&child);
        if !matches!(done, Ok(true)) {
            let _ = child.kill();
        }
        let status = child.wait();
        stats.supervision_failed =
            done.is_err() || status.is_err() || matches!(&result, Err(e) if !matches!(e, Trouble::Late(_) | Trouble::Stopped(_)));
        self.samples().finished.insert(name.into(), stats);
        done?;
        let status = status?;
        result?;
        Ok(status.code().unwrap_or_else(|| -status.signal().unwrap()))
    }
}

fn stop_group(child: &Child, sid: Pid) -> Found<usize> {
    let group = Pid::from_child(child);
    let count = || turns::members(sid).map(|rows| rows.iter().filter(|r| r.group == group.as_raw_pid()).count());
    let left = count();
    let term = kill_process_group(group, Signal::TERM);
    let mut now = left.clone();
    if now != Ok(0) && term.is_ok() {
        let start = Instant::now();
        while start.elapsed() < GRACE && now != Ok(0) {
            if now.is_err() {
                sleep(GRACE.saturating_sub(start.elapsed()));
                break;
            }
            sleep(STEP);
            now = count();
        }
    }
    let _ = kill_process_group(group, Signal::KILL);
    // Do not hand a port to the next check until the previous users are gone.
    if matches!(now, Ok(n) if n != 0) {
        let start = Instant::now();
        loop {
            now = count();
            if !matches!(now, Ok(n) if n != 0) {
                break;
            }
            if start.elapsed() >= GRACE {
                return wrong("check group could not be stopped");
            }
            sleep(STEP);
        }
    }
    for result in [&left, &now] {
        if let Err(e) = result
            && !matches!(e, Trouble::Missing(_))
        {
            return Err(e.clone());
        }
    }
    Ok(left.unwrap_or_default())
}
