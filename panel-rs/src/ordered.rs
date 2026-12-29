//! Join records to the activity log for the two views that use them. The log,
//! cached approvals, reports held for /report and activity timeline stay intact.
use std::collections::{HashMap, HashSet};
use std::ffi::OsString;
use std::sync::Arc;

use super::{Seen, orders::Orders};
use crate::agents::Worked;
use crate::bridge;
use crate::documents::Report;
use crate::events::Event;
use crate::files::{base_name, join};
use crate::json::{Json, Object, Value};
use crate::moments::Waiting;
use crate::raw::Raw;
use crate::text::path;
use crate::trouble::{Found, Notes, wrong};
use crate::values::dict;

fn text<'a>(item: &'a Value, key: &str) -> Option<&'a str> {
    item.get(key)?.text()
}

fn time(item: &Value, key: &str) -> Option<i64> {
    if let Value::Int(at) = item.get(key)? { Some(*at) } else { None }
}

impl Orders {
    /// Check only the original events for each order. Another turn after its
    /// recorded end can be the person's, even with the same session identifier.
    pub fn worked(&self, raw: &Raw) -> Raw {
        let mut copy = raw.clone();
        if self.rows.is_empty() {
            return copy;
        }
        let mut seen: HashMap<&str, Vec<&Event>> = HashMap::new();
        for event in raw.events.iter() {
            if let Some(session) = event.session() {
                seen.entry(session).or_default().push(event);
            }
        }
        let mut more = Vec::new();
        for order in &self.rows {
            let Some(session) = text(order, "session") else { continue };
            let end = time(order, "to");
            if let Some(events) = seen.get(session) {
                let Some(at) = end else { continue };
                let last = events
                    .iter()
                    .rev()
                    .copied()
                    .find(|e| e.at <= at && matches!(e.event, "turn started" | "turn finished" | "session finished"));
                if let Some(start) = last.filter(|e| e.event == "turn started") {
                    for event in ["turn finished", "session finished"] {
                        more.push(Arc::new(Event { event, at, ..start.clone() }));
                    }
                }
            } else if let Some(at) = time(order, "from").filter(|at| *at != 0) {
                let cli = match text(order, "cli") {
                    Some("claude") => "claude-code",
                    cli => cli.unwrap_or("unknown"),
                };
                let mut add = |event, at| {
                    more.push(Arc::new(Event {
                        event,
                        at,
                        feature: None,
                        agent: cli.into(),
                        worktree: None,
                        fields: vec![("session", session.into()), ("id", Value::Null)],
                    }))
                };
                if text(order, "continues").is_none() {
                    add("session started", at);
                }
                add("turn started", at);
                if text(order, "state") != Some("running") {
                    add("turn finished", end.filter(|end| *end != 0).unwrap_or(at));
                }
            }
        }
        if !more.is_empty() {
            let events = Arc::make_mut(&mut copy.events);
            events.extend(more);
            events.sort_by_key(|event| event.at);
        }
        copy
    }

    pub fn agents<'a>(&'a self, agents: &'a [Worked]) -> Vec<Agent<'a>> {
        agents.iter().map(|one| Agent(one, self)).collect()
    }

    pub fn link(self, reports: &mut [Report]) {
        if self.rows.is_empty() {
            return;
        }
        for report in reports {
            let id = report.order();
            let own = self.rows.iter().find(|row| text(row, "id") == id);
            let answered = id.is_some() && self.rows.iter().any(|row| text(row, "continues") == id);
            let same = own.and_then(|row| text(row, "report")) == Some(base_name(&report.path));
            report.link(same, answered, own.and_then(|row| text(row, "title")));
        }
    }
}

impl Seen {
    pub(super) fn check_approvals(&mut self, raw: &Raw, paths: &OsString) {
        // Even when every order record was lost, its ledger can still veto an approval.
        let Some(log) = raw.log.as_deref().filter(|_| raw.git == Some(true)) else { return };
        let ledger = join(log, "orders/.approvals");
        if matches!(path(&ledger).symlink_metadata(), Err(e) if e.kind() == std::io::ErrorKind::NotFound) {
            return;
        }
        let mut moved = HashMap::new();
        for row in self.orders.rows.iter().rev() {
            for item in row.get("moved").and_then(Value::list).unwrap_or_default() {
                if let Some(id) = text(item, "id") {
                    moved.insert(id, time(row, "to"));
                }
            }
        }
        let candidates: Vec<_> = raw
            .features
            .iter()
            .enumerate()
            .filter_map(|(index, item)| {
                if item.approval.is_none() && matches!(item.status.as_deref(), Some("pending" | "spec_ready")) {
                    return None;
                }
                Some((index, item, item.id.as_deref()?))
            })
            .collect();
        if candidates.is_empty() {
            return;
        }
        let ids: Vec<_> = candidates.iter().map(|&(_, item, id)| vec![item.worktree.as_str(), id]).collect();
        let checked = left(paths, log, &ids).unwrap_or_else(|error| {
            let mut notes = Notes::default();
            notes.add("orders", &ledger, error.why());
            self.problems.extend(notes.problems);
            vec![true; ids.len()]
        });
        let mut changed = HashSet::new();
        let mut waiting = Vec::new();
        for ((index, item, id), stale) in candidates.into_iter().zip(checked) {
            if !stale {
                continue;
            }
            changed.insert(item.key.as_str());
            if let Some(approval) = &mut Arc::make_mut(&mut self.features)[index].approval {
                approval.stale = true;
            }
            waiting.push(Waiting {
                kind: "moved".into(),
                feature: Some(item.key.clone()),
                title: item.title.clone().or_else(|| item.name.clone()).or_else(|| item.id.clone()),
                since: moved.get(id).copied().flatten(),
                source: Some("log".into()),
                branch: None,
                commit: None,
            });
        }
        self.told.waiting.retain(|one| one.kind != "approval" || !one.feature.as_deref().is_some_and(|id| changed.contains(id)));
        self.told.waiting.extend(waiting);
    }
}

// One result per candidate. An empty, truncated or malformed answer proves nothing.
fn left(paths: &OsString, log: &str, ids: &[Vec<&str>]) -> Found<Vec<bool>> {
    let mut command = bridge::reader(include_str!("order_ledger.py"), paths);
    command.arg(path(log).parent().unwrap());
    let reply = bridge::ask_with_input(command, "order approvals", 10, Some(ids.to_json().into_bytes()))?;
    if let Value::List(items) = reply
        && items.len() == ids.len()
    {
        return items
            .into_iter()
            .map(|item| match item {
                Value::Bool(stale) => Ok(stale),
                _ => wrong("invalid answer from the approval reader"),
            })
            .collect();
    }
    wrong("incomplete answer from the approval reader")
}

pub(super) struct Agent<'a>(&'a Worked, &'a Orders);

impl Json for Agent<'_> {
    fn write(&self, out: &mut String) {
        let Self(one, orders) = self;
        let rows = &orders.rows;
        let mut object = Object::new(out);
        one.put(&mut object);
        if !rows.is_empty() {
            let of = rows.iter().rev().filter(|row| text(row, "session") == Some(&one.session));
            let orders: Vec<_> = of
                .map(|row| {
                    let about =
                        dict!("order" => text(row, "id"), "title" => text(row, "title"), "feature" => text(row, "feature"));
                    Value::List(vec![time(row, "from").into(), about, time(row, "to").into()])
                })
                .collect();
            object.put("orders", &orders);
        }
        object.end();
    }
}
