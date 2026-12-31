//! What was at work in a project in one day: its sessions and its sub-agents. A session works only while one of its turns is
//! open: `working` is None when its turns are not recorded.
use std::collections::{HashMap, HashSet};
use std::sync::Arc;

use crate::agents::{Agents, Kind, Sessions, Worked};
use crate::clock::{begins, day_of};
use crate::events::Event;
use crate::named::Named;
use crate::raw::Raw;
use crate::record::record;

#[path = "role.rs"]
mod role;

/// Days that a chart shows, up to today.
pub const DAYS: i64 = 14;

/// The place in the log of each event that hands out again what an agent had just taken: the agent asks for its brief.
pub fn twice(raw: &Raw) -> HashSet<usize> {
    let (mut agents, named) = (Agents::default(), Named::new(&raw.features));
    raw.events.iter().enumerate().for_each(|(number, event)| agents.take(event, number, &named));
    agents.twice.into_values().collect()
}

/// Every sub-agent and session that the log holds, up to now.
pub fn worked(raw: &Raw, now: i64) -> Vec<Worked> {
    let told: Vec<&Arc<Event>> = raw.events.iter().filter(|event| event.at <= now).collect();
    let (mut agents, mut sessions, named) = (Agents::default(), Sessions::default(), Named::new(&raw.features));
    sessions.inner = told
        .iter()
        .filter(|event| event.event == "agent started")
        .filter_map(|event| Some((event.agent.as_str(), event.text("id")?)))
        .collect();
    for (number, event) in told.into_iter().enumerate() {
        agents.take(event, number, &named);
        sessions.take(event);
    }
    let pending: HashSet<_> =
        raw.features.iter().filter(|item| item.status.as_deref() == Some("pending")).map(|item| &item.key).collect();
    let mut found = agents.all;
    for one in &mut found {
        if let Kind::Agent { task, r#type: Some(role), .. } = &mut one.kind
            && task.work.is_none()
        {
            task.work = role::infer(role)
                .filter(|work| *work != "spec" || task.feature.as_ref().is_some_and(|key| pending.contains(key)));
        }
        let working = one.span.goes_on(now);
        (one.working, one.last) = (Some(working), if working { now } else { one.span.to.unwrap_or(now) });
    }
    for mut one in sessions.all {
        let ended = one.span.to;
        if let Kind::Session { turns: Some(turns), .. } = &mut one.kind {
            let open = turns.last_mut().is_some_and(|turn| turn.goes_on(now));
            one.working = Some(open && ended.is_none());
            one.last = turns.iter().filter_map(|turn| turn.to).fold(one.last, i64::max);
        }
        one.last = ended.unwrap_or(if one.working == Some(true) { now } else { one.last });
        found.push(one);
    }
    found
}

/// Those that were at work between two times, from the first to start.
fn within(all: Vec<Worked>, from: i64, to: i64) -> Vec<Worked> {
    let mut found: Vec<Worked> = all.into_iter().filter(|one| one.span.from < to && one.last >= from).collect();
    found.sort_by_key(|one| (one.span.from, one.is_agent()));
    found
}

/// What was at work in a day, today by default.
pub fn swarm(raw: &Raw, day: Option<i64>, now: i64) -> Vec<Worked> {
    let day = day.unwrap_or_else(|| day_of(now));
    within(worked(raw, now), begins(day), begins(day + 1))
}

/// Gives each one a `home`: the project of the feature that a record joins to it, when only one has it and the features of its
/// own could be read; else the one whose log has it. Of two folders of one repository, which share a log, only the first keeps
/// what it tells. `given` has what is of each project, in the same order.
pub fn settle(raws: &[(&str, &Raw)], given: &mut [Vec<Worked>]) {
    let (mut logs, mut owners): (HashSet<&str>, HashMap<&str, HashSet<&str>>) = Default::default();
    for ((root, raw), all) in raws.iter().zip(&mut *given) {
        if let Some(log) = &raw.log
            && !logs.insert(log)
            && raw.git == Some(true)
        {
            all.clear(); // without a history of its own, a project has only its own lines
        }
        raw.features.iter().for_each(|item| {
            owners.entry(&item.key).or_default().insert(root);
        });
    }
    for ((root, raw), all) in raws.iter().zip(given) {
        let unread = raw.has_problem("features");
        for one in all {
            let there = one.feature().and_then(|feature| owners.get(feature)).filter(|there| there.len() == 1 && !unread);
            one.home = Some(there.and_then(|there| there.iter().next()).unwrap_or(root).to_string());
        }
    }
}

record! {
    /// What the log of a project tells of a day, and how many of that home were at work in each of the last days, or None
    /// before its log had any.
    Daily { agents: Vec<Worked>, days: Vec<Option<usize>> }
}

/// The days of the projects, in their order.
pub fn daily(raws: &[(&str, &Raw)], day: Option<i64>, now: i64) -> Vec<Daily> {
    let mut told: Vec<Vec<Worked>> = raws.iter().map(|(_, raw)| worked(raw, now)).collect();
    settle(raws, &mut told);
    let today = day_of(now);
    let edges: Vec<(i64, i64)> = (today - DAYS + 1..=today).map(|day| (begins(day), begins(day + 1))).collect();
    let mut found: Vec<Daily> = raws
        .iter()
        .map(|(_, raw)| {
            let first = raw.events.iter().find(|event| event.session().is_some()).map_or(i64::MAX, |event| event.at);
            Daily { agents: Vec::new(), days: edges.iter().map(|(_, ends)| (first < *ends).then_some(0)).collect() }
        })
        .collect();
    let places: HashMap<&str, usize> = raws.iter().enumerate().map(|(place, (root, _))| (*root, place)).collect();
    for one in told.iter().flatten() {
        let Some(&home) = one.home.as_deref().and_then(|home| places.get(home)) else { continue };
        for (count, (begins, ends)) in found[home].days.iter_mut().zip(&edges) {
            if one.span.from < *ends && one.last >= *begins {
                *count = Some(count.unwrap_or(0) + 1);
            }
        }
    }
    let day = day.unwrap_or(today);
    for (one, all) in found.iter_mut().zip(told) {
        one.agents = within(all, begins(day), begins(day + 1));
    }
    found
}
