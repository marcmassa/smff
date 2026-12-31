//! One line in the activity log for a session, a turn of it or a sub-agent of an agent CLI that starts or ends.
//!
//! It runs inside a session of the person, so it says nothing, whatever it is given, and always ends well and in time. Of the event
//! only its name, the type of the sub-agent and a short hash of each identifier are kept. The title of a sub-agent goes to a file apart.
use std::fs::File;
use std::io::{self, Read};
use std::os::fd::AsFd;
use std::panic;
use std::path::Path;
use std::sync::mpsc::{RecvTimeoutError, Sender, channel, sync_channel};
use std::thread;
use std::time::{Duration, Instant};

use base::chars::is_word;
use base::digest::sha256;
use base::json::{Value, parse_bytes};
use base::text::{path, utf8};
use kernel::{events, optional};

use crate::activity::Activity;
use crate::processes::Start;
use crate::titles;
use crate::turn::{self, Turn};

const NAMES: [(&str, &str); 8] = [
    ("SessionStart", "session started"),
    ("SessionEnd", "session finished"),
    ("SubagentStart", "agent started"),
    ("SubagentStop", "agent finished"),
    ("UserPromptSubmit", "turn started"),
    ("Stop", "turn finished"),
    ("StopFailure", "turn finished"),
    ("Interrupt", "turn finished"),
];
/// For the whole input: a CLI that keeps the stream open does not hold its session.
const INPUT: Duration = Duration::from_secs(1);
/// For all: the input, Git, the lock and the cutting of the log. `bootstrap.sh` counts its 2 seconds from before the launcher.
const WHOLE: Duration = Duration::from_millis(1400);
/// Bytes of an input. One without an end would fill the memory.
const LARGEST: usize = 64 << 20;
const PART: usize = 1 << 20;

pub fn run(args: &[String]) {
    let args = args.to_vec();
    let (tell, hear) = channel();
    let until = in_time(move |turn| {
        let Some(given) = arguments(&args) else { return };
        let root = path(&given.root);
        // Without the module nobody waits for the input.
        if optional::installed(&root, "insight") == Ok(true) {
            record(&root, &given.agent, turn, &tell);
        }
    });
    // A turn allows one write. Only what's left of the same deadline goes to the process.
    if let Ok(start) = hear.recv_timeout(until.saturating_duration_since(Instant::now()))
        && Instant::now() < until
    {
        turn::run(until, move |turn| {
            start.keep(turn);
        });
    }
}

/// A panic says nothing either.
fn in_time(work: impl FnOnce(&Turn) + Send + 'static) -> Instant {
    let until = Instant::now() + WHOLE;
    panic::set_hook(Box::new(|_| {}));
    turn::run(until, work);
    until
}

fn record(root: &Path, agent: &str, turn: &Turn, tell: &Sender<Start>) -> Option<()> {
    let given = parse_bytes(&input()?)?;
    if given.get("hook_event_name")?.text()? == "PostToolUse" {
        // Not an event of the log: it goes to no listener, so neither the log nor telemetry can have it.
        let mut title = titles::title(&given)?;
        let cli = crate::activity::agent(Some(agent));
        if cli != "claude-code" {
            let cli = Value::Text(cli);
            if !events::Kind::Word.holds(&cli) {
                return None;
            }
            title.push(("agent".into(), cli));
        }
        return titles::keep(root, title, turn).ok();
    }
    let (event, log) = line(&given)?;
    events::emit(root, event, None, Some(&log), &[&Activity { hook: Some((agent, tell)), turn }]);
    Some(())
}

struct Given {
    root: String,
    agent: String,
}

/// What `argparse` makes of them; None for the help, and for what it refuses.
fn arguments(args: &[String]) -> Option<Given> {
    let (mut given, mut hook) = (Given { root: ".".into(), agent: String::new() }, false);
    let mut args = args.iter();
    while let Some(arg) = args.next() {
        let (name, value) = arg.split_once('=').map_or((arg.as_str(), None), |(name, value)| (name, Some(value)));
        match option(name)? {
            "--hook-input" if value.is_none() => hook = true,
            name @ ("--root" | "--agent") => {
                let value = match value {
                    Some(value) => value,
                    None => args.next().filter(|value| is_value(value))?,
                };
                *(if name == "--root" { &mut given.root } else { &mut given.agent }) = value.into();
            }
            _ => return None,
        }
    }
    hook.then_some(given)
}

/// An option by its name or by the beginning of it, when no other begins so.
fn option(said: &str) -> Option<&'static str> {
    let all = ["--help", "--root", "--hook-input", "--agent"];
    let mut found = all.into_iter().filter(|name| said.len() > 2 && name.starts_with(said));
    found.next().filter(|_| found.next().is_none())
}

/// Whether what follows an option is its value, and not another option.
fn is_value(said: &str) -> bool {
    let name = said.split('=').next().unwrap_or(said);
    let number = || said[1..].bytes().all(|byte| byte.is_ascii_digit());
    !said.starts_with('-') || number() || said.contains(' ') && !said.starts_with("-h") && option(name).is_none()
}

/// What comes in the first second; None when it is too much or cannot be read.
fn input() -> Option<Vec<u8>> {
    let end = Instant::now() + INPUT;
    let mut stream = File::from(io::stdin().as_fd().try_clone_to_owned().ok()?);
    let (give, take) = sync_channel(4);
    // The last read can have no end. The thread goes with the process.
    thread::Builder::new()
        .spawn(move || {
            loop {
                let mut part = vec![0; PART];
                let read = stream.read(&mut part).map(|size| {
                    part.truncate(size);
                    part
                });
                match &read {
                    Err(error) if error.kind() == io::ErrorKind::Interrupted => continue,
                    // Who gave the stream can have made it one that does not wait.
                    Err(error) if error.kind() == io::ErrorKind::WouldBlock => {
                        thread::sleep(Duration::from_millis(5));
                        continue;
                    }
                    _ => {}
                }
                let last = !matches!(&read, Ok(part) if !part.is_empty());
                if give.send(read).is_err() || last {
                    return;
                }
            }
        })
        .ok()?;
    let mut all = Vec::new();
    loop {
        match take.recv_timeout(end.saturating_duration_since(Instant::now())) {
            Ok(Ok(part)) if part.is_empty() => return Some(all),
            Ok(Ok(part)) if all.len() + part.len() <= LARGEST => all.extend(part),
            Err(RecvTimeoutError::Timeout) => return Some(all),
            _ => return None,
        }
    }
}

/// The first 12 characters of its hash, which join the lines of the log and lead to no conversation.
pub fn short(given: &Value, name: &str) -> Option<Value> {
    let said = given.get(name)?.text().filter(|said| !said.is_empty())?;
    Some(Value::Text(sha256(utf8(said)?.as_bytes())[..12].into()))
}

/// The event and its own fields; None for what is not recorded.
fn line(given: &Value) -> Option<(&'static str, Vec<(String, Value)>)> {
    let said = given.get("hook_event_name")?.text()?;
    let (_, event) = NAMES.into_iter().find(|(name, _)| *name == said)?;
    if event == "session started" && given.get("source").and_then(Value::text) == Some("compact") {
        return None; // it goes on: it did not start
    }
    let mut log = vec![("session".into(), short(given, "session_id")?)];
    if event.starts_with("agent") {
        // Claude Code ends its own helpers, such as the suggestions, with an empty type.
        let kind = given.get("agent_type")?.text().filter(|kind| !kind.is_empty())?;
        log.push(("id".into(), short(given, "agent_id")?));
        log.push(("type".into(), Value::Text(plain(kind))));
    }
    Some((event, log))
}

/// `re.sub(r'[^\w.:+-]+', '-', kind)[:100]`.
fn plain(kind: &str) -> String {
    let mut found = String::new();
    let mut other = false;
    for one in kind.chars() {
        let kept = is_word(one) || ".:+-".contains(one);
        if kept || !other {
            found.push(if kept { one } else { '-' });
        }
        other = !kept;
    }
    found.chars().take(100).collect()
}

#[cfg(test)]
#[path = "../tests/unit/agent_events.rs"]
mod tests;
