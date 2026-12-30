//! The start of an order and what is known of it: the panel has the other end of a pipe, and when that closes, also because the panel
//! was killed, `order` ends all that it started.
use std::io::{BufRead, BufReader, Read, Write};
use std::os::unix::process::CommandExt;
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{RecvTimeoutError, channel};
use std::thread;
use std::time::{Duration, Instant};

use kernel::git_state::GIT_LOCATION;
use rustix::process::{Pid, Signal, kill_process_group};

use crate::json::{Json, Value, parse_bytes};
use crate::output::{SHOWN, output, record, tail};
use crate::text::{path, visible};
use crate::trouble::{Found, wrong};
use crate::values::{dict, set};

/// For the first answer; for an order to end when the panel closes; and the longest order, with its end.
const BEGINS: Duration = Duration::from_secs(90);
const CLOSES: Duration = Duration::from_secs(45);
const LONGEST: Duration = Duration::from_secs(24 * 3600 + 120);
const STEP: Duration = Duration::from_millis(50);
/// What `order` says when it is not what the person agreed to.
const CHANGED: [&str; 2] = ["this is not what was shown", "changed after it was checked"];

struct Follower(Child);
impl Drop for Follower {
    fn drop(&mut self) {
        let _ = kill_process_group(Pid::from_child(&self.0), Signal::KILL);
        let _ = self.0.wait();
    }
}

/// Tells once how it began, and comes back when it ended.
pub fn listen(mut command: Command, order: &Value, closing: impl Fn() -> bool, reply: impl FnOnce(Value)) {
    if closing() {
        return;
    }
    command.process_group(0).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null());
    let Ok(child) = base::process::start(&mut command) else { return };
    let mut follower = Follower(child);
    let (Some(mut input), Some(read)) = (follower.0.stdin.take(), follower.0.stdout.take()) else { return };
    if input.write_all(format!("{}\n", order.to_json()).as_bytes()).is_err() {
        return;
    }
    let (send, said) = channel();
    thread::spawn(move || BufReader::new(read).split(b'\n').map_while(Result::ok).all(|line| send.send(line).is_ok()));
    let (mut input, mut reply, mut until) = (Some(input), Some(reply), Instant::now() + BEGINS);
    while Instant::now() < until {
        if closing() && input.take().is_some() {
            until = until.min(Instant::now() + CLOSES);
        }
        match said.recv_timeout(STEP) {
            Ok(line) => {
                let (Some(said), Some(reply)) = (parse_bytes(&line), reply.take()) else { return };
                reply(said);
                if input.is_some() {
                    until = Instant::now() + LONGEST;
                }
            }
            Err(RecvTimeoutError::Timeout) => {}
            Err(RecvTimeoutError::Disconnected) => return,
        }
    }
}

/// The process of `listen`. It goes on when the panel is gone, so that the log of the project has the end of the order.
pub fn work() -> u8 {
    let mut line = Vec::new();
    // Nothing comes after the line: what is left of the input is the life of the panel.
    let _ = BufReader::new(std::io::stdin()).read_until(b'\n', &mut line);
    let Some(order) = parse_bytes(&line).filter(|_| line.ends_with(b"\n")) else { return 2 };
    let said = run(&order).unwrap_or_else(|_| Some(dict!("state" => "refused", "why" => "system")));
    said.iter().for_each(tell);
    0
}

fn tell(said: &Value) {
    let _ = writeln!(std::io::stdout(), "{}", said.to_json()); // the panel can be gone
}

/// How it ended, when that was not told before.
fn run(order: &Value) -> Found<Option<Value>> {
    let text = |name| order.get(name).and_then(Value::text);
    let mut words = order.get("command").and_then(Value::list).unwrap_or_default().iter().filter_map(Value::text);
    let Some(program) = words.next() else { return wrong("no program") };
    let is_stop = order.get("pins").is_some_and(|pins| pins.get("stop").is_some());
    let mut command = Command::new(path(program));
    command.args(words.map(path)).args(["--shown", "--json"]).current_dir("/").env("HARNESS_AGENT", "panel");
    for name in ["ROOT_DIR", "HARNESS_VERIFY_DIR"].iter().chain(&GIT_LOCATION) {
        command.env_remove(name);
    }
    let life = rustix::io::fcntl_dupfd_cloexec(std::io::stdin(), 3).map_err(std::io::Error::from)?;
    if !is_stop {
        use std::os::fd::AsRawFd;
        rustix::io::fcntl_setfd(&life, rustix::io::FdFlags::empty()).map_err(std::io::Error::from)?;
        command.arg(format!("--until-closed={}", life.as_raw_fd()));
    }
    let ((errors, writer), began) = (output()?, Instant::now());
    let mut child = command.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(writer).spawn()?;
    drop(life);
    let given = format!("{}\n{}", order.get("pins").unwrap_or(&Value::Null).to_json(), text("text").unwrap_or_default());
    let input = child.stdin.take();
    thread::spawn(move || input.map(|mut input| input.write_all(given.as_bytes())));
    let mut said = BufReader::new(child.stdout.take().ok_or_else(|| std::io::Error::from(std::io::ErrorKind::BrokenPipe))?);
    let (mut first, mut last) = (Vec::new(), Vec::new());
    said.read_until(b'\n', &mut first)?;
    let row = |state: &str, said: &[u8]| {
        dict!("state" => state, "seconds" => Value::Float((began.elapsed().as_secs_f64() * 10.0).round() / 10.0),
            "output" => visible(&String::from_utf8_lossy(said), true))
    };
    let is_told = !first.is_empty() && !is_stop;
    if is_told {
        tell(&row("pass", &first));
    }
    said.take(SHOWN * 40).read_to_end(&mut last)?;
    let (well, mut running) = (child.wait()?.success(), order.get("running").cloned().unwrap_or(Value::Null));
    let end = last.trim_ascii_end().rsplit(|byte| *byte == b'\n').next().filter(|last| !last.is_empty()).unwrap_or(&first);
    if let Some(feature) = parse_bytes(end).and_then(|said| said.get("feature").filter(|one| one.text().is_some()).cloned()) {
        set(&mut running, "feature", feature);
    }
    let state = if well { "pass" } else { "fail" };
    let mut end = row(state, &first);
    record(&running, state, began.elapsed().as_secs_f64().round());
    if !well {
        let errors = tail(&errors, SHOWN)?.0;
        let said = String::from_utf8_lossy(&errors);
        first.extend_from_slice(&errors);
        let is_other = CHANGED.iter().any(|why| said.contains(why));
        end = if is_other { dict!("state" => "refused", "why" => "changed") } else { row(state, &first) };
    }
    Ok((!is_told).then_some(end))
}

#[cfg(test)]
#[path = "../tests/unit/follower.rs"]
mod tests;
