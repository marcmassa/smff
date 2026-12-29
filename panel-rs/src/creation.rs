//! Creation steps and the destinations that this panel has offered.
use crate::sync::locked;
use crate::trouble::Found;
use std::collections::HashMap;
use std::io;
use std::process::Command;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use super::Answers;
use crate::inspection::{Kind, Workers};
use crate::json::{Json, Value, parse_bytes};
use crate::values::dict;

#[derive(Default)]
pub(super) struct Creation {
    places: Workers,
    seen: Mutex<std::collections::VecDeque<(String, Value)>>,
    whole: Mutex<()>,
    state: Mutex<State>,
}

impl Answers {
    pub(super) fn creations(&self, project: Option<&str>) -> Found<String> {
        let mut roots = self.projects.roots()?;
        roots.retain(|root| project.is_none_or(|one| one == root));
        let list = crate::list::load()?;
        let name = crate::files::word(list.as_ref().and_then(|l| l.get("name")), 200);
        let rows = self.creation.steps(&roots, project.is_some(), |root, workers, limit| {
            let mut command =
                crate::look::helper(concat!(include_str!("look.py"), include_str!("step.py"))).map_err(|_| "system")?;
            command.arg(crate::text::path(root));
            read_step(workers, command, limit)
        });
        Ok(dict!("projects" => rows, "programs" => crate::hooks::CLIS.to_vec(), "name" => name.as_deref()).to_json())
    }
}

impl Creation {
    pub(super) fn stop(&self) {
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

    pub(super) fn place(&self, folder: Option<&str>, home: Option<&str>) -> String {
        let command = crate::look::helper(concat!(include_str!("look.py"), include_str!("place.py"))).map(|mut command| {
            // Only the system df, never a program from the requested tree.
            command
                .env("PATH", "/bin:/usr/bin")
                .arg(folder.unwrap_or_default().to_json())
                .arg(crate::text::path(home.unwrap_or_default()));
            command
        });
        let said = self.destination(command, Kind::Creation.limit());
        if said.get("why") == Some(&Value::Null)
            && let Some(folder) = said.get("folder").and_then(Value::text)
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

    pub(super) fn offered(&self, folder: &str) -> Value {
        let seen = locked(&self.seen);
        let rows = seen.iter().filter(|(name, _)| name == folder).cloned().collect();
        Value::Dict(rows)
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
mod tests {
    use super::*;
    use std::time::Duration;

    #[test]
    #[cfg(unix)]
    fn a_timed_out_destination_cannot_look_free() {
        let creation = Creation::default();
        let mut sleep = Command::new("/bin/sleep");
        sleep.arg("30");
        let answer = creation.destination(Ok(sleep), Duration::from_millis(50));
        assert_eq!(answer.get("why"), Some(&"silent".into()));
        assert_eq!(answer.get("folder"), Some(&Value::Null));
        assert_eq!(Kind::Creation.limit(), Duration::from_secs(10));
    }
    #[test]
    fn only_a_silent_folder_waits_before_the_next_fleet_read() {
        let creation = Creation::default();
        let roots = vec!["/dead".to_string(), "/alive".to_string()];
        let read = |root: &str, _: &Workers, _: Duration| {
            if root == "/dead" { Err("silent") } else { Ok(dict!("root" => root)) }
        };
        let rows = creation.steps(&roots, false, read);
        assert_eq!(rows[0].get("why"), Some(&"silent".into()));
        assert_eq!(rows[0].get("can").unwrap().list().unwrap().len(), 0);
        let rows = creation.steps(&roots, false, |root, _, _| {
            assert_eq!(root, "/alive");
            Err("stuck")
        });
        assert_eq!(rows[0].get("why"), Some(&"stuck".into()));
        assert_eq!(rows[1].get("why"), Some(&"silent".into()));
        let ok = |root: &str, _: &Workers, _: Duration| Ok(dict!("root" => root));
        creation.steps(&roots[..1], true, ok);
        assert_eq!(creation.steps(&roots, false, ok)[0].get("root"), Some(&"/dead".into()));
    }
    #[test]
    #[cfg(unix)]
    fn a_stalled_process_does_not_hold_a_direct_read_or_discard_its_sibling() {
        let creation = Creation::default();
        let roots = vec!["dead".to_string(), "ok".to_string()];
        let (send, receive) = std::sync::mpsc::channel();
        std::thread::scope(|scope| {
            let slow = scope.spawn(|| {
                creation.steps(&roots, false, |root, workers, _| {
                    if root == "dead" {
                        send.send(()).unwrap();
                        let mut sleep = Command::new("/bin/sleep");
                        sleep.arg("30");
                        read_step(workers, sleep, Duration::from_millis(500))
                    } else {
                        Ok(dict!("root" => root))
                    }
                })
            });
            receive.recv_timeout(Duration::from_secs(2)).unwrap();
            let quick = creation.steps(&roots[1..], true, |root, _, _| Ok(dict!("root" => root)));
            assert!(!slow.is_finished());
            let mut rows = slow.join().unwrap();
            assert_eq!(rows.pop().unwrap(), quick[0]);
            assert_eq!(rows[0].get("why"), Some(&"silent".into()));
        });
    }

    #[test]
    fn fleet_runs_eight_at_once() {
        use std::sync::Condvar;
        let gate = (Mutex::new((0usize, 0usize)), Condvar::new());
        let roots: Vec<_> = (0..15).map(|i| i.to_string()).collect();
        let creation = Creation::default();
        let until = Instant::now() + Duration::from_millis(300);
        creation.steps(&roots, false, |root, _, _| {
            let mut active = locked(&gate.0);
            active.0 += 1;
            active.1 = active.1.max(active.0);
            let delay = until.saturating_duration_since(Instant::now());
            let (mut active, _) = gate.1.wait_timeout_while(active, delay, |_| true).unwrap();
            active.0 -= 1;
            Ok(dict!("root"=>root))
        });
        assert_eq!(locked(&gate.0).1, 8);
    }

    #[cfg(unix)]
    fn full_pipe(extra: &str) -> Command {
        // Stream 1024 complete 64 KiB lines without allocating the whole
        // response in either process. A byte past EOF must discard the row.
        let mut command = Command::new(env!("PANEL_PYTHON"));
        command.args([
            "-IBS",
            "-c",
            r#"
import itertools, sys
line = b'{}' + b' ' * 65533 + b'\n'
sys.stdout.buffer.writelines(itertools.repeat(line, 1024))
sys.stdout.buffer.write(sys.argv[1].encode())
"#,
            extra,
        ]);
        command
    }

    #[test]
    #[cfg(unix)]
    fn each_project_has_its_own_64_mib() {
        let workers = Workers::default();
        for _ in 0..2 {
            let result = read_step(&workers, full_pipe(""), Kind::Creation.limit());
            assert_eq!(result, Ok(Value::Dict(vec![])));
        }
    }

    #[test]
    #[cfg(unix)]
    fn no_partial_step_survives_a_size_failure() {
        let workers = Workers::default();
        assert_eq!(read_step(&workers, full_pipe("x"), Kind::Creation.limit()), Err("incomplete"));
    }
}
