//! Ctrl-C, TERM and HUP while something is written: they are only noted, so that what was done can be given back.
use crate::data::*;
use std::process::{Command, Stdio};
use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};

use signal_hook::consts::{SIGHUP, SIGINT, SIGTERM};

pub struct Signals(Arc<AtomicUsize>);

/// Whether who started this program had it ignore a signal, as `nohup` does. A child is born ignoring the same: one that sends it to
/// itself and goes on had it so. With no answer it is not ignored, and all is given back.
fn ignored(name: &str) -> bool {
    let asked =
        Command::new("/bin/sh").args(["-c", "kill -$0 $$; echo kept", name]).stdin(Stdio::null()).stderr(Stdio::null()).output();
    asked.is_ok_and(|said| said.stdout == b"kept\n")
}

impl Signals {
    pub fn listen() -> Found<Self> {
        let flag = Arc::new(AtomicUsize::new(0));
        for (name, signal) in [("INT", SIGINT), ("TERM", SIGTERM), ("HUP", SIGHUP)] {
            if !ignored(name) {
                signal_hook::flag::register_usize(signal, Arc::clone(&flag), signal as usize)?;
            }
        }
        Ok(Self(flag))
    }

    pub fn proceed(&self) -> Found<()> {
        match self.0.load(Ordering::SeqCst) {
            0 => Ok(()),
            signal => Err(Trouble::Stopped(signal as i32)),
        }
    }
}
