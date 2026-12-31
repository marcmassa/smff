//! What happened in a project, and how it is in the first view.
use std::collections::{HashMap, HashSet};

use crate::clock::{DAY, day_of};
use crate::events::Event;
use crate::history::Merge;
use crate::json::{Json, Object, Value};
use crate::model::{Closing, Model, STAGES};
use crate::patterns::is_fix;
use crate::raw::{Approval, Opened, Raw, Verified};
use crate::record::record;
use crate::refs::Id;
use crate::swarm::{DAYS, swarm};

/// A merge into the main line. `kind`: `fix`, `amendment` of a closed feature, `feature` or `other`; `closes`: whether it closes
/// a feature; `deduced`: others could be the one that does.
pub struct Merged<'a> {
    pub merge: &'a Merge,
    pub kind: &'static str,
    pub closes: bool,
    pub deduced: bool,
}

/// The merges, from the oldest.
pub fn merged<'a>(model: &Model<'a>) -> Vec<Merged<'a>> {
    let (mut done, mut found): (HashSet<&str>, Vec<Merged>) = (HashSet::new(), Vec::new());
    for (place, merge) in model.raw.merges.iter().enumerate().rev() {
        let fix = is_fix(merge.branch.as_deref());
        let names = if fix { &[][..] } else { &merge.names[..] };
        let mine: Vec<(&str, Closing)> =
            names.iter().map(|key| (&**key, model.closings.get(&**key).copied().unwrap_or_default())).collect();
        let before = |one: &Closing| one.merge.is_none() && one.closed.is_some_and(|closed| closed < merge.at.unwrap_or(0));
        let again = mine.iter().filter(|(key, one)| done.contains(key) || before(one)).count();
        let kind = match (fix, mine.len()) {
            (true, _) => "fix",
            (_, 0) => "other",
            (_, all) if all == again => "amendment",
            _ => "feature",
        };
        let closed: Vec<&str> = mine.iter().filter(|(_, one)| one.merge == Some(place)).map(|(key, _)| *key).collect();
        found.push(Merged { merge, kind, closes: !closed.is_empty(), deduced: mine.iter().any(|(_, one)| one.deduced) });
        done.extend(closed);
    }
    found
}

/// Something that happened.
pub enum Line<'a> {
    Merge(Merged<'a>),
    Verification(&'a Verified, &'a [String]),
    /// What the log says, of the feature of this key.
    Told(&'a Event, Option<String>),
    /// An approval that the log does not have.
    Approval(&'a Approval, &'a str),
}

impl Line<'_> {
    fn at(&self) -> Option<i64> {
        match self {
            Line::Merge(one) => one.merge.at,
            Line::Verification(one, _) => one.to,
            Line::Told(event, _) => Some(event.at),
            Line::Approval(approval, _) => approval.at,
        }
    }
}

impl Json for Line<'_> {
    fn write(&self, out: &mut String) {
        let mut object = Object::new(out);
        match self {
            Line::Merge(Merged { merge, kind, closes, deduced }) => {
                object.put("event", "merge").put("at", &merge.at).put("kind", *kind).put("features", &merge.names);
                object.put("commit", &merge.commit).put("text", first_line(&merge.text)).put("branch", &merge.branch);
                object.put("closes", closes);
                if *deduced {
                    object.put("source", "deduced");
                }
                if let Some(first) = merge.first.filter(|_| *kind != "feature") {
                    object.put("first", &first); // the path of a feature is in its moments
                }
            }
            Line::Verification(one, features) => {
                object.put("event", "verification").put("at", &one.to).put("features", *features).put("commit", &one.commit);
                object.put("result", &one.result).put("branch", &one.branch);
            }
            Line::Told(event, feature) => {
                for (name, value) in event.fields.iter().filter(|(_, value)| *value != Value::Null) {
                    object.put(name, value);
                }
                object.put("agent", &event.agent).put("event", event.event).put("at", &event.at);
                object.put("features", feature.as_slice());
            }
            Line::Approval(approval, key) => {
                object.put("event", "approval recorded").put("at", &approval.at).put("features", std::slice::from_ref(key));
                object.put("commit", &approval.commit);
            }
        }
        object.end();
    }
}

fn first_line(text: &str) -> &str {
    text.split('\n').next().unwrap_or_default()
}

/// What happened, from the oldest: the merges, the full verifications that ended, the approvals in git, and what the log says
/// of the features.
pub fn timeline<'a>(model: &Model<'a>) -> Vec<Line<'a>> {
    let raw = model.raw;
    let mut found: Vec<Line> = merged(model).into_iter().map(Line::Merge).collect();
    let results = raw.verifications.results.iter();
    found.extend(results.map(|one| Line::Verification(one, model.features_of(Some(&one.commit), one.branch.as_deref()))));
    let mut approved: HashSet<String> = HashSet::new();
    for event in raw.events.iter() {
        let kind = event.event.split(' ').next().unwrap_or_default();
        let is_other =
            matches!(kind, "session" | "agent" | "turn" | "verification" | "checks" | "spec") && event.event != "spec started";
        if is_other || event.event == "merge finished" && event.text("result") != Some("refused") {
            continue;
        }
        let feature = model.named.key(event.feature.as_deref()).map(str::to_string);
        if event.event == "approval recorded" {
            approved.extend(feature.clone());
        }
        found.push(Line::Told(event, feature));
    }
    let missing = raw.features.iter().filter(|item| !approved.contains(&item.key));
    found.extend(missing.filter_map(|item| Some(Line::Approval(item.approval.as_ref()?, &item.key))));
    found.retain(|line| line.at().is_some());
    found.sort_by_key(Line::at);
    found
}

/// How many commits each of the last days has, up to today.
fn days(raw: &Raw, now: i64) -> Vec<usize> {
    let mut found: HashMap<i64, usize> = HashMap::new();
    let recent = now - (DAYS + 1) * DAY + 1..now + DAY; // not the odd clock of a commit
    for at in raw.commits.iter().filter_map(|commit| commit.at).filter(|at| recent.contains(at)) {
        *found.entry(day_of(at)).or_default() += 1;
    }
    let today = day_of(now);
    (today - DAYS + 1..=today).map(|day| found.get(&day).copied().unwrap_or(0)).collect()
}

/// A verification with its feature, and with the seconds that one without an end has lasted.
#[derive(Clone, Debug, PartialEq)]
pub enum Verifying {
    Ended(Verified, Option<String>),
    Open(Opened, Option<String>, i64),
}

impl Json for Verifying {
    fn write(&self, out: &mut String) {
        let (feature, seconds) = match self {
            Verifying::Ended(one, feature) => {
                one.write(out);
                (feature, None)
            }
            Verifying::Open(one, feature, seconds) => {
                one.write(out);
                (feature, Some(seconds))
            }
        };
        out.pop(); // the closing brace of the record, which goes on
        out.push_str(", \"feature\": ");
        feature.write(out);
        if let Some(seconds) = seconds {
            out.push_str(", \"seconds\": ");
            seconds.write(out);
        }
        out.push('}');
    }
}

record! {
    Checked {
        last: Option<Verifying>,
        running: Vec<Verifying>,
        interrupted: Vec<Verifying>,
        unknown: Vec<Verifying>,
        queued: usize,
    }
}

record! {
    LastCommit { id: Id, at: Option<i64>, on: Option<Id>, text: String }
}

/// How many features are in each stage.
#[derive(Clone, Debug, PartialEq)]
pub struct Stages([usize; 7], usize);

impl Json for Stages {
    fn write(&self, out: &mut String) {
        let mut object = Object::new(out);
        STAGES.iter().zip(&self.0).for_each(|(stage, count)| {
            object.put(stage.name(), count);
        });
        object.put("unknown", &self.1);
        object.end();
    }
}

record! {
    /// A project in the first view. `commits`: of each of the last 14 days; `working`: sessions in a turn and sub-agents at
    /// work. None is for what is not known.
    Overview {
        stages: Stages,
        blocked: usize,
        verification: Checked,
        commit: Option<LastCommit>,
        uncommitted: Option<usize>,
        commits: Option<Vec<usize>>,
        working: usize,
    }
}

fn checked(model: &Model, now: i64) -> Checked {
    let said = &model.raw.verifications;
    let feature =
        |commit: Option<&Id>, branch: Option<&Id>| model.feature_of(commit.map(|id| &**id), branch.map(|on| &**on)).cloned();
    let open = |alive: Option<bool>| {
        let some = said.open.iter().filter(|one| one.alive == alive);
        some.map(|one| Verifying::Open(one.clone(), feature(one.commit.as_ref(), one.branch.as_ref()), (now - one.from).max(0)))
            .collect()
    };
    // A merge that was refused is of its branch: the main line did not change.
    let main = said.results.iter().rev().find(|one| one.branch.is_some() && one.branch.as_deref() == model.raw.main.as_deref());
    Checked {
        last: main
            .or(said.results.last())
            .map(|one| Verifying::Ended(one.clone(), feature(Some(&one.commit), one.branch.as_ref()))),
        running: open(Some(true)),
        interrupted: open(Some(false)),
        unknown: open(None),
        queued: said.queued.len() + said.merging.len(),
    }
}

pub fn overview(model: &Model, now: i64) -> Overview {
    let (raw, mut stages) = (model.raw, Stages([0; 7], 0));
    for one in model.present.values() {
        *one.stage.map_or(&mut stages.1, |stage| &mut stages.0[stage as usize]) += 1;
    }
    let git = raw.git == Some(true);
    let edited = raw.worktrees.iter().filter(|tree| tree.there).map(|tree| tree.uncommitted);
    let last = raw.commits.first();
    Overview {
        stages,
        blocked: model.present.values().filter(|one| one.blocked).count(),
        verification: checked(model, now),
        commit: last.map(|one| LastCommit {
            id: one.id.clone(),
            at: one.at,
            on: one.on.clone(),
            text: first_line(&one.text).into(),
        }),
        uncommitted: if git { edited.sum() } else { None },
        commits: (git && !raw.has_problem("history")).then(|| days(raw, now)),
        working: swarm(raw, None, now).iter().filter(|one| one.working == Some(true)).count(),
    }
}
