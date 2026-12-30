//! One action from its beginning to its end, in a process apart that has the turn of its project: it goes on when the panel ends,
//! with its limits. If this process is killed the command goes on without them, and keeps the turn.
use std::fs::{File, OpenOptions};
use std::io::{BufRead, BufReader, Read, Write};
use std::os::fd::AsFd;
use std::os::unix::fs::FileExt;
use std::os::unix::process::CommandExt;
use std::process::{Child, Command, Stdio};
use std::thread;
use std::time::{Duration, Instant};

use base::process::ended;
use kernel::git_state::GIT_LOCATION;
use rustix::process::{Pid, Signal, kill_process_group, test_kill_process_group};

use crate::json::{Json, Value, parse_bytes};
use crate::output::{SHOWN, output, record, tail};
use crate::sync::within;
use crate::text::{path, visible};
use crate::trouble::{Found, words};
use crate::turns::{self, Turn, no};
use crate::values::{dict, set, text};

/// Bytes that what a command said can have on the disk while it runs.
const MOST: u64 = 8_000_000;
/// The `PATH` of the person, for the command. That of who follows it has no program of a project.
const GIVEN: &str = "SMFF_PANEL_PATH";
const CUT: &str = "[...]\n";
/// Seconds that a command has to leave things as they were, when its time is over.
pub(crate) const GRACE: f64 = 120.0;
/// For one that goes on by itself to say that it cannot.
const BEGINS: Duration = Duration::from_secs(3);
const STEP: Duration = Duration::from_millis(50);

/// Gives the turn and the order to a new process, and hears how it goes: `heard` when it began. None: nobody knows how it ended.
pub(crate) fn start(turn: Turn, order: &Value, mut heard: impl FnMut(Value)) -> Option<Value> {
    let mut command = crate::process::again("act").ok()?;
    // Its place for errors is the turn: no other process that starts now can get it.
    command.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::from(turn.file)).env("HARNESS_AGENT", "panel");
    command.envs(text(order, "tools").map(|tools| ("PATH", path(tools)))).envs(std::env::var_os("PATH").map(|all| (GIVEN, all)));
    let Ok(mut child) = base::process::start(&mut command) else { return Some(no("system")) };
    drop(command);
    let said = child.stdin.take().map(|mut input| input.write_all(order.to_json().as_bytes()));
    let mut last = None;
    for line in BufReader::new(child.stdout.take()?).split(b'\n').map_while(Result::ok) {
        let Some(row) = parse_bytes(&line) else { continue };
        if row.get("state").and_then(Value::text) == Some("running") { heard(row) } else { last = Some(row) }
    }
    let _ = child.wait();
    last.filter(|_| said.is_some())
}

/// The process of `start`. Half of an order, of a panel that was killed, runs nothing.
pub(crate) fn work() -> u8 {
    let _ = rustix::process::setsid(); // out of the terminal of the panel
    let begun = || -> Found<(File, Value)> {
        let turn = File::from(std::io::stderr().as_fd().try_clone_to_owned()?);
        let nothing = OpenOptions::new().write(true).open("/dev/null")?;
        rustix::stdio::dup2_stderr(&nothing).map_err(std::io::Error::from)?;
        let mut said = Vec::new();
        std::io::stdin().read_to_end(&mut said)?;
        Ok((turn, parse_bytes(&said).ok_or_else(|| std::io::Error::from(std::io::ErrorKind::InvalidData))?))
    };
    let Ok((turn, order)) = begun() else { return 2 };
    let tell = |row: &Value| drop(writeln!(std::io::stdout(), "{}", row.to_json())); // the panel can be gone
    tell(&run(&turn, &order, &tell));
    0
}

fn number(of: &Value, name: &str) -> f64 {
    match of.get(name) {
        Some(Value::Int(number)) => *number as f64,
        Some(Value::Float(number)) => *number,
        _ => 0.0,
    }
}

/// Leaves the end of an output that is too large. What is said in that instant is lost, where the mark is.
fn cut(output: &File) -> std::io::Result<()> {
    if output.metadata()?.len() > MOST {
        let mut end = tail(output, SHOWN)?.0;
        end.extend_from_slice(format!("\n{CUT}").as_bytes());
        output.write_all_at(&end, 0)?;
        output.set_len(end.len() as u64)?;
    }
    Ok(())
}

/// Whether the command passed its limit. Then its group is interrupted, so that it can leave things as they were, and killed if that
/// takes too long. This clock stops while the machine sleeps.
fn follow(child: &mut Child, output: &File, seconds: f64, grace: f64) -> std::io::Result<bool> {
    let group = Pid::from_child(child);
    // Once collected, the number of the group is only of those that it left.
    let is_over = |child: &mut Child, late: bool| {
        Ok::<_, std::io::Error>(if late {
            child.try_wait()?.is_some() && test_kill_process_group(group).is_err()
        } else {
            ended(child)?
        })
    };
    for (signal, seconds) in [(None, seconds), (Some(Signal::INT), grace), (Some(Signal::KILL), 5.0)] {
        if let Some(signal) = signal {
            let _ = kill_process_group(group, signal);
        }
        let until = Instant::now() + Duration::from_secs_f64(seconds.clamp(0.0, 100_000.0));
        while Instant::now() < until {
            let _ = cut(output); // a full disk stops the command, not this
            if is_over(child, signal.is_some())? {
                if signal.is_none() {
                    // Also after a good end: what it left at work is ended, before its number is of another.
                    let _ = kill_process_group(group, Signal::KILL);
                    child.wait()?;
                }
                return Ok(signal.is_some());
            }
            thread::sleep(STEP);
        }
    }
    Ok(true)
}

/// Runs it with all the environment of the panel, without what would take it to another project.
fn launched(turn: &File, order: &Value, writer: &File) -> std::io::Result<Child> {
    let is_alone = text(order, "log").is_some();
    let mut words = order.get("command").and_then(Value::list).unwrap_or_default().iter().filter_map(Value::text).map(path);
    let mut command = Command::new(words.next().unwrap_or_default());
    command.args(words).current_dir(path(text(order, "folder").unwrap_or_default())).process_group(0);
    for name in ["ROOT_DIR", "HARNESS_VERIFY_DIR"].iter().chain(&GIT_LOCATION) {
        command.env_remove(name);
    }
    command.env("PYTHONDONTWRITEBYTECODE", "1").env("HARNESS_AGENT", "panel");
    command.env_remove(GIVEN);
    command.envs(text(order, "path").map(Into::into).or_else(|| std::env::var_os(GIVEN)).map(|all| ("PATH", all)));
    // What the person wrote goes by a pipe: it is in no file, and one that does not read it has its limit too.
    let (reads, mut writes) = std::io::pipe()?;
    let given = text(order, "text").unwrap_or_default().to_string();
    thread::spawn(move || writes.write_all(given.as_bytes()));
    command.stdin(reads).stdout(writer.try_clone()?).stderr(writer.try_clone()?);
    // The command keeps the turn, whatever happens to this process.
    let _kept = if is_alone { None } else { Some(turn.try_clone()?) };
    if let Some(kept) = &_kept {
        rustix::io::fcntl_setfd(kept, rustix::io::FdFlags::empty())?;
    }
    command.spawn()
}

/// How it ended, once the turn is free and the log of the project has its line.
pub(crate) fn run(turn: &File, order: &Value, tell: &dyn Fn(&Value)) -> Value {
    let mut running = order.get("running").cloned().unwrap_or(Value::Null);
    let mut done = order.get("ended").and_then(Value::dict).unwrap_or_default().to_vec();
    let (what, log) = (text(&running, "what").unwrap_or_default().to_string(), text(order, "log"));
    let since = crate::clock::now();
    set(&mut running, "since", Value::Int(since));
    let Ok((output, writer)) = log.map_or_else(output, turns::log) else {
        return no(if log.is_some() { "log" } else { "system" });
    };
    // What cannot be said to the other panels does not begin.
    if turns::write(turn, &running, &done).is_err() {
        return no("system");
    }
    let (began, mut late, mut code, mut pid) = (Instant::now(), false, None, Value::Null);
    match launched(turn, order, &writer) {
        Err(error) => drop((&writer).write_all(words(&error).as_bytes())),
        Ok(mut child) => {
            pid = Value::Int(child.id().into());
            set(&mut running, "pid", pid.clone());
            let _ = turns::write(turn, &running, &done);
            tell(&dict!("state" => "running", "since" => since, "pid" => pid.clone(), "open" => running.get("open").cloned()));
            if log.is_some() {
                // It is long, and other things of the project can be done meanwhile.
                while began.elapsed() < BEGINS && matches!(ended(&child), Ok(false)) {
                    thread::sleep(STEP);
                }
                code = child.try_wait().map_or(None, |status| status.map_or(Some(0), |status| status.code()));
            } else {
                match follow(&mut child, &output, number(order, "seconds"), number(order, "grace")) {
                    Ok(was_late) => late = was_late,
                    Err(_) => return dict!("state" => "lost"),
                }
                code = child.try_wait().ok().flatten().and_then(|status| status.code());
            }
        }
    }
    let seconds = (began.elapsed().as_secs_f64() * 10.0).round() / 10.0;
    let state = if code == Some(0) {
        "pass"
    } else if late {
        "limit"
    } else {
        "fail"
    };
    let why = code.filter(|_| state == "fail").and_then(|code| order.get("whys")?.get(&code.to_string()).cloned());
    let (said, was_cut) = tail(&output, SHOWN).unwrap_or_default();
    turns::put(&mut done, &what, turns::moment());
    let is_written = turns::write(turn, &Value::Null, &done).is_ok();
    let _ = turn.unlock(); // for all that have it, as what the command left running
    if !is_written {
        return dict!("state" => "lost");
    }
    if order.get("logged") == Some(&Value::Bool(true)) {
        let row = running.clone();
        let _ = within("", 5, move || record(&row, if state == "pass" { "pass" } else { "fail" }, seconds));
    }
    let said = visible(&format!("{}{}", if was_cut { CUT } else { "" }, String::from_utf8_lossy(&said)), true);
    dict!("state" => state, "why" => why, "since" => since, "seconds" => Value::Float(seconds), "pid" => pid,
        "open" => running.get("open").cloned(), "output" => said)
}

#[cfg(test)]
#[path = "../tests/unit/supervise.rs"]
mod tests;
