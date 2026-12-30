//! Admission and supervision shared with the planner.
use std::collections::HashSet;
use std::env;
use std::ffi::OsStr;
use std::fs::{File, OpenOptions};
use std::io::{self, Write};
use std::os::unix::fs::{MetadataExt, OpenOptionsExt};
use std::os::unix::process::ExitStatusExt;
use std::path::Path;
use std::process::{Child, Command, id};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, OnceLock};
use std::thread::sleep;
use std::time::{Duration, Instant};

use base::error::{Found, Trouble, wrong};
use base::process::{Commands, ended};
use base::text::path;
use kernel::{look, optional, python::os_error};
use rustix::fs::OFlags;
use rustix::process::{self, Pid, Signal, kill_process_group};
use signal_hook::consts::{SIGHUP, SIGINT, SIGTERM};

use crate::limits::{self, Pool, SESSION, WAITED, setting};
use crate::{Decides, Launch, Limits, Planner, Simple, judge};

#[path = "session.rs"]
mod worker;
pub(crate) use worker::spawn_cleanup;
pub use worker::within;
pub use worker::{nonce, session, spawn_check, spawn_planned, spawn_session};

const STEP: Duration = Duration::from_millis(10);
const FLAGS: i32 = (OFlags::NOFOLLOW.bits() | OFlags::NONBLOCK.bits() | OFlags::NOCTTY.bits()) as i32;
pub const POLL: Duration = Duration::from_secs(1);

/// smff enters here again as phase planner or session leader.
pub const WORKER: &str = "check-worker";

static SIGNAL: OnceLock<Found<Arc<AtomicUsize>>> = OnceLock::new();

/// Only mains that poll stopped may replace the default signal action. Registration failure
/// prevents the run. In particular on-edit must remain interruptible even while blocked.
pub fn listen() -> Found<()> {
    SIGNAL.get_or_init(listen_for_stop).as_ref().map(|_| ()).map_err(Clone::clone)
}

fn listen_for_stop() -> Found<Arc<AtomicUsize>> {
    let flag = Arc::new(AtomicUsize::new(0));
    for signal in [SIGINT, SIGTERM, SIGHUP] {
        signal_hook::flag::register_usize(signal, Arc::clone(&flag), signal as usize)?;
    }
    Ok(flag)
}

/// A supervisor recovering a dead planner's stacks can itself be interrupted.
/// Keep the original stop frozen for the exit status.
pub fn recovery_stop() -> Found<impl Fn() -> Option<i32> + Send + Sync> {
    static RECOVERY: OnceLock<Found<Arc<AtomicUsize>>> = OnceLock::new();
    let flag = RECOVERY.get_or_init(listen_for_stop).as_ref().map_err(Clone::clone)?;
    flag.store(0, Ordering::SeqCst);
    Ok(move || {
        let signal = flag.load(Ordering::SeqCst);
        (signal != 0).then_some(signal as i32)
    })
}

/// Last arrival before the first poll (accepted in phase 1), then frozen through cleanup.
pub fn stopped() -> Option<i32> {
    static FIRST: OnceLock<i32> = OnceLock::new();
    let signal = SIGNAL.get()?.as_ref().ok()?.load(Ordering::SeqCst);
    (signal != 0).then(|| *FIRST.get_or_init(|| signal as i32))
}

pub fn proceed() -> Found<()> {
    stopped().map_or(Ok(()), |s| Err(Trouble::Stopped(s)))
}

// A busy machine can delay the helper: try again, and never take smaller ceilings for a query that timed out.
fn machine<T>(mut query: impl FnMut(u64) -> Found<T>) -> Found<Option<T>> {
    let answer = match query(2) {
        Err(Trouble::Late(_)) => {
            proceed()?;
            query(5)
        }
        other => other,
    };
    match answer {
        Err(Trouble::Late(why)) => wrong(why),
        other => Ok(other.ok()),
    }
}

fn system(tool: &str, args: &[&str]) -> Found<Option<String>> {
    let result = machine(|seconds| {
        let mut cmd = Command::new(tool);
        cmd.args(args).env("LC_ALL", "C");
        Commands::new(1).execute(cmd, tool, seconds)
    })?;
    Ok(result.and_then(|(ok, out, _)| ok.then(|| String::from_utf8_lossy(&out).trim().to_owned())))
}

fn config(key: &str) -> Found<Option<u64>> {
    Ok(system("/usr/bin/getconf", &[key])?.and_then(|s| s.parse().ok()))
}

#[cfg(target_os = "macos")]
fn physical() -> Found<Option<u64>> {
    Ok(system("/usr/bin/hostinfo", &[])?.and_then(|info| {
        let memory = info.lines().find_map(|s| s.strip_prefix("Primary memory available: "))?;
        Some((memory.strip_suffix(" gigabytes")?.parse::<f64>().ok()? * 1024.) as u64)
    }))
}

#[cfg(not(target_os = "macos"))]
fn physical() -> Found<Option<u64>> {
    Ok(config("_PHYS_PAGES")?.zip(config("PAGE_SIZE")?).map(|(pages, size)| (pages * size) >> 20))
}

pub fn budgets() -> Found<(u64, u64)> {
    let memory = (physical()?.unwrap_or(8192) / 4).clamp(256, 3072);
    let cores = (config("_NPROCESSORS_ONLN")?.unwrap_or(2) / 2).clamp(1, 4);
    Ok((setting("CHECK_RSS_MIB", memory, memory)?, setting("CHECK_CORES", cores, cores)?))
}

fn slot(pool: Pool, delivery: bool) -> Found<Vec<File>> {
    let folder = limits::lock_folder()?;
    let until = Instant::now() + pool.wait()?;
    let names: &[&str] = if delivery { &["gate"] } else { &["gate", "0", "1"] };
    let paths: Vec<_> = names.iter().map(|suffix| folder.join(format!("{}.{suffix}", pool.name()))).collect();
    let mut flags = OpenOptions::new();
    flags.read(true).write(true).create(true).mode(0o600).custom_flags(FLAGS);
    let files = paths.iter().map(|p| flags.open(p).map_err(|e| os_error(&e, p))).collect::<Found<Vec<_>>>()?;
    let take = |i: usize, shared| match if shared { files[i].try_lock_shared() } else { files[i].try_lock() } {
        Ok(()) => Ok(true),
        Err(std::fs::TryLockError::WouldBlock) => Ok(false),
        Err(std::fs::TryLockError::Error(e)) => Err(os_error(&e, &paths[i])),
    };
    loop {
        proceed()?;
        let gate = take(0, !delivery)?;
        let admitted = gate && (delivery || take(1, false)? || take(2, false)?);
        for (path, file) in paths.iter().zip(&files) {
            let m = file.metadata().map_err(|e| os_error(&e, path))?;
            if !m.is_file() || m.len() != 0 || !look::entry(path)?.is_some_and(|p| p.ino() == m.ino() && p.dev() == m.dev()) {
                return wrong(format!("invalid check lock: {}", path.display()));
            }
        }
        if admitted {
            return Ok(files);
        }
        if gate {
            files[0].unlock()?
        }
        if Instant::now() >= until {
            return wrong(format!("no free {} slot, work was not started", pool.name()));
        }
        sleep(Duration::from_millis(250));
    }
}

pub(crate) fn none_free(error: &Trouble) -> bool {
    error.said().starts_with("no free ")
}

/// Whether a check could start in a moment.
pub(crate) fn free() -> Found<bool> {
    if within(env::var_os(SESSION).as_deref())? {
        return Ok(true);
    }
    match slot(Pool::Now, false) {
        Err(e) if none_free(&e) => Ok(false),
        taken => taken.map(|_| true),
    }
}

pub struct Watch {
    memory: u64,
    cores: f64,
    next: Option<Instant>,
    busy: Option<Instant>,
    pub report: fn(String),
}

impl Watch {
    pub fn new(limits: &Limits, tolerance: f64) -> Found<Self> {
        Ok(Self {
            memory: limits.memory_mib,
            cores: limits.cores as f64 + tolerance,
            next: Some(Instant::now() + POLL),
            busy: None,
            report: |line| {
                let _ = writeln!(io::stderr(), "{line}");
            },
        })
    }

    /// Missing means no sampler. One that answered incompletely cannot authorize a pass.
    pub fn exceeded(&mut self, measure: impl FnOnce() -> Found<(f64, f64)>, blame: impl FnOnce() -> String) -> Found<bool> {
        let now = Instant::now();
        if self.next.is_none_or(|next| now < next) {
            return Ok(false);
        }
        self.next = Some(now + POLL);
        let (rss, cpu) = match measure() {
            Err(Trouble::Missing(_)) => {
                self.next = None;
                (self.report)("[WARN] ps unavailable, RSS and CPU sampling disabled for this run".into());
                return Ok(false);
            }
            sample => sample?,
        };
        if rss > self.memory as f64 {
            (self.report)(format!("[FAIL] group RSS {rss:.0} MiB exceeds {} MiB{}", self.memory, blame()));
            return Ok(true);
        }
        if cpu <= self.cores {
            self.busy = None;
        } else if now.duration_since(*self.busy.get_or_insert(now)).as_secs() >= 15 {
            (self.report)(format!("[FAIL] group CPU above {} cores for 15 s{}", self.cores, blame()));
            return Ok(true);
        }
        Ok(false)
    }
}

pub struct Member {
    pub pid: Pid,
    pub group: i32,
    start: String,
    seconds: u64,
    pub kib: u64,
    cpu: f64,
}

pub fn belongs(pid: Pid, group: i32, leader: Pid) -> bool {
    group > 0 && process::getpgid(Some(pid)).is_ok_and(|g| g.as_raw_pid() == group) && process::getsid(Some(pid)) == Ok(leader)
}

/// Only live members whose group and session agree.
pub fn members(leader: Pid) -> Found<Vec<Member>> {
    sample(leader, 10)
}

fn sample(leader: Pid, seconds: u64) -> Found<Vec<Member>> {
    // A process that ends can leave half a line.
    listed(leader, seconds).or_else(|_| listed(leader, seconds))
}

fn listed(leader: Pid, seconds: u64) -> Found<Vec<Member>> {
    let mut ps = Command::new("ps");
    ps.args(["-axo", "pid=,pgid=,stat=,rss=,pcpu=,lstart="]).env("LC_ALL", "C").env("TZ", "UTC0");
    let unavailable = || Trouble::Missing("ps".into());
    let (bytes, errors) = match Commands::new(1).execute(ps, "ps", seconds) {
        Ok((true, out, errors)) if !out.is_empty() || errors.is_empty() => (out, errors),
        // The cap cuts a list. A failed sampler gives none.
        Err(e) if e.said().starts_with("ps says more than ") => return Err(e),
        _ => return Err(unavailable()),
    };
    let bad = || Trouble::Other("ps: incomplete process list".into());
    let mut seen = false;
    let mut live = Vec::new();
    for line in std::str::from_utf8(&bytes).map_err(|_| bad())?.lines() {
        let fields: Vec<_> = line.split_whitespace().collect();
        let [pid, group, state, kib, percent, _, _, _, time, year] = fields[..] else { return Err(bad()) };
        let pid = pid.parse::<u32>().map_err(|_| bad())?;
        let group = group.parse::<i32>().map_err(|_| bad())?;
        let kib = kib.parse::<u64>().map_err(|_| bad())?;
        let percent = percent.parse::<f64>().map_err(|_| bad())?;
        if year.len() != 4
            || year.parse::<u16>().is_err()
            || time.len() != 8
            || !percent.is_finite()
            || percent < 0.
            || pid > i32::MAX as u32
        {
            return Err(bad());
        }
        seen |= pid == id();
        // Those of the kernel of Linux are of group 0, and rustix ends the program when asked for them.
        if pid < 2 || group < 1 || state.starts_with('Z') {
            continue;
        }
        let row =
            Member { seconds, pid: Pid::from_raw(pid as i32).unwrap(), group, start: fields[5..].join(" "), kib, cpu: percent };
        if belongs(row.pid, group, leader) {
            live.push(row);
        }
    }
    if !seen || !bytes.ends_with(b"\n") {
        return Err(bad());
    }
    if !errors.is_empty() {
        return Err(unavailable());
    }
    Ok(live)
}

pub fn measure(child: &Child, whole_session: bool) -> Found<(f64, f64)> {
    let leader = Pid::from_child(child);
    let rows = if whole_session { members(leader)? } else { sample(leader, 2)? };
    // On macOS the session can disappear before waitid sees the exit.
    if !rows.iter().any(|r| r.pid == leader) && process::getsid(Some(leader)) == Ok(leader) && !ended(child)? {
        return wrong("ps omitted the check leader");
    }
    let (mut rss, mut cpu) = (0., 0.);
    for row in rows.into_iter().filter(|r| whole_session || r.group == leader.as_raw_pid()) {
        rss += row.kib as f64;
        cpu += row.cpu;
    }
    Ok((rss / 1024., cpu / 100.))
}

/// Verify a whole pass against one more complete list. Return it as candidates
/// for the next pass, never as evidence of what survived a signal.
pub fn signal_members(leader: Pid, rows: &[Member], sig: Signal, until: Instant, mut groups: HashSet<i32>) -> Found<Vec<Member>> {
    let Some(first) = rows.first() else { return Ok(vec![]) };
    // Pin each candidate before looking again. Without its pin, a bare PID is never used on Linux.
    #[cfg(target_os = "linux")]
    let mut handles =
        rows.iter().map(|r| process::pidfd_open(r.pid, process::PidfdFlags::empty())).collect::<Vec<_>>().into_iter();
    let fresh = sample(leader, first.seconds)?;
    fn identity(r: &Member) -> (Pid, i32, &str) {
        (r.pid, r.group, r.start.as_str())
    }
    let seen: HashSet<_> = fresh.iter().map(identity).collect();
    // A slow list can exhaust the grace period: the verified batch still gets one interval.
    let stop = until.max(Instant::now() + STEP);
    for row in rows {
        if Instant::now() >= stop {
            break;
        }
        #[cfg(target_os = "linux")]
        let Some(Ok(handle)) = handles.next() else { continue };
        if !seen.contains(&identity(row)) {
            continue;
        }
        // A live member can prove a group whose leader has died. The next pass looks again: a fork can race killpg.
        if groups.contains(&row.group)
            && let Some(group) = Pid::from_raw(row.group)
            && belongs(row.pid, row.group, leader)
            && kill_process_group(group, sig).is_ok()
        {
            groups.remove(&row.group);
        }
        if belongs(row.pid, row.group, leader) {
            #[cfg(target_os = "linux")]
            let _ = process::pidfd_send_signal(handle, sig);
            #[cfg(not(target_os = "linux"))]
            let _ = process::kill_process(row.pid, sig);
        }
    }
    Ok(fresh)
}

fn sweep(leader: Pid, sig: Signal, until: Instant) -> Found<bool> {
    let mut rows = sample(leader, 2)?;
    let live = !rows.is_empty();
    // Judge the fresh observation, never the candidates we just signalled.
    if live && sig == Signal::KILL && Instant::now() >= until {
        return wrong("check processes could not be stopped");
    }
    rows.retain(|row| row.group != leader.as_raw_pid());
    signal_members(leader, &rows, sig, until, HashSet::new())?;
    Ok(live)
}

fn clean(child: &mut Child, disabled: bool) -> Found<()> {
    let leader = Pid::from_child(child);
    let term = kill_process_group(leader, Signal::TERM);
    let mut result = if disabled {
        Err(Trouble::Missing("ps".into()))
    } else {
        sweep(leader, Signal::TERM, Instant::now() + Duration::from_secs(2))
    };
    if result == Ok(true) || result.is_err() && term.is_ok() {
        sleep(Duration::from_millis(750));
    }
    let _ = kill_process_group(leader, Signal::KILL);
    if !ended(child)? {
        child.kill()?
    }
    if result == Ok(true) || result.is_ok() && term.is_ok() {
        let until = Instant::now() + Duration::from_secs(5);
        loop {
            result = sweep(leader, Signal::KILL, until);
            if result != Ok(true) {
                break;
            }
            sleep(STEP);
        }
    }
    match result {
        Err(Trouble::Missing(_)) => Ok(()),
        other => other.map(drop),
    }
}

/// Poll without collecting. Completion first: a check can end on time while a slow ps blocks the planner.
pub fn monitor(child: &Child, timeout: Option<Duration>, over: impl FnMut() -> Found<bool>) -> Found<Option<i32>> {
    poll(child, timeout, true, over)
}

fn poll(child: &Child, timeout: Option<Duration>, planned: bool, mut over: impl FnMut() -> Found<bool>) -> Found<Option<i32>> {
    let start = Instant::now();
    let running = || {
        proceed()?;
        if timeout.is_some_and(|t| start.elapsed() >= t) {
            return Err(Trouble::Late("check timed out".into()));
        }
        Ok(())
    };
    loop {
        if !planned {
            running()?;
        }
        if ended(child)? {
            return Ok(None);
        }
        if planned {
            running()?;
        }
        if over()? {
            return Ok(Some(125));
        }
        sleep(timeout.map_or(STEP, |t| STEP.min(t.saturating_sub(start.elapsed()))));
    }
}

fn wait(mut child: Child, timeout: Option<Duration>, mut watch: Option<Watch>) -> Found<i32> {
    let result = poll(&child, timeout, false, || match &mut watch {
        Some(w) => w.exceeded(|| measure(&child, false), String::new),
        None => Ok(false),
    });
    let cleanup = if let Some(w) = &watch {
        clean(&mut child, w.next.is_none())
    } else {
        if let Err(e) = &result {
            // It can be a run of its own, which stops its checks and its stacks before it ends.
            let _ = process::kill_process(Pid::from_child(&child), Signal::TERM);
            let until = Instant::now() + Duration::from_secs(if matches!(e, Trouble::Stopped(_)) { 20 } else { 2 });
            while !ended(&child).unwrap_or(false) && Instant::now() < until {
                sleep(STEP);
            }
            let _ = child.kill();
        }
        Ok(())
    };
    let status = child.wait()?;
    proceed()?;
    cleanup?;
    Ok(result?.or(status.code()).unwrap_or_else(|| -status.signal().unwrap()))
}

pub(crate) fn supervise(command: Launch, limits: &Limits) -> Found<u8> {
    let watch = Watch::new(limits, 0.)?;
    let code = wait(spawn_session(command)?, limits.timeout, Some(watch))?;
    Ok(if code < 0 { 128 - code } else { code } as u8)
}

pub fn run(mut command: Launch, timeout: Option<Duration>, delivery: bool, pool: Pool, decides: &dyn Decides) -> Found<i32> {
    proceed()?;
    if command.argv.is_empty() {
        return wrong("missing check command");
    }
    if within(command.env.get(OsStr::new(SESSION)).map(|v| v.as_os_str()))? {
        return wait(worker::nested(command)?, timeout, None);
    }
    let (memory_mib, cores) = budgets()?;
    let asked = Instant::now();
    let _slot = slot(pool, delivery)?;
    for key in ["OMP", "OPENBLAS", "MKL", "NUMEXPR", "RAYON"] {
        command.env.entry(format!("{key}_NUM_THREADS").into()).or_insert("1".into());
    }
    command.env.entry("VECLIB_MAXIMUM_THREADS".into()).or_insert("1".into());
    command.env.insert(SESSION.into(), id().to_string().into());
    command.env.insert(WAITED.into(), format!("{:.1}", asked.elapsed().as_secs_f64()).into());
    let result = decides.supervise(command, &Limits { memory_mib, cores, timeout });
    proceed()?;
    result.map(i32::from)
}

pub(crate) fn main(args: &[String], running: Option<&str>, planner: Planner) -> Found<u8> {
    listen()?;
    let root = Path::new(".");
    judge::of(root, running.unwrap_or_default())?;
    let command = Launch { argv: args.iter().map(|s| path(s).into_os_string()).collect(), ..crate::quality::launch() };
    delivery(root, command, planned(root), planner).map(|code| code as u8)
}

pub fn planned(root: &Path) -> Found<bool> {
    Ok(!optional::settings_on(root, "pace", root)?.is_empty() && optional::installed(root, "pace")?)
}

/// A delivery in its turn, once its judge is known. Below 0: the signal that ended a nested one.
pub fn delivery(root: &Path, command: Launch, planned: Found<bool>, planner: Planner) -> Found<i32> {
    listen()?;
    let result = (|| {
        let pool = Pool::configured()?;
        let lowest = env::var("HARNESS_CHECK_BACKGROUND").as_deref() == Ok("1");
        let _ = process::nice(if lowest { 19 } else { 5 });
        if lowest {
            let mut cmd = Command::new("ionice");
            cmd.args(["-c", "3", "-p", &id().to_string()]);
            let _ = Commands::new(1).execute(cmd, "ionice", 5);
        }
        let simple = Simple { worktree: root, planner };
        let decides = planned?.then(|| planner(root));
        run(command, None, true, pool, decides.as_deref().unwrap_or(&simple))
    })();
    proceed()?;
    result.map_err(|e| match e {
        Trouble::Stopped(_) => e,
        _ => Trouble::Other(format!("[FAIL] check resources: {e}")),
    })
}

#[cfg(test)]
#[path = "../tests/unit/turns.rs"]
mod tests;
