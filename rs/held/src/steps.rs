//! What starts a CLI and hears the signals, and the private steps of a command: the same program, started again for one thing.
//! `--step=guard <name>` is the guard; `--step=cli` waits until its number is noted, and becomes the CLI.
use std::io::Write;
use std::os::fd::{AsFd, AsRawFd, BorrowedFd, OwnedFd};
use std::os::unix::process::{CommandExt, ExitStatusExt};
use std::path::Path;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

use base::error::{Found, wrong};
use base::process::ended;
use base::text::path;
use kernel::git_state;
use rustix::fs::{OFlags, fcntl_getfl, fcntl_setfl};
use rustix::io::Errno;
use rustix::process::setsid;
use signal_hook::consts::{SIGHUP, SIGINT, SIGTERM, SIGTSTP};

use crate::place::{Kind, Place};
use crate::record::seconds;
use crate::sys;

pub const GUARD: &str = "--step=guard";
const CLI: &str = "--step=cli";
/// Rust closes for its children what it opened. What this process was given open, as the pipe of the panel, only a shell can close
/// without `unsafe`. The turn stays: `$1`.
const CLOSE: &str = r#"
keep=$1; shift
for file in /dev/fd/*; do
    fd=${file##*/}
    case $fd in 0|1|2|"$keep") continue ;; *[!0-9]*) exit 2 ;; esac
    eval "exec $fd>&-" || exit 2
done
exec "$@"
"#;

/// Whether this process was told to end.
pub struct Signals(Arc<AtomicBool>);

impl Signals {
    pub fn came(&self) -> bool {
        self.0.load(Ordering::SeqCst)
    }
}

/// From now on a signal to end is only noted. Ctrl-Z is not obeyed: who is suspended follows nothing.
pub fn listen() -> Found<Signals> {
    let came = Arc::new(AtomicBool::new(false));
    for signal in [SIGTERM, SIGINT, SIGHUP] {
        signal_hook::flag::register(signal, Arc::clone(&came))?;
    }
    signal_hook::flag::register(SIGTSTP, Arc::default())?;
    Ok(Signals(came))
}

/// What such a command does; None when it is no step.
pub fn serve(args: &[String], guard: fn() -> Found<u8>) -> Option<Found<u8>> {
    match args {
        [step, ..] if step == GUARD => Some(guard()),
        [step, program, words @ ..] if step == CLI => Some(cli(program, words)),
        _ => None,
    }
}

/// Starts a CLI as a step of the command of this place. It has the environment of `cli` alone, three pipes and the turn.
pub fn start<K: Kind>(_: &Place<K>, cli: &Command, root: &Path, turn: BorrowedFd) -> Found<Child> {
    let turn = sys(rustix::io::dup(turn))?; // open for the CLI
    let mut command = Command::new("/bin/bash");
    command.args(["-pc", CLOSE, K::NAME, &turn.as_raw_fd().to_string()]).arg(std::env::current_exe()?).args([K::NAME, CLI]);
    command.arg(cli.get_program()).args(cli.get_args()).current_dir(root).env_clear();
    command.envs(cli.get_envs().filter_map(|(name, value)| Some((name, value?))));
    Ok(command.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped()).spawn()?)
}

/// Its input has one byte once its number is noted, and then the text of the order. If it closes before, nobody follows it.
fn cli(program: &str, words: &[String]) -> Found<u8> {
    sys(setsid())?;
    loop {
        match rustix::io::read(std::io::stdin(), &mut [0_u8; 1]) {
            Ok(1) => break,
            Err(Errno::INTR) => (),
            _ => return Ok(2),
        }
    }
    let error = Command::new(path(program)).args(words.iter().map(|word| path(word))).exec();
    let _ = writeln!(std::io::stderr(), "{program} does not start: {}", base::error::words(&error));
    Ok(127)
}

pub fn no_wait(pipe: impl AsFd) -> Found<()> {
    sys(fcntl_getfl(&pipe).and_then(|flags| fcntl_setfl(&pipe, flags | OFlags::NONBLOCK)))
}

/// The input, the output and the errors of a CLI. None of them is waited for.
pub fn pipes_of(child: &mut Child) -> Found<(Option<ChildStdin>, Option<OwnedFd>, Option<OwnedFd>)> {
    let pipes = (child.stdin.take(), child.stdout.take().map(OwnedFd::from), child.stderr.take().map(OwnedFd::from));
    pipes.0.as_ref().map(no_wait).transpose()?;
    pipes.1.iter().chain(&pipes.2).try_for_each(no_wait)?;
    Ok(pipes)
}

pub fn since(pid: i32) -> Found<i64> {
    let since = git_state::process_start(pid.into())?;
    since.as_deref().and_then(seconds).map_or_else(|| wrong("`ps` does not say when it began"), Ok)
}

/// The exit code of the CLI, or below zero the signal that ended it. None for one that does not end.
pub fn collect(child: &mut Child, left: bool) -> Option<i32> {
    if left {
        let _ = child.kill(); // it is not collected yet, so its number is its own
    }
    let until = Instant::now() + Duration::from_secs(1);
    while !ended(child).unwrap_or(true) {
        if Instant::now() >= until {
            return None;
        }
        std::thread::sleep(Duration::from_millis(10));
    }
    let status = child.wait().ok()?;
    status.code().or_else(|| status.signal().map(|signal| -signal))
}
