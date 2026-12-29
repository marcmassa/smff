//! Child processes with bounded output, a deadline, and caller-owned cancellation.
use std::io::{self, Read, Write};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{Receiver, Sender, channel};
use std::sync::{Condvar, Mutex, PoisonError};
use std::thread;
use std::time::{Duration, Instant};

use crate::error::{Found, Trouble, wrong};

pub const LARGEST: u64 = 64 * 1024 * 1024;
const WHY: u64 = 4000;

enum Said {
    Input(io::Result<()>),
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
    #[cfg(unix)]
    if let Some(group) = i32::try_from(child.id()).ok().and_then(rustix::process::Pid::from_raw) {
        let _ = rustix::process::kill_process_group(group, rustix::process::Signal::KILL); // it can be gone
    }
    let _ = child.kill();
}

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
        command.stdout(Stdio::piped()).stderr(Stdio::piped());
        #[cfg(unix)]
        std::os::unix::process::CommandExt::process_group(&mut command, 0);
        let child = command.spawn()?;
        let (tell, hear) = channel();
        running.now.push((child.id(), tell.clone()));
        Ok((child, tell, hear))
    }

    /// Whether a command ended well, what it printed, and the beginning of what it said of its errors. `name` is how it is called
    /// when it takes more than its seconds or prints too much.
    pub fn execute(&self, command: Command, name: &str, seconds: u64) -> Found<(bool, Vec<u8>, Vec<u8>)> {
        self.execute_with_input(command, name, seconds, None)
    }

    pub fn execute_with_input(
        &self,
        mut command: Command,
        name: &str,
        seconds: u64,
        input: Option<Vec<u8>>,
    ) -> Found<(bool, Vec<u8>, Vec<u8>)> {
        command.stdin(if input.is_some() { Stdio::piped() } else { Stdio::null() });
        let (mut child, tell, hear) = self.begin(command)?;
        let number = child.id();
        let (out, errors) = (child.stdout.take(), child.stderr.take());
        let start = Instant::now();
        let limit = Duration::from_secs(seconds);
        // A helper that never reads must still be subject to the deadline.
        let mut sent = input.is_none();
        if let Some((mut pipe, bytes)) = child.stdin.take().zip(input) {
            let report = tell.clone();
            thread::spawn(move || {
                let _ = report.send(Said::Input(pipe.write_all(&bytes)));
            });
        }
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
                let drained = sent && output.is_some() && errors.is_some();
                if drained && let Some(status) = child.try_wait()? {
                    return Ok((status.success(), output.unwrap(), errors.unwrap()));
                }
                if left.is_zero() {
                    return Err(Trouble::Late(format!("{name} took more than {seconds} seconds")));
                }
                let wait = if drained { left.min(Duration::from_millis(1)) } else { left };
                match hear.recv_timeout(wait) {
                    Ok(Said::Input(done)) => {
                        done?;
                        sent = true;
                    }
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
        // A successful CLI help command can close both pipes but leave
        // a writer behind. Every invocation owns its entire process group.
        kill(&mut child);
        if result.is_err() {
            let _ = child.wait();
        }
        let mut running = self.running.lock().unwrap_or_else(PoisonError::into_inner);
        running.now.retain(|(one, _)| *one != number);
        self.left.notify_all();
        result
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[cfg(unix)]
    #[test]
    fn closing_stdout_does_not_cancel_the_deadline() {
        let mut command = Command::new("sh");
        command.args(["-c", "exec 1>&- 2>&-; sleep 2"]);
        let found = Commands::new(1).execute(command, "silent", 1);
        assert!(matches!(found, Err(Trouble::Late(_))));
    }

    #[cfg(unix)]
    #[test]
    fn a_full_input_pipe_does_not_cancel_the_deadline() {
        let mut command = Command::new("sleep");
        command.arg("10");
        let data = vec![0; 2_000_000];
        let found = Commands::new(1).execute_with_input(command, "busy", 1, Some(data));
        assert!(matches!(found, Err(Trouble::Late(_))));
    }

    #[test]
    fn stops_are_independent() {
        let first = Commands::new(1);
        let second = Commands::new(1);
        first.stop();
        assert!(first.execute(Command::new("git"), "git", 2).is_err());
        let mut cmd = Command::new("git");
        cmd.arg("--version");
        assert!(second.execute(cmd, "git", 2).unwrap().0);
    }
    #[cfg(unix)]
    #[test]
    fn a_command_that_lasts_too_long_is_ended_with_all_that_it_started() {
        let mut command = Command::new("sh");
        command.args(["-c", "sleep 30 & sleep 30"]);
        let began = std::time::Instant::now();
        let found = Commands::new(1).execute(command, "a sleep", 1);
        assert_eq!(found, Err(Trouble::Late("a sleep took more than 1 seconds".into())));
        assert!(began.elapsed() < Duration::from_secs(5));
    }
}
