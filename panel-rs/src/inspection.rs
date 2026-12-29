//! A disk can block even a stat or realpath. Only the disposable process
//! touches it. Read complete lines without a pipe thread that could outlive
//! the deadline. The helper and Git share a process group.
use std::io::{self, Read};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Condvar, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use crate::sync::locked;

const TICK: Duration = Duration::from_millis(5);

#[derive(Clone, Copy, PartialEq)]
pub enum Kind {
    Folder,
    Search,
    Creation,
}

impl Kind {
    pub fn limit(self) -> Duration {
        Duration::from_secs(match self {
            Self::Folder => 5,
            Self::Search => 25,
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

fn kill_group(id: u32) {
    #[cfg(unix)]
    if let Some(pid) = rustix::process::Pid::from_raw(id as i32) {
        let _ = rustix::process::kill_process_group(pid, rustix::process::Signal::KILL);
    }
}

struct Slot<'a> {
    owner: &'a Workers,
    kind: Kind,
    child: Option<Child>,
}

impl Drop for Slot<'_> {
    fn drop(&mut self) {
        // Also runs when the recipient closes its pipe or decoding panics.
        if let Some(child) = self.child.take() {
            self.owner.finish(child);
        }
        locked(&self.owner.active)[self.kind as usize] -= 1;
        self.owner.done.notify_all();
    }
}

impl Workers {
    pub fn stuck(&self) -> bool {
        self.stuck.load(Ordering::Acquire) > 0
    }

    pub fn cancel(&self) {
        self.closing.store(1, Ordering::Release);
        for &id in locked(&self.groups).iter() {
            kill_group(id);
        }
        self.done.notify_all();
    }

    pub fn wait_until(&self, until: Instant) {
        drop(
            self.done.wait_timeout_while(locked(&self.active), until.saturating_duration_since(Instant::now()), |n| *n != [0; 3]),
        );
    }

    pub fn stop(&self) {
        self.cancel();
        self.wait_until(Instant::now() + Duration::from_secs(1));
    }

    #[cfg(unix)]
    pub fn listen(&self) -> io::Result<()> {
        use signal_hook::consts::{SIGHUP, SIGINT, SIGTERM};
        for signal in [SIGHUP, SIGINT, SIGTERM] {
            signal_hook::flag::register_usize(signal, Arc::clone(&self.closing), signal as usize)?;
        }
        Ok(())
    }

    pub fn signal(&self) -> Option<u8> {
        let signal = self.closing.load(Ordering::Acquire);
        (signal != 0).then_some(signal as u8)
    }

    fn enter(&self, kind: Kind) -> Result<Slot<'_>, &'static str> {
        let mut active = locked(&self.active);
        let full = |counts: &[usize; 3]| {
            let count = counts[kind as usize];
            match kind {
                Kind::Folder => count >= 4,
                Kind::Search => count >= 1,
                Kind::Creation => count + self.stuck.load(Ordering::Acquire) >= 3,
            }
        };
        if kind == Kind::Creation && full(&active) {
            (active, _) = self
                .done
                .wait_timeout_while(active, Duration::from_secs(1), |counts| full(counts) && self.signal().is_none())
                .unwrap_or_else(std::sync::PoisonError::into_inner);
        }
        if self.signal().is_some() {
            return Err("closing");
        }
        if self.stuck.load(Ordering::Acquire) >= 3 || (kind == Kind::Creation && full(&active)) {
            return Err("stuck");
        }
        if full(&active) {
            return Err("busy");
        }
        active[kind as usize] += 1;
        Ok(Slot { owner: self, kind, child: None })
    }

    pub fn run(
        &self,
        kind: Kind,
        mut command: Command,
        limit: Duration,
        line: impl FnMut(&[u8]) -> io::Result<()>,
    ) -> Result<bool, &'static str> {
        let mut slot = self.enter(kind)?;
        let until = Instant::now() + limit;
        command.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::null());
        #[cfg(unix)]
        std::os::unix::process::CommandExt::process_group(&mut command, 0);
        let child = slot.child.insert(command.spawn().map_err(|_| "system")?);
        locked(&self.groups).push(child.id());
        self.read(child, until, crate::process::LARGEST, line).map_err(|error| match error.kind() {
            io::ErrorKind::FileTooLarge => "incomplete",
            _ => "system",
        })
    }

    fn read(
        &self,
        child: &mut Child,
        until: Instant,
        mut left: u64,
        mut line: impl FnMut(&[u8]) -> io::Result<()>,
    ) -> io::Result<bool> {
        let mut pipe = child.stdout.take().unwrap();
        #[cfg(unix)]
        rustix::fs::fcntl_setfl(&pipe, rustix::fs::OFlags::NONBLOCK)?;
        #[cfg(not(unix))]
        return Err(io::ErrorKind::Unsupported.into());
        let mut part = [0; 32768];
        let mut row = Vec::new();
        while self.signal().is_none() && Instant::now() < until {
            // Do not discard complete lines in the last buffer. At exactly
            // the limit, probe for EOF with one byte.
            let room = left.clamp(1, part.len() as u64) as usize;
            let count = match pipe.read(&mut part[..room]) {
                Ok(0) => return Ok(self.signal().is_none()),
                Ok(n) => n,
                Err(error) if error.kind() == io::ErrorKind::WouldBlock => {
                    thread::sleep(TICK);
                    continue;
                }
                Err(error) if error.kind() == io::ErrorKind::Interrupted => continue,
                Err(error) => return Err(error),
            };
            left = left.checked_sub(count as u64).ok_or(io::ErrorKind::FileTooLarge)?;
            for bytes in part[..count].split_inclusive(|c| *c == b'\n') {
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
        // Even a complete answer can leave a lookup of a listed clone in
        // progress. Signal the group before releasing the leader's PID.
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
        // A kernel wait on a disconnected disk can defer even SIGKILL.
        // Count and reap those children without holding a request open.
        let left = self.stuck.clone();
        left.fetch_add(1, Ordering::AcqRel);
        thread::spawn(move || {
            let _ = child.wait();
            left.fetch_sub(1, Ordering::AcqRel);
        });
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn four_probes_and_shutdown() {
        let workers = Workers::default();
        let slots: Vec<_> = (0..4).map(|_| workers.enter(Kind::Folder).unwrap()).collect();
        let search = workers.enter(Kind::Search).unwrap();
        assert_eq!(workers.enter(Kind::Search).err(), Some("busy"));
        drop(search);
        assert_eq!(workers.enter(Kind::Folder).err(), Some("busy"));
        drop(slots);
        workers.stuck.store(3, Ordering::Release);
        assert_eq!(workers.enter(Kind::Folder).err(), Some("stuck"));
        workers.stop();
        assert_eq!(workers.enter(Kind::Folder).err(), Some("closing"));
    }

    #[test]
    fn creation_limit_counts_active_and_unreaped_groups() {
        let workers = Workers::default();
        let two = [workers.enter(Kind::Creation).unwrap(), workers.enter(Kind::Creation).unwrap()];
        let third = workers.enter(Kind::Creation).unwrap();
        assert_eq!(workers.enter(Kind::Creation).err(), Some("stuck"));
        drop(third);
        workers.stuck.store(1, Ordering::Release);
        assert_eq!(workers.enter(Kind::Creation).err(), Some("stuck"));
        drop(two);
        assert!(workers.enter(Kind::Creation).is_ok());
    }

    #[test]
    fn search_has_a_hard_deadline() {
        assert_eq!(Kind::Search.limit(), Duration::from_secs(25));
    }

    #[cfg(unix)]
    #[test]
    fn keep_complete_lines_up_to_the_last_byte_of_64_mib() {
        let mut command = Command::new(env!("PANEL_PYTHON"));
        command.args([
            "-I",
            "-B",
            "-S",
            "-c",
            r#"
import sys
block = b'x' * (1024 * 1024 - 1) + b'\n'
for i in range(64):
    sys.stdout.buffer.write(block)
sys.stdout.buffer.write(b'one too many\n')
"#,
        ]);
        let mut lengths = Vec::new();
        let kind = Kind::Search;
        let result = Workers::default().run(kind, command, kind.limit(), |line| {
            lengths.push(line.len());
            Ok(())
        });
        assert_eq!(lengths, vec![1024 * 1024; 64]);
        assert_eq!(result, Err("incomplete"));
    }

    #[cfg(unix)]
    fn descendant(line: &[u8]) -> rustix::process::Pid {
        let raw = std::str::from_utf8(line).unwrap().trim().parse::<i32>().unwrap();
        rustix::process::Pid::from_raw(raw).unwrap()
    }

    #[cfg(unix)]
    fn assert_gone(child: rustix::process::Pid) {
        let until = Instant::now() + Duration::from_secs(1);
        while rustix::process::test_kill_process(child).is_ok() {
            if Instant::now() >= until {
                let _ = rustix::process::kill_process(child, rustix::process::Signal::KILL);
                panic!("worker descendant survived");
            }
            thread::sleep(TICK);
        }
    }

    #[cfg(unix)]
    #[test]
    fn even_a_successful_reader_leaves_no_descendant() {
        let mut command = Command::new("/bin/sh");
        command.args(["-c", "trap '' HUP; /bin/sleep 15 >/dev/null & echo $!"]);
        let mut pid = None;
        let result = Workers::default().run(Kind::Folder, command, Kind::Folder.limit(), |line| {
            pid = Some(descendant(line));
            Ok(())
        });
        assert_gone(pid.unwrap());
        assert_eq!(result, Ok(true));
    }

    #[cfg(unix)]
    #[test]
    fn stop_interrupts_an_active_group() {
        let workers = Workers::default();
        thread::scope(|scope| {
            let (send, receive) = std::sync::mpsc::channel();
            let workers = &workers;
            let running = scope.spawn(move || {
                let mut command = Command::new("/bin/sh");
                command.args(["-c", "/bin/sleep 15 & echo $!; wait"]);
                workers.run(Kind::Folder, command, Duration::from_secs(10), |line| {
                    send.send(descendant(line)).unwrap();
                    Ok(())
                })
            });
            let child = receive.recv_timeout(Duration::from_secs(2)).unwrap();
            assert!(rustix::process::test_kill_process(child).is_ok());
            workers.stop();
            assert_eq!(running.join().unwrap(), Ok(false));
            assert_gone(child);
        });
    }
}
