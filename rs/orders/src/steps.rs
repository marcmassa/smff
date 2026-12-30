//! The private steps of `order`: the same program, started again for one thing. `--step=guard <order>` is the guard; `--step=cli` waits until
//! its number is noted, and becomes the CLI.
use std::io::Write;
use std::os::unix::process::CommandExt;
use std::process::Command;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};

use base::error::Found;
use base::text::path;
use rustix::io::Errno;
use rustix::process::setsid;
use signal_hook::consts::{SIGHUP, SIGINT, SIGTERM, SIGTSTP};

pub(crate) const GUARD: &str = "--step=guard";
pub(crate) const CLI: &str = "--step=cli";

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

pub(crate) fn serve(args: &[String]) -> Option<Found<u8>> {
    match args {
        [step, ..] if step == GUARD => Some(crate::guard::guard()),
        [step, program, words @ ..] if step == CLI => Some(cli(program, words)),
        _ => None,
    }
}

/// Its input has one byte once its number is noted, and then the text of the order. If it closes before, nobody follows it.
fn cli(program: &str, words: &[String]) -> Found<u8> {
    crate::sys(setsid())?;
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
