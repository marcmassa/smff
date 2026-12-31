//! Join records to the activity log for the two views that use them. The log,
//! cached approvals, reports held for /report and activity timeline stay intact.
use std::collections::{HashMap, HashSet};
use std::ffi::OsString;
use std::sync::Arc;

use super::Seen;
use crate::agents::Worked;
use crate::documents::Report;
use crate::events::Event;
use crate::files::{base_name, join};
use crate::given::Given;
use crate::json::{Json, Object, Value};
use crate::moments::Waiting;
use crate::raw::Raw;
use crate::text::path;
use crate::trouble::Notes;
use crate::values::{Said, dict, text};
use desk::orders::{Orders, left};

pub(super) fn time(item: &Value, key: &str) -> Option<i64> {
    if let Value::Int(at) = item.get(key)? { Some(*at) } else { None }
}

fn session_key(order: &Value) -> Option<(&str, &str)> {
    let cli = match text(order, "cli") {
        Some("claude") => "claude-code",
        other => other.unwrap_or("unknown"),
    };
    Some((cli, text(order, "session")?))
}

/// Check only the original events for each order. Another turn after its
/// recorded end can be the person's, even with the same session identifier.
pub(super) fn worked(orders: &Orders, raw: &Raw) -> Raw {
    let mut copy = raw.clone();
    if orders.rows.is_empty() {
        return copy;
    }
    let mut seen: HashMap<_, Vec<&Event>> = HashMap::new();
    for event in raw.events.iter() {
        if let Some(session) = event.session_key() {
            seen.entry(session).or_default().push(event);
        }
    }
    let mut more = Vec::new();
    for order in &orders.rows {
        let Some((cli, session)) = session_key(order) else { continue };
        let end = time(order, "to");
        if let Some(events) = seen.get(&(cli, session)) {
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
            let mut add = |event, at| {
                more.push(Arc::new(Event {
                    event,
                    at,
                    feature: None,
                    agent: cli.into(),
                    worktree: None,
                    fields: vec![("session", session.said()), ("id", Value::Null)],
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

pub(super) fn agents<'a>(orders: &'a Orders, agents: &'a [Worked], given: &'a [Given]) -> Vec<Agent<'a>> {
    agents.iter().enumerate().map(|(place, one)| Agent(one, orders, given.get(place))).collect()
}

pub(super) fn link(orders: &Orders, reports: &mut [Report]) {
    if orders.rows.is_empty() {
        return;
    }
    for report in reports {
        let id = report.order();
        let own = orders.rows.iter().find(|row| text(row, "id") == id);
        let answered = id.is_some() && orders.rows.iter().any(|row| text(row, "continues") == id);
        let same = own.and_then(|row| text(row, "report")) == Some(base_name(&report.path));
        report.link(same, answered, own.and_then(|row| text(row, "title")));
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
                feature: Some(item.key.clone()),
                title: item.title.clone().or_else(|| item.name.clone()).or_else(|| item.id.clone()),
                source: Some("log".into()),
                ..Waiting::new("moved", moved.get(id).copied().flatten())
            });
        }
        self.told.waiting.retain(|one| one.kind != "approval" || !one.feature.as_deref().is_some_and(|id| changed.contains(id)));
        self.told.waiting.extend(waiting);
    }
}

pub(super) struct Agent<'a>(&'a Worked, &'a Orders, Option<&'a Given>);

impl Json for Agent<'_> {
    fn write(&self, out: &mut String) {
        let Self(one, orders, given) = self;
        let rows = &orders.rows;
        let mut object = Object::new(out);
        one.put(&mut object);
        if one.is_agent() {
            given.unwrap_or(&Given::default()).put(&mut object);
        }
        if !rows.is_empty() {
            let key = (one.cli.as_str(), one.session.as_str());
            let of = rows.iter().rev().filter(|row| session_key(row) == Some(key));
            let orders: Vec<_> = of
                .map(|row| {
                    let about =
                        dict!("order" => text(row, "id"), "title" => text(row, "title"), "feature" => text(row, "feature"));
                    Value::List(vec![time(row, "from").said(), about, time(row, "to").said()])
                })
                .collect();
            object.put("orders", &orders);
        }
        object.end();
    }
}

#[cfg(test)]
#[path = "../tests/unit/ordered.rs"]
mod tests;
