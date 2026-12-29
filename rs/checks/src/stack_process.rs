//! Stack commands share the planner's session or start their own through the check worker.
use std::io::{self, PipeReader, PipeWriter, Read, pipe};
use std::os::unix::process::CommandExt;
use std::path::Path;
use std::process::{Child, Command, Output};
use std::thread::sleep;
use std::time::{Duration, Instant};

use base::error::{Found, Trouble, wrong};
use base::process::ended;
use kernel::python::os_error;
use rustix::fs::{OFlags, fcntl_setfl};
use rustix::io::Errno;
use rustix::process::{Pid, Signal, kill_process_group};

use super::{Action, Environment, Launch, assignments, limits, turns};

const STEP: Duration = Duration::from_millis(2);
const GRACE: Duration = Duration::from_secs(5);

// Four bytes suffice for each character of the 1,500-character diagnostic.
const TAIL: usize = 4 * 1500;
const BATCH: usize = 256 * 1024;

struct Stream {
    // Only up's stdout carries assignments. Other streams need just the tail.
    values: Option<Environment>,
    keep: usize,
    reader: PipeReader,
    bytes: Vec<u8>,
    closed: bool,
}

impl Stream {
    fn open(assignments: bool, keep: usize) -> Found<(Self, PipeWriter)> {
        let (reader, writer) = pipe()?;
        fcntl_setfl(&reader, OFlags::NONBLOCK).map_err(io::Error::from)?;
        Ok((Self { reader, bytes: Vec::new(), closed: false, keep, values: assignments.then(Environment::new) }, writer))
    }

    fn append(&mut self, data: &[u8]) -> Found<()> {
        let Some(values) = &mut self.values else {
            self.bytes.extend_from_slice(data);
            self.bytes.drain(..self.bytes.len().saturating_sub(self.keep));
            return Ok(());
        };

        // Keep the unfinished line, including any split UTF-8 sequence. Compact
        // complete batches to the last value for each key. A long line has no cap.
        let old = self.bytes.len();
        self.bytes.try_reserve(data.len()).map_err(|e| Trouble::Other(e.to_string()))?;
        self.bytes.extend_from_slice(data);
        if self.bytes.len() >= BATCH
            && let Some(i) = data.iter().rposition(|b| matches!(b, b'\n' | b'\r'))
        {
            let end = old + i + 1;
            assignments(values, &self.bytes[..end]);
            self.bytes.drain(..end);
        }
        Ok(())
    }

    fn finish(mut self) -> Vec<u8> {
        if let Some(mut values) = self.values
            && !values.is_empty()
        {
            assignments(&mut values, &self.bytes);
            self.bytes.clear();
            for (key, value) in values {
                self.bytes.extend_from_slice(key.as_encoded_bytes());
                self.bytes.push(b'=');
                self.bytes.extend_from_slice(value.as_encoded_bytes());
                self.bytes.push(b'\n');
            }
        }
        self.bytes
    }

    // One chunk per poll. Neither a full pipe nor a writer that escaped the group can starve the deadline.
    fn read(&mut self, keep: bool) -> Found<bool> {
        if self.closed {
            return Ok(false);
        }
        let mut chunk = [0; 32768];
        match self.reader.read(&mut chunk) {
            Ok(0) => self.closed = true,
            Ok(n) => {
                if keep {
                    self.append(&chunk[..n])?;
                }
                return Ok(true);
            }
            Err(e) if matches!(e.kind(), io::ErrorKind::WouldBlock | io::ErrorKind::Interrupted) => (),
            Err(e) => return Err(e.into()),
        }
        Ok(false)
    }
}

struct Pipes {
    out: Stream,
    errors: Option<Stream>,
}

impl Pipes {
    fn attach(command: &mut Launch, action: Action) -> Found<Self> {
        let (out, writer) = Stream::open(action == Action::Up, if action == Action::Hook { usize::MAX } else { TAIL })?;
        let errors = if action == Action::Up {
            let (errors, stderr) = Stream::open(false, TAIL)?;
            command.stderr = stderr.into();
            Some(errors)
        } else {
            command.stderr = writer.try_clone()?.into();
            None
        };
        command.stdout = writer.into();
        Ok(Self { out, errors })
    }

    fn drain(&mut self, keep: bool) -> Found<bool> {
        let out = self.out.read(keep)?;
        let errors = self.errors.as_mut().map(|p| p.read(keep)).transpose()?;
        Ok(out || errors == Some(true))
    }

    fn closed(&self) -> bool {
        self.out.closed && self.errors.as_ref().is_none_or(|p| p.closed)
    }

    fn wait(&mut self, child: &Child, start: Instant, timeout: Duration, stop: &dyn Fn() -> Option<i32>) -> Found<()> {
        loop {
            if let Some(sig) = stop() {
                return Err(Trouble::Stopped(sig));
            }
            if start.elapsed() >= timeout {
                return Err(Trouble::Late(format!("timed out after {} seconds", timeout.as_secs())));
            }
            let progress = self.drain(true)?;
            if self.closed() && ended(child)? {
                return Ok(());
            }
            if !progress {
                sleep(STEP.min(timeout.saturating_sub(start.elapsed())));
            }
        }
    }

    fn stop(&mut self, child: &mut Child) -> Found<()> {
        // Only a group created for this still-uncollected child. Its PID cannot be reused until wait.
        // Never take a signal target from the registry or from a process listing.
        let group = Pid::from_child(child);
        let mut result = Ok(());
        for sig in [Signal::TERM, Signal::KILL] {
            match kill_process_group(group, sig) {
                Ok(()) | Err(Errno::SRCH | Errno::PERM) => (),
                Err(e) => result = Err(io::Error::from(e).into()),
            }
            if sig == Signal::KILL && !ended(child).unwrap_or(false) {
                child.kill()?;
            }
            let start = Instant::now();
            while start.elapsed() < GRACE {
                let progress = self.drain(false).unwrap_or(false);
                if self.closed() && ended(child).unwrap_or(false) {
                    break;
                }
                if !progress {
                    sleep(STEP);
                }
            }
        }
        result
    }
}

fn spawn(launch: Launch, own_session: bool, action: Action) -> Found<Child> {
    if own_session {
        if action == Action::Down && turns::stopped().is_some() {
            return turns::spawn_cleanup(launch);
        }
        return turns::spawn_session(launch);
    }
    let Some((program, args)) = launch.argv.split_first() else { return wrong("missing stack command") };
    let mut cmd = Command::new(program);
    if let Some(root) = launch.cwd {
        cmd.current_dir(root);
    }
    cmd.args(args)
        .env_clear()
        .envs(launch.env)
        .stdin(launch.stdin)
        .stdout(launch.stdout)
        .stderr(launch.stderr)
        .process_group(0)
        .spawn()
        .map_err(|e| os_error(&e, Path::new(program)))
}

pub(super) fn ordinary(command: Launch, timeout: Duration, action: Action) -> Found<Output> {
    if action == Action::Down && turns::stopped().is_some() {
        run(command, timeout, action, true, &|| None)
    } else {
        // A live owner still has its own down command if the worker's channel directory
        // became unusable after up. Release will report the registry error.
        let session = action == Action::Up || limits::lock_folder().is_ok();
        run(command, timeout, action, session, &turns::stopped)
    }
}

/// Up uses separate pipes. Down and Hook duplicate a single writer so diagnostics keep their original order, whole for Hook.
/// The caller controls interruption during planned cleanup.
pub fn run(
    mut command: Launch,
    timeout: Duration,
    action: Action,
    own_session: bool,
    stop: &dyn Fn() -> Option<i32>,
) -> Found<Output> {
    if let Some(sig) = stop() {
        return Err(Trouble::Stopped(sig));
    }
    let start = Instant::now();
    let mut pipes = Pipes::attach(&mut command, action)?;
    let mut child = spawn(command, own_session, action)?;
    let result = pipes.wait(&child, start, timeout, stop);
    let cleanup = if result.is_err() { pipes.stop(&mut child) } else { Ok(()) };
    let status = child.wait()?;
    if let Some(sig) = stop() {
        return Err(Trouble::Stopped(sig));
    }
    cleanup?;
    result?;
    Ok(Output { status, stdout: pipes.out.finish(), stderr: pipes.errors.map_or_else(Vec::new, |p| p.bytes) })
}
