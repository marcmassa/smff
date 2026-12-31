//! The time that a hook has. When it is over the process ends, but never in the middle of a change to the log.
use std::io::Read;
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{RecvTimeoutError, Sender, channel};
use std::sync::{Arc, Mutex, PoisonError};
use std::thread;
use std::time::{Duration, Instant};

use base::error::{Found, wrong};

pub struct Turn {
    pub until: Instant,
    asked: Mutex<Asked>,
    decided: AtomicBool,
    tell: Sender<()>,
}

/// What another program is asked, one at a time.
#[derive(Default)]
struct Asked {
    child: Option<Child>,
    over: bool,
}

/// Bytes of an answer.
const ANSWER: u64 = 1 << 20;

/// Tells the end when it goes, also by a panic.
pub struct End(Sender<()>);

impl Drop for End {
    fn drop(&mut self) {
        let _ = self.0.send(());
    }
}

/// Does a work in another thread. It comes back when the work ends or its line is written, and else when the time is over: what
/// is left of the work ends with the process.
pub fn run(until: Instant, work: impl FnOnce(&Turn) + Send + 'static) {
    let (tell, hear) = channel();
    let mine = Arc::new(Turn { until, asked: Mutex::default(), decided: AtomicBool::new(false), tell });
    let its = Arc::clone(&mine);
    let begun = thread::Builder::new().spawn(move || {
        let _end = End(its.tell.clone());
        work(&its);
    });
    let left = until.saturating_duration_since(Instant::now());
    if begun.is_ok() && hear.recv_timeout(left) == Err(RecvTimeoutError::Timeout) && mine.may_write().is_none() {
        let _ = hear.recv();
    }
    let mut asked = mine.asked.lock().unwrap_or_else(PoisonError::into_inner);
    asked.over = true;
    if let Some(child) = &mut asked.child {
        end(child);
    }
}

/// Stops a program that can have ended, and collects it: who starts the hook can be the first process of a container, which collects
/// nothing. One that a disk holds is not waited for.
fn end(child: &mut Child) {
    let _ = child.kill();
    // A test asks that it is collected, and a computer with much work can need more than this for it.
    let late = Instant::now() + Duration::from_millis(if cfg!(test) { 5000 } else { 50 });
    while matches!(child.try_wait(), Ok(None)) && Instant::now() < late {
        thread::sleep(Duration::from_millis(1));
    }
}

impl Turn {
    /// What a program prints. It is killed at the end of the turn, and it is in the group that `bootstrap.sh` gives the hook, so who
    /// ends that group ends it too. So not `base::process`, which gives each one a group.
    pub fn ask(&self, command: &mut Command) -> Found<Vec<u8>> {
        command.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::null());
        let mut asked = self.asked.lock().unwrap_or_else(PoisonError::into_inner);
        if asked.over {
            return wrong("the time is over");
        }
        let mut child = command.spawn()?;
        let out = child.stdout.take();
        if let Some(mut before) = asked.child.replace(child) {
            end(&mut before);
        }
        drop(asked);
        let mut said = Vec::new();
        out.map_or(Ok(0), |out| out.take(ANSWER).read_to_end(&mut said))?;
        // One that was killed has said nothing, or a part.
        if self.asked.lock().unwrap_or_else(PoisonError::into_inner).over {
            return wrong("the time is over");
        }
        Ok(said)
    }

    /// A snapshot must be complete, also when the program closes its output before it fails.
    pub fn snapshot(&self, command: &mut Command) -> Option<Vec<u8>> {
        let bytes = self.ask(command).ok()?;
        while bytes.len() < ANSWER as usize && Instant::now() < self.until {
            if let Some(status) = self.asked.lock().ok()?.child.as_mut()?.try_wait().ok()? {
                return status.success().then_some(bytes);
            }
            thread::sleep(Duration::from_millis(1));
        }
        None
    }

    /// Asked before the first byte is written, and kept until the last: the process waits for it, and then ends. None when the time is
    /// over, or for a second line.
    pub fn may_write(&self) -> Option<End> {
        (!self.decided.swap(true, Ordering::SeqCst)).then(|| End(self.tell.clone()))
    }
}

#[cfg(test)]
#[path = "../tests/unit/turn.rs"]
mod tests;
