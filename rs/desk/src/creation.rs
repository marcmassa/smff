//! Creation steps and the destinations that this panel has offered.
use std::collections::HashMap;
use std::ffi::OsString;
use std::io;
use std::process::Command;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use look::workers::{Kind, Workers};

use crate::json::{Json, Value, parse_bytes};
use crate::sync::locked;
use crate::values::{Said, dict, set, text};

/// `create` of this same program, which looks and changes nothing.
fn create(paths: &OsString, words: String) -> io::Result<Command> {
    let mut command = Command::new(std::env::current_exe()?);
    command.current_dir("/").env("PATH", paths).args(["create", &format!("--root={}", crate::checkout::folder()), &words]);
    Ok(command)
}

/// What the person can do now in a creation, besides what every project lets.
fn can(said: &Value) -> Vec<&'static str> {
    let is = |name: &str| said.get(name).is_some_and(Value::is_true);
    let (step, clean) = (text(said, "step").unwrap_or("own"), !is("strange"));
    let all = [
        ("create-own", !matches!(step, "own" | "done" | "ended")),
        ("create-agree", step == "agree" && clean && !is("signed")),
        ("create-finish", step == "finish" && clean),
        ("order", is("order")),
        ("order-more", is("order") || is("change")),
    ];
    all.into_iter().filter(|(_, can)| *can).map(|(name, _)| name).collect()
}

#[derive(Default)]
pub struct Creation {
    places: Workers,
    seen: Mutex<std::collections::VecDeque<(String, Value)>>,
    whole: Mutex<()>,
    state: Mutex<State>,
}

impl Creation {
    /// How the creation of each project goes. `single`: the person asks for this one alone.
    /// `paths`: where Git is looked for, out of every project.
    pub fn read(&self, roots: &[String], single: bool, paths: &OsString) -> Vec<Value> {
        self.steps(roots, single, |root, workers, limit| {
            let command = create(paths, format!("--step={root}")).map_err(|_| "system")?;
            let mut said = read_step(workers, command, limit)?;
            if text(&said, "root") != Some(root) {
                return Err("system"); // it is a link now
            }
            let can = can(&said);
            set(&mut said, "can", can.said());
            Ok(said)
        })
    }

    pub fn stop(&self) {
        let readers = {
            let mut state = locked(&self.state);
            state.closed = true;
            std::mem::take(&mut state.readers)
        };
        let until = Instant::now() + Duration::from_secs(1);
        for workers in readers.values() {
            workers.cancel();
        }
        self.places.cancel();
        self.places.wait_until(until);
        for workers in readers.values() {
            workers.wait_until(until);
        }
    }

    /// Whether a new project can go to a folder. One that can is `offered`.
    pub fn place(&self, folder: Option<&str>) -> String {
        let said = self.look(folder.unwrap_or_default());
        if said.get("why") == Some(&Value::Null)
            && let Some(folder) = text(&said, "folder")
        {
            let mut seen = locked(&self.seen);
            seen.retain(|(old, _)| old != folder);
            seen.push_back((folder.to_owned(), said.get("warn").cloned().unwrap_or(Value::Null)));
            if seen.len() > 1000 {
                seen.pop_front();
            }
        }
        said.to_json()
    }

    /// What is said of it now. Only the `df` of the system is asked.
    pub fn look(&self, folder: &str) -> Value {
        self.destination(create(&"/bin:/usr/bin".into(), format!("--look={folder}")), Kind::Creation.limit())
    }

    /// The warning with which the person saw a folder that was free.
    pub fn offered(&self, folder: &str) -> Option<Value> {
        locked(&self.seen).iter().find(|(name, _)| name == folder).map(|(_, warn)| warn.clone())
    }

    fn destination(&self, command: io::Result<Command>, limit: Duration) -> Value {
        let mut answer = None;
        let done = command.map_err(|_| "system").and_then(|cmd| {
            self.places.run(Kind::Creation, cmd, limit, |line| {
                answer = parse_bytes(line);
                Ok(())
            })
        });
        let why = match (done, answer) {
            (Ok(true), Some(row)) => return row,
            (Ok(false), _) => "silent",
            (Err("stuck"), _) => "stuck",
            _ => "system",
        };
        dict!("folder" => Value::Null, "why" => why, "warn" => Value::Null, "left" => Value::List(vec![]))
    }
}

#[derive(Default)]
struct State {
    readers: HashMap<String, Arc<Workers>>,
    silent: HashMap<String, Instant>,
    closed: bool,
}

const RETRY: Duration = Duration::from_secs(60);

fn unknown(root: &str, why: &str) -> Value {
    dict!("root" => root, "why" => why, "step" => Value::Null, "left" => Value::Null,
        "faults" => Value::Null, "strange" => Value::Null, "page" => Value::Null, "digest" => Value::Null,
        "hidden" => Value::Null, "signed" => Value::Null, "old" => Value::Null, "order" => Value::Null,
        "change" => Value::Null, "own" => Value::Null, "mend" => Value::Null, "commit" => Value::Null,
        "clis" => Value::Null, "can" => Value::List(vec![]))
}

fn read_step(workers: &Workers, command: Command, limit: Duration) -> Result<Value, &'static str> {
    let mut row = None;
    let done = workers.run(Kind::Creation, command, limit, |line| {
        row = parse_bytes(line);
        Ok(())
    })?;
    if !done {
        return Err("silent");
    }
    row.ok_or("system")
}

impl Creation {
    // Only whole-list requests wait for each other. A direct lookup can
    // retry an individual missed disk while a fleet read is in progress.
    fn steps(
        &self,
        roots: &[String],
        single: bool,
        ask: impl Fn(&str, &Workers, Duration) -> Result<Value, &'static str> + Sync,
    ) -> Vec<Value> {
        let _whole = (!single).then(|| locked(&self.whole));
        let now = Instant::now();
        let mut state = locked(&self.state);
        state.silent.retain(|_, until| *until > now);
        state.readers.retain(|_, worker| Arc::strong_count(worker) > 1 || worker.stuck());
        let (ready, late): (Vec<_>, Vec<_>) = roots.iter().partition(|root| {
            single || !state.silent.contains_key(*root) && !state.readers.get(*root).is_some_and(|w| w.stuck())
        });
        drop(state);
        let until = now + Kind::Creation.limit();
        let jobs = Mutex::new(ready.iter().enumerate());
        let rows = Mutex::new(vec![None; ready.len()]);
        std::thread::scope(|scope| {
            for _ in 0..ready.len().min(8) {
                scope.spawn(|| {
                    loop {
                        let Some((index, &root)) = locked(&jobs).next() else { break };
                        let worker = {
                            let mut state = locked(&self.state);
                            if state.closed {
                                break;
                            }
                            Arc::clone(state.readers.entry(root.clone()).or_default())
                        };
                        let remaining = until.saturating_duration_since(Instant::now());
                        if remaining.is_zero() {
                            break;
                        }
                        let row = ask(root, &worker, remaining);
                        let mut state = locked(&self.state);
                        match row {
                            Err("stuck" | "closing") => {}
                            Err("silent") => {
                                state.silent.insert(root.clone(), Instant::now() + RETRY);
                            }
                            _ => {
                                state.silent.remove(root);
                            }
                        }
                        locked(&rows)[index] = Some(row.unwrap_or_else(|why| unknown(root, why)));
                    }
                });
            }
        });
        let mut rows = locked(&rows);
        ready
            .into_iter()
            .enumerate()
            .map(|(i, root)| rows[i].take().unwrap_or_else(|| unknown(root, "stuck")))
            .filter(|row| row.get("never") != Some(&Value::Bool(true)))
            .chain(late.into_iter().map(|root| unknown(root, "silent")))
            .collect()
    }
}

#[cfg(test)]
#[path = "../tests/unit/creation.rs"]
mod tests;
