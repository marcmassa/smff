//! Read a snapshot of actions. Only this process can know a command or its output.
use std::collections::HashMap;
use std::sync::{Arc, Mutex, OnceLock, Weak};
use std::time::Duration;

use look::workers::{Kind, Workers};

use super::Answers;
use crate::sync::locked;
use crate::values::{Said, text};

#[path = "act.rs"]
mod act;
#[path = "change.rs"]
mod change;
#[path = "create_made.rs"]
mod create_made;
#[path = "decide.rs"]
mod decide;
#[path = "orders_made.rs"]
mod orders_made;
#[path = "prepare.rs"]
mod prepare;
#[path = "queue.rs"]
mod queue;
use crate::json::{Json, Object, Value, parse, parse_bytes};
use crate::text::visible;
use crate::trouble::{Found, wrong};

const LIMIT: Duration = Duration::from_secs(2);

#[derive(Default)]
pub(super) struct Actions {
    peers: Workers,
    reading: Mutex<Weak<OnceLock<Snapshot>>>,
    queue: queue::Queue,
}

struct Local {
    summary: Value,
    command: Option<String>,
    output: Option<String>,
    job: Option<act::Ready>,
}

#[derive(Default)]
pub(super) struct Snapshot {
    rows: Vec<Value>,
    why: Option<&'static str>,
}

fn display(value: &mut Value) {
    match value {
        Value::Text(s) => *s = visible(s, false),
        Value::List(items) => items.iter_mut().for_each(display),
        Value::Dict(items) => {
            for (name, value) in items {
                *name = visible(name, false);
                display(value);
            }
        }
        _ => {}
    }
}

fn result(output: &str) -> Option<Value> {
    let line = output.trim_end_matches('\n').rsplit('\n').next()?;
    let mut value = parse(line)?;
    value.dict()?;
    display(&mut value);
    Some(value)
}

impl Snapshot {
    pub(super) fn put(&self, object: &mut Object) {
        object.put("actions", &self.rows);
        if let Some(why) = self.why {
            object.put("actions_why", why);
        }
    }
}

impl Actions {
    pub(super) fn stop(&self) {
        self.queue.stop();
        self.peers.stop();
    }

    fn scan(&self) -> Arc<OnceLock<Snapshot>> {
        let mut current = locked(&self.reading);
        // Each in-flight read owns its result. Start fresh as soon as
        // it completes, even if a slow caller is still building its reply.
        current.upgrade().filter(|scan| scan.get().is_none()).unwrap_or_else(|| {
            let fresh = Arc::new(OnceLock::new());
            *current = Arc::downgrade(&fresh);
            fresh
        })
    }

    pub(super) fn told(&self) -> Snapshot {
        let shared = self.scan();
        let mut snapshot = Snapshot::default();
        let mut positions = HashMap::new();
        let book = locked(&self.queue.book);
        for one in &book.rows {
            if let Some(id) = text(&one.summary, "id") {
                positions.insert(id.to_string(), snapshot.rows.len());
                snapshot.rows.push(one.summary.clone());
            }
        }
        drop(book);
        let peers = shared.get_or_init(|| self.read_turns(crate::process::again("turns")));
        snapshot.why = peers.why;
        for row in &peers.rows {
            let Some(id) = text(row, "id") else { continue };
            if let Some(&index) = positions.get(id) {
                if !matches!(text(&snapshot.rows[index], "state"), Some("running" | "waiting"))
                    || text(&snapshot.rows[index], "state") == Some("running")
                        && snapshot.rows[index].get("pid") == Some(&Value::Null)
                {
                    snapshot.rows[index] = row.clone();
                }
            } else {
                positions.insert(id.to_string(), snapshot.rows.len());
                snapshot.rows.push(row.clone());
            }
        }
        snapshot
    }

    fn read_turns(&self, command: std::io::Result<std::process::Command>) -> Snapshot {
        let mut snapshot = Snapshot::default();
        let mut complete = false;
        let done = command.map_err(|_| "system").and_then(|command| {
            self.peers.run(Kind::Folder, command, LIMIT, |line| {
                let Some(row) = parse_bytes(line) else { return Err(std::io::ErrorKind::InvalidData.into()) };
                if text(&row, "id").is_some() {
                    snapshot.rows.push(row);
                } else {
                    complete = row.dict().is_some_and(<[_]>::is_empty);
                }
                Ok(())
            })
        });
        snapshot.why = match done {
            Ok(true) if complete => None,
            Ok(false) => Some("silent"),
            Err(why) => Some(why),
            _ => Some("incomplete"),
        };
        snapshot
    }

    pub(super) fn one(&self, id: Option<&str>) -> Found<Option<String>> {
        let Some(id) = id else { return Ok(None) };
        let snapshot = self.told();
        let Some(Value::Dict(mut fields)) = snapshot.rows.into_iter().find(|row| text(row, "id") == Some(id)) else {
            return match snapshot.why {
                Some(why) => wrong(why),
                None => Ok(None),
            };
        };
        let book = locked(&self.queue.book);
        let local = book.rows.iter().find(|one| text(&one.summary, "id") == Some(id));
        let command = local.and_then(|one| one.command.clone());
        let output = local.and_then(|one| one.output.clone());
        let last = output.as_deref().and_then(result);
        fields.push(("command".into(), command.as_deref().said()));
        fields.push(("output".into(), output.map(Value::Text).unwrap_or(Value::Null)));
        fields.push(("result".into(), last.unwrap_or(Value::Null)));
        Ok(Some(Value::Dict(fields).to_json()))
    }
}

#[cfg(all(test, unix))]
#[path = "../tests/unit/actions.rs"]
mod tests;
