//! Child processes with bounded output, a deadline, and caller-owned cancellation.
use std::io::{self, Read};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{Receiver, Sender, channel};
use std::sync::{Condvar, Mutex, PoisonError};
use std::thread;
use std::time::{Duration, Instant};

use crate::error::{Found, Trouble, wrong};

pub const LARGEST: u64 = 64 * 1024 * 1024;
const WHY: u64 = 4000;

enum Said {
    Out(io::Result<Vec<u8>>),
    Errors(io::Result<Vec<u8>>),
    Stop,
}

/// The commands of this process: how each one is told to stop.
#[derive(Default)]
struct Running {
    now: Vec<(u32, Sender<Said>)>,
    stopped: bool,
}

/// Ends a command with all that it started: each one is in a group of its own.
fn kill(child: &mut Child) {
    let group = rustix::process::Pid::from_child(child);
    let _ = rustix::process::kill_process_group(group, rustix::process::Signal::KILL); // it can be gone
    let _ = child.kill();
}

/// Whether a child has ended, without collecting it: until then its number and its group are of nobody else. An error for one
/// that was collected.
pub fn ended(child: &Child) -> io::Result<bool> {
    use rustix::process::{Pid, WaitId, WaitIdOptions as W, waitid};
    Ok(waitid(WaitId::Pid(Pid::from_child(child)), W::EXITED | W::NOWAIT | W::NOHANG)?.is_some_and(|it| !it.stopped()))
}

fn exited(child: &mut Child) -> io::Result<Option<std::process::ExitStatus>> {
    if !ended(child)? {
        return Ok(None);
    }
    kill(child);
    child.try_wait()
}

/// Each command must handle interrupts and termination by calling [Commands::stop]
/// from a normal thread before exiting. Children are in separate process groups.
/// Each caller owns its own limit and stop signal. Stopping one group
/// has no effect on a different group, even in the same process.
pub struct Commands {
    running: Mutex<Running>,
    left: Condvar,
    limit: usize,
}

impl Commands {
    pub const fn new(limit: usize) -> Self {
        assert!(limit > 0);
        Self { running: Mutex::new(Running { now: Vec::new(), stopped: false }), left: Condvar::new(), limit }
    }

    pub fn stop(&self) {
        let mut running = self.running.lock().unwrap_or_else(PoisonError::into_inner);
        running.stopped = true;
        self.left.notify_all();
        for (_, tell) in &running.now {
            let _ = tell.send(Said::Stop); // one that has just ended does not listen
        }
        drop(
            self.left
                .wait_timeout_while(running, Duration::from_secs(2), |running| !running.now.is_empty())
                .unwrap_or_else(PoisonError::into_inner),
        );
    }

    fn begin(&self, mut command: Command) -> Found<(Child, Sender<Said>, Receiver<Said>)> {
        let mut running = self.running.lock().unwrap_or_else(PoisonError::into_inner);
        while !running.stopped && running.now.len() >= self.limit {
            running = self.left.wait(running).unwrap_or_else(PoisonError::into_inner);
        }
        if running.stopped {
            return wrong("commands have stopped");
        }
        command.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped());
        std::os::unix::process::CommandExt::process_group(&mut command, 0);
        let child = command.spawn()?;
        let (tell, hear) = channel();
        running.now.push((child.id(), tell.clone()));
        Ok((child, tell, hear))
    }

    /// Whether a command ended well, what it printed, and the beginning of what it said of its errors. `name` is how it is called
    /// when it takes more than its seconds or prints too much.
    pub fn execute(&self, command: Command, name: &str, seconds: u64) -> Found<(bool, Vec<u8>, Vec<u8>)> {
        let (mut child, tell, hear) = self.begin(command)?;
        let number = child.id();
        let (out, errors) = (child.stdout.take(), child.stderr.take());
        let start = Instant::now();
        let limit = Duration::from_secs(seconds);
        let report = tell.clone();
        thread::spawn(move || {
            let read = || -> io::Result<Vec<u8>> {
                let mut why = Vec::new();
                if let Some(mut errors) = errors {
                    errors.by_ref().take(WHY).read_to_end(&mut why)?;
                    io::copy(&mut errors, &mut io::sink())?;
                }
                Ok(why)
            };
            let _ = report.send(Said::Errors(read()));
        });
        thread::spawn(move || {
            let mut said = Vec::new();
            let read = out.map_or(Ok(0), |out| out.take(LARGEST + 1).read_to_end(&mut said));
            let _ = tell.send(Said::Out(read.map(|_| said)));
        });
        // A child can close its pipes long before it exits, or another
        // process in its group can keep either pipe open. Bound both waits.
        let result = (|| {
            let mut output = None;
            let mut errors = None;
            loop {
                let left = limit.saturating_sub(start.elapsed());
                let drained = output.is_some() && errors.is_some();
                if drained && let Some(status) = exited(&mut child)? {
                    if status.code().is_none() {
                        return wrong(format!("{name} was killed: {status}"));
                    }
                    return Ok((status.success(), output.unwrap(), errors.unwrap()));
                }
                if left.is_zero() {
                    return Err(Trouble::Late(format!("{name} took more than {seconds} seconds")));
                }
                let wait = if drained { left.min(Duration::from_millis(1)) } else { left };
                match hear.recv_timeout(wait) {
                    Ok(Said::Out(Ok(data))) if data.len() as u64 > LARGEST => {
                        return wrong(format!("{name} says more than {} MB", LARGEST >> 20));
                    }
                    Ok(Said::Out(data)) => output = Some(data?),
                    Ok(Said::Errors(data)) => errors = Some(data?),
                    Ok(Said::Stop) => return wrong("commands have stopped"),
                    Err(_) => continue,
                }
            }
        })();
        if result.is_err() {
            kill(&mut child);
            let _ = child.wait();
        }
        let mut running = self.running.lock().unwrap_or_else(PoisonError::into_inner);
        running.now.retain(|(one, _)| *one != number);
        self.left.notify_all();
        result
    }
}
#[cfg(test)]
#[path = "../tests/unit/process.rs"]
mod tests;
