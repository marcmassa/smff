//! Run Git with the environment each caller needs.
use std::io::{Read, Write};
use std::os::unix::process::ExitStatusExt;
use std::path::Path;
use std::process::{Command, Stdio};
use std::sync::mpsc::{Sender, channel};
use std::thread;
use std::time::{Duration, Instant};

use base::error::{Found, Trouble, wrong};
use base::text::{from_system, path};

use crate::git_state::{GIT_LOCATION, MADE};
use crate::look;
use crate::python::{named, os_error};

#[derive(Clone, Debug, PartialEq)]
pub struct Ended {
    pub code: i32,
    pub out: Vec<u8>,
    pub errors: Vec<u8>,
}

impl Ended {
    pub fn well(&self) -> bool {
        self.code == 0
    }

    /// Preserve undecodable bytes.
    pub fn text(&self) -> String {
        from_system(&self.out)
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Env {
    /// Drop `GIT_*` and treat paths literally.
    All,
    /// Drop only `GIT_LOCATION` variables.
    Place,
    Keep,
}

/// Grace period for descendants holding pipes after Git exits.
const HELD: Duration = Duration::from_secs(5);
const LOOK: Duration = Duration::from_millis(20);

pub fn git(root: &Path, args: &[&str], input: Option<&[u8]>) -> Found<Ended> {
    git_as(Env::All, root, args, input, None)
}

/// Return exit codes. Fail on signals, timeouts and held pipes.
pub fn git_as(env: Env, root: &Path, args: &[&str], input: Option<&[u8]>, limit: Option<Duration>) -> Found<Ended> {
    collected(&mut command(env, root, args)?, &called(root, args), input, limit)
}

/// Git only warns about unreadable directories. An incomplete list must fail.
pub fn git_list(env: Env, root: &Path, args: &[&str], limit: Option<Duration>) -> Found<Ended> {
    let name = called(root, args);
    let ended = collected(&mut command(env, root, args)?, &name, None, limit)?;
    if ended.errors.is_empty() {
        return Ok(ended);
    }
    // Match warnings in English but keep the original output for locale-sensitive filters.
    let mut again = command(env, root, args)?;
    let said = from_system(&collected(again.env("LC_ALL", "C"), &name, None, limit)?.errors);
    match said.lines().find(|line| line.starts_with("warning: could not open directory")) {
        Some(line) => wrong(format!("{name}: {line}")),
        None => Ok(ended),
    }
}

fn command(env: Env, root: &Path, args: &[&str]) -> Found<Command> {
    if root.as_os_str().as_encoded_bytes().contains(&0) || args.iter().any(|arg| arg.contains('\0')) {
        return wrong("embedded null byte");
    }
    let mut command = Command::new("git");
    if env == Env::All {
        command.args(["--literal-pathspecs", "-C"]).arg(root);
    } else {
        if look::seen(root)?.is_none() {
            return Err(os_error(&rustix::io::Errno::NOENT.into(), root));
        }
        command.current_dir(root);
    }
    command.args(args.iter().map(|arg| path(arg)));
    for (name, _) in std::env::vars_os() {
        let taken = match env {
            Env::All => name.as_encoded_bytes().starts_with(b"GIT_"),
            Env::Place => GIT_LOCATION.iter().any(|one| name == *one),
            Env::Keep => false,
        };
        if taken {
            command.env_remove(name);
        }
    }
    Ok(command)
}

fn called(root: &Path, args: &[&str]) -> String {
    let args = args.strip_prefix(&MADE[..]).unwrap_or(args);
    format!("git {} in {}", args[..args.len().min(2)].join(" "), named(root))
}

fn collected(command: &mut Command, name: &str, input: Option<&[u8]>, limit: Option<Duration>) -> Found<Ended> {
    let broken = |error: std::io::Error| os_error(&error, Path::new("git"));
    command.stdin(if input.is_some() { Stdio::piped() } else { Stdio::inherit() });
    let mut child = base::process::start(command.stdout(Stdio::piped()).stderr(Stdio::piped())).map_err(broken)?;
    let began = Instant::now();
    let (tell, hear) = channel();
    // Descendants may keep a pipe open indefinitely.
    if let (Some(mut pipe), Some(said)) = (child.stdin.take(), input.map(<[u8]>::to_vec)) {
        // Git reports why it closed stdin early.
        thread::spawn(move || pipe.write_all(&said));
    }
    drain(0, child.stdout.take(), &tell);
    drain(1, child.stderr.take(), &tell);
    let mut said = [None, None];
    let mut gone: Option<Instant> = None;
    let found = loop {
        let whole = said.iter().all(Option::is_some);
        if gone.is_none() && base::process::ended(&child).map_err(broken)? {
            gone = Some(Instant::now());
        }
        match gone {
            Some(_) if whole => break Ok(()),
            Some(at) if at.elapsed() > HELD => break wrong(format!("{name} ended, and what it started holds its output")),
            None if limit.is_some_and(|limit| began.elapsed() >= limit) => {
                break Err(Trouble::Late(format!("{name} took more than {} seconds", limit.unwrap_or_default().as_secs())));
            }
            _ if whole => thread::sleep(Duration::from_millis(1)),
            _ => match hear.recv_timeout(LOOK) {
                Ok((which, Ok(bytes))) => said[which] = Some(bytes),
                Ok((_, Err(error))) => break Err(broken(error)),
                Err(_) => {}
            },
        }
    };
    if found.is_err() {
        let _ = child.kill(); // it can have ended
    }
    let status = child.wait().map_err(broken)?;
    found?;
    if let Some(signal) = status.signal() {
        return wrong(format!("{name} was killed by signal {signal}"));
    }
    let [out, errors] = said.map(Option::unwrap_or_default);
    Ok(Ended { code: status.code().unwrap_or(-1), out, errors })
}

type Part = (usize, std::io::Result<Vec<u8>>);

fn drain(which: usize, pipe: Option<impl Read + Send + 'static>, tell: &Sender<Part>) {
    let tell = tell.clone();
    thread::spawn(move || {
        let mut said = Vec::new();
        let read = pipe.map_or(Ok(0), |mut pipe| pipe.read_to_end(&mut said));
        let _ = tell.send((which, read.map(|_| said))); // nobody listens after an error
    });
}

pub(crate) fn failed<T>(what: &str, ended: &Ended) -> Found<T> {
    let why = from_system(&ended.errors);
    wrong(format!("{what}: {}", why.lines().next().unwrap_or("Git does not say why")))
}

#[cfg(test)]
#[path = "../tests/unit/git_run.rs"]
mod tests;
