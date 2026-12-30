//! Processes that touch a disk in place of this one, each in a group of its own. At its limit the whole group is killed; what a dead disk
//! still holds is counted, and nobody waits for it.
use std::io::{self, Read};
use std::os::unix::process::CommandExt;
use std::process::{Child, ChildStdout, Command, Stdio};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Condvar, Mutex, MutexGuard, PoisonError};
use std::thread;
use std::time::{Duration, Instant};

use base::process::LARGEST;
use rustix::process::{Pid, Signal, kill_process_group};

const TICK: Duration = Duration::from_millis(5);
/// Processes that do not die: with them, no other begins.
const STUCK: usize = 3;

#[derive(Clone, Copy, PartialEq)]
pub enum Kind {
    Folder,
    Search,
    Creation,
}

impl Kind {
    pub(crate) fn named(said: &str) -> Option<Self> {
        [("folder", Self::Folder), ("search", Self::Search)].into_iter().find(|(name, _)| *name == said).map(|(_, kind)| kind)
    }

    pub fn limit(self) -> Duration {
        Duration::from_secs(match self {
            Self::Folder => 5,
            Self::Search => 25, // it ends by itself at 20
            Self::Creation => 10,
        })
    }
}

#[derive(Default)]
pub struct Workers {
    active: Mutex<[usize; 3]>,
    groups: Mutex<Vec<u32>>,
    done: Condvar,
    closing: Arc<AtomicUsize>,
    stuck: Arc<AtomicUsize>,
}

pub(crate) fn locked<T>(lock: &Mutex<T>) -> MutexGuard<'_, T> {
    lock.lock().unwrap_or_else(PoisonError::into_inner)
}

fn kill_group(id: u32) {
    if let Some(group) = i32::try_from(id).ok().and_then(Pid::from_raw) {
        let _ = kill_process_group(group, Signal::KILL); // it can be gone
    }
}

struct Slot<'a> {
    owner: &'a Workers,
    kind: Kind,
    child: Option<Child>,
}

impl Drop for Slot<'_> {
    // Also when who hears the lines fails.
    fn drop(&mut self) {
        if let Some(child) = self.child.take() {
            self.owner.finish(child);
        }
        locked(&self.owner.active)[self.kind as usize] -= 1;
        self.owner.done.notify_all();
    }
}

impl Workers {
    pub fn stuck(&self) -> bool {
        self.held() > 0
    }

    fn held(&self) -> usize {
        self.stuck.load(Ordering::Acquire)
    }

    /// Where a signal is written, to stop them: whoever has the program registers it.
    pub fn closing(&self) -> Arc<AtomicUsize> {
        Arc::clone(&self.closing)
    }

    pub fn signal(&self) -> Option<u8> {
        let signal = self.closing.load(Ordering::Acquire);
        (signal != 0).then_some(signal as u8)
    }

    pub fn cancel(&self) {
        self.closing.store(1, Ordering::Release);
        for &id in locked(&self.groups).iter() {
            kill_group(id);
        }
        self.done.notify_all();
    }

    pub fn wait_until(&self, until: Instant) {
        let left = until.saturating_duration_since(Instant::now());
        drop(self.done.wait_timeout_while(locked(&self.active), left, |active| *active != [0; 3]));
    }

    pub fn stop(&self) {
        self.cancel();
        self.wait_until(Instant::now() + Duration::from_secs(1));
    }

    fn enter(&self, kind: Kind) -> Result<Slot<'_>, &'static str> {
        let mut active = locked(&self.active);
        let full = |active: &[usize; 3]| match kind {
            Kind::Folder => active[kind as usize] >= 4,
            Kind::Search => active[kind as usize] >= 1,
            Kind::Creation => active[kind as usize] + self.held() >= STUCK,
        };
        if kind == Kind::Creation && full(&active) {
            let wait = self.done.wait_timeout_while(active, Duration::from_secs(1), |now| full(now) && self.signal().is_none());
            (active, _) = wait.unwrap_or_else(PoisonError::into_inner);
        }
        if self.signal().is_some() {
            return Err("closing");
        }
        if self.held() >= STUCK || kind == Kind::Creation && full(&active) {
            return Err("stuck");
        }
        if full(&active) {
            return Err("busy");
        }
        active[kind as usize] += 1;
        Ok(Slot { owner: self, kind, child: None })
    }

    /// Whether the command closed its output before its limit. `line` gets each whole line. Then its group is killed: also what a
    /// command that ended well left at work. `incomplete`: it said too much.
    pub fn run(
        &self,
        kind: Kind,
        mut command: Command,
        limit: Duration,
        line: impl FnMut(&[u8]) -> io::Result<()>,
    ) -> Result<bool, &'static str> {
        let mut slot = self.enter(kind)?;
        let until = Instant::now() + limit;
        command.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::null()).process_group(0);
        let mut child = base::process::start(&mut command).map_err(|_| "system")?;
        let pipe = child.stdout.take();
        locked(&self.groups).push(child.id());
        slot.child = Some(child);
        self.read(pipe.ok_or("system")?, until, LARGEST, line).map_err(|error| match error.kind() {
            io::ErrorKind::FileTooLarge => "incomplete",
            _ => "system",
        })
    }

    fn read(
        &self,
        mut pipe: ChildStdout,
        until: Instant,
        mut left: u64,
        mut line: impl FnMut(&[u8]) -> io::Result<()>,
    ) -> io::Result<bool> {
        rustix::fs::fcntl_setfl(&pipe, rustix::fs::OFlags::NONBLOCK)?;
        let (mut part, mut row) = ([0; 32768], Vec::new());
        while self.signal().is_none() && Instant::now() < until {
            // With nothing left, one byte tells whether it ended there.
            let room = left.clamp(1, part.len() as u64) as usize;
            let count = match pipe.read(&mut part[..room]) {
                Ok(0) => return Ok(self.signal().is_none()),
                Ok(count) => count,
                Err(error) if error.kind() == io::ErrorKind::WouldBlock => {
                    thread::sleep(TICK);
                    continue;
                }
                Err(error) if error.kind() == io::ErrorKind::Interrupted => continue,
                Err(error) => return Err(error),
            };
            left = left.checked_sub(count as u64).ok_or(io::ErrorKind::FileTooLarge)?;
            for bytes in part[..count].split_inclusive(|byte| *byte == b'\n') {
                row.extend_from_slice(bytes);
                if row.ends_with(b"\n") {
                    line(&row)?;
                    row.clear();
                }
            }
        }
        Ok(false)
    }

    fn finish(&self, mut child: Child) {
        // Before its number is free for another.
        kill_group(child.id());
        locked(&self.groups).retain(|id| *id != child.id());
        let _ = child.kill();
        let until = Instant::now() + Duration::from_millis(500);
        while Instant::now() < until {
            if matches!(child.try_wait(), Ok(Some(_))) {
                return;
            }
            thread::sleep(TICK);
        }
        let stuck = Arc::clone(&self.stuck);
        stuck.fetch_add(1, Ordering::AcqRel);
        thread::spawn(move || {
            let _ = child.wait();
            stuck.fetch_sub(1, Ordering::AcqRel);
        });
    }
}

#[cfg(test)]
#[path = "../tests/unit/workers.rs"]
mod tests;
