//! The path of each feature up to where it is now, and what waits for a person.
use std::collections::HashMap;

use crate::clock::{DAY, begins, dated};
use crate::json::{Json, Object};
use crate::model::{Closing, Model, STAGES, Stage};
use crate::patterns::{dates, names_a_review};
use crate::raw::Feature;
use crate::record::record;
use crate::refs::Id;

/// Which record says it.
pub type Source = &'static str;
const LOG: Source = "log";
const GIT: Source = "git";
const DEDUCED: Source = "deduced";

/// A stage of a feature. `from` is None when no record says when it got there, and `to` when none says when it left.
#[derive(Clone, Debug, PartialEq)]
pub struct Moment {
    pub stage: Stage,
    pub from: Option<i64>,
    pub to: Option<i64>,
    pub source: Option<Source>,
}

impl Json for Moment {
    fn write(&self, out: &mut String) {
        let mut object = Object::new(out);
        object.put("stage", &self.stage).put("from", &self.from).put("to", &self.to).put("source", &self.source);
        object.end();
    }
}

/// Each feature, in the order of the list, with its path.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Moments(pub Vec<(String, Vec<Moment>)>);

impl Json for Moments {
    fn write(&self, out: &mut String) {
        let mut object = Object::new(out);
        for (key, path) in &self.0 {
            object.put(key, path);
        }
        object.end();
    }
}

impl Moments {
    pub fn last(&self, key: &str) -> Option<&Moment> {
        self.0.iter().find(|(own, _)| own == key).and_then(|(_, path)| path.last())
    }
}

type When = (Option<i64>, Option<Source>);

/// The start, on this machine, of the last day that a text names, or None.
fn day_in(text: Option<&str>) -> Option<i64> {
    dates(text?).into_iter().find_map(|(year, month, day)| dated(year, month, day)).map(begins)
}

/// When a feature got to each stage, by git and by what a text mentions. `firsts`: when each of its branches began, up to the
/// merge that closed it.
fn recorded(item: &Feature, merge: Option<Option<i64>>, deduced: bool, firsts: &[Option<i64>], reviews: &[i64]) -> [When; 7] {
    let mut found: [When; 7] = [(None, None); 7];
    if let Some(at) = merge {
        found[Stage::Main as usize] = (at, Some(if deduced { DEDUCED } else { GIT }));
    }
    let git = Some(if deduced && firsts.len() > 1 { DEDUCED } else { GIT }); // one of them could be the first that closed it
    let until = merge.flatten().unwrap_or(i64::MAX);
    let first = firsts.iter().copied().collect::<Option<Vec<i64>>>().and_then(|firsts| firsts.into_iter().min());
    let begun = first.filter(|at| *at <= until); // two machines, two clocks
    let said = item.approval.as_ref();
    let mut approved: When = match said.and_then(|said| said.at) {
        Some(at) => (Some(at), Some(GIT)),
        None => (day_in(said.and_then(|said| said.reference.as_deref())), Some(DEDUCED)),
    };
    if approved.0.is_some_and(|at| at > until) {
        approved = (None, None); // an amendment, approved after the merge
    }
    let slack = if approved.1 == Some(DEDUCED) { DAY } else { 1 };
    let building = &mut found[Stage::Building as usize];
    if !item.sdd {
        *building = if begun.is_some() { (begun, git) } else { approved };
    } else if begun.zip(approved.0).is_none_or(|(begun, at)| begun < at + slack) {
        *building = if begun.zip(approved.0).is_none_or(|(begun, at)| at >= begun) { approved } else { (None, None) };
        found[Stage::Spec as usize] = (begun, git);
    } else {
        *building = approved; // its branch began after the approval: nothing says when the spec did
    }
    if let Some(since) = found[Stage::Building as usize].0 {
        let review = reviews.iter().copied().filter(|at| (since..until).contains(at)).min();
        found[Stage::Review as usize] = (review, Some(DEDUCED));
    }
    found
}

/// The path of each feature up to where it is now.
pub fn moments(model: &Model) -> Moments {
    let raw = model.raw;
    let mut open: HashMap<&str, Vec<Option<i64>>> = HashMap::new();
    let mut reviews: HashMap<&str, Vec<i64>> = HashMap::new();
    for branch in raw.branches.iter().filter(|branch| branch.commits != Some(0)) {
        open.entry(branch.feature.as_deref().unwrap_or_default()).or_default().push(branch.first);
    }
    for commit in raw.commits.iter().filter(|commit| !commit.names.is_empty() && commit.parents.len() < 2) {
        if let Some(at) = commit.at.filter(|_| names_a_review(&commit.text)) {
            commit.names.iter().for_each(|key| reviews.entry(key).or_default().push(at));
        }
    }
    let path_of = |item: &Feature| {
        let key = item.key.as_str();
        let stage = model.present.get(key).and_then(|place| place.stage);
        let logged = model.logged.get(key).map_or(&[][..], Vec::as_slice);
        let Closing { merge, deduced, .. } = model.closings.get(key).copied().unwrap_or_default();
        let own = model.merged.get(key).map_or(&[][..], Vec::as_slice);
        let own = &own[..merge.and_then(|merge| own.iter().position(|&one| one == merge)).map_or(own.len(), |place| place + 1)];
        let mut firsts: Vec<Option<i64>> = own.iter().map(|&place| raw.merges[place].first).collect();
        if merge.is_none() {
            firsts.extend(open.get(key).into_iter().flatten());
        }
        let reviews = reviews.get(key).map_or(&[][..], Vec::as_slice);
        let known = recorded(item, merge.map(|place| raw.merges[place].at), deduced, &firsts, reviews);
        let mut path: Vec<(Stage, When)> = logged.iter().map(|step| (step.stage, (Some(step.at), Some(LOG)))).collect();
        if let Some(first) = logged.first().filter(|step| !step.sure) {
            // the log began when it was already there
            let before = known[first.stage as usize];
            if before.1 == Some(GIT) && before.0.is_some_and(|at| at < first.at) {
                path[0].1 = before;
            }
        }
        let has = |name: &Stage| {
            (item.sdd || !matches!(name, Stage::Spec | Stage::Approval) || Some(*name) == stage)
                && (*name != Stage::Verification || stage == Some(*name))
        };
        let order: Vec<Stage> = STAGES.into_iter().filter(has).collect();
        let filled = |name: Stage, first: i64, last: i64| {
            let when = known[name as usize];
            (name, if when.0.is_some_and(|at| (first..=last).contains(&at)) { when } else { (None, None) })
        };
        if let (Some(&(first, begins)), Some(&(last, ends))) = (path.first(), path.last()) {
            let until = begins.0.unwrap_or(i64::MAX);
            let mut whole: Vec<_> = order.iter().filter(|name| **name < first).map(|&name| filled(name, 0, until)).collect();
            whole.append(&mut path);
            if let Some(stage) = stage.filter(|stage| *stage != last) {
                if stage > last {
                    let after = order.iter().filter(|name| (last..=stage).contains(*name) && **name != last);
                    whole.extend(after.map(|&name| filled(name, ends.0.unwrap_or(0), i64::MAX)));
                } else {
                    whole.push((stage, (None, None))); // taken back by hand: no record says when
                }
            }
            path = whole;
        } else if let Some(stage) = stage {
            path = order.iter().filter(|name| **name <= stage).map(|&name| filled(name, 0, i64::MAX)).collect();
        }
        let left = path.iter().skip(1).map(|(_, (at, _))| *at).chain([None]);
        let each = path.iter().zip(left).map(|(&(stage, (from, source)), to)| Moment { stage, from, to, source });
        each.collect::<Vec<_>>()
    };
    Moments(raw.features.iter().map(|item| (item.key.clone(), path_of(item))).collect())
}

record! {
    /// What a person has to look at. `kind`: `approval`, `blocked` or `verification`.
    Waiting {
        kind: String,
        feature: Option<String>,
        title: Option<String>,
        since: Option<i64>,
        source: Option<String>,
        branch: Option<String>,
        commit: Option<Id>,
    }
}

impl Waiting {
    pub fn new(kind: &str, since: Option<i64>) -> Self {
        Self { kind: kind.into(), feature: None, title: None, since, source: None, branch: None, commit: None }
    }
}

/// A failed verification waits while it is the last one of a branch that is not in the main line yet, or of all.
pub fn waiting(model: &Model, paths: &Moments) -> Vec<Waiting> {
    let (raw, mut since) = (model.raw, HashMap::new());
    for event in raw.events.iter().filter(|event| event.event == "feature transitioned") {
        since.insert(model.named.key(event.feature.as_deref()), (event.text("to"), event.at));
    }
    let title = |key: Option<&str>| {
        let item = raw.features.iter().rev().find(|item| Some(&*item.key) == key)?;
        item.title.clone().or_else(|| item.name.clone()).or_else(|| item.id.clone())
    };
    let wait = |kind: &str,
                feature: Option<&str>,
                since: Option<i64>,
                source: Option<&str>,
                branch: Option<&str>,
                commit: Option<&Id>| Waiting {
        feature: feature.map(str::to_string),
        title: title(feature),
        source: source.filter(|_| since.is_some()).map(str::to_string),
        branch: branch.map(str::to_string),
        commit: commit.cloned(),
        ..Waiting::new(kind, since)
    };
    let of = |status: &'static str| raw.features.iter().filter(move |item| item.status.as_deref() == Some(status));
    let mut found = Vec::new();
    for item in of("spec_ready").filter(|item| item.approval.as_ref().is_none_or(|a| a.stale)) {
        // with a current approval, it only waits to begin
        let last = paths.last(&item.key);
        let (at, source) = (last.and_then(|last| last.from), last.and_then(|last| last.source));
        found.push(wait("approval", Some(&item.key), at, source, None, None));
    }
    for item in of("blocked") {
        let at = since.get(&Some(&*item.key)).filter(|(to, _)| *to == Some("blocked")).map(|(_, at)| *at);
        found.push(wait("blocked", Some(&item.key), at, Some(LOG), None, None));
    }
    let results = &raw.verifications.results;
    let last: HashMap<_, _> = results.iter().map(|one| (one.branch.as_deref(), one)).collect();
    for branch in raw.branches.iter().filter(|branch| Some(&branch.name) == raw.main.as_ref() || branch.commits != Some(0)) {
        if let Some(one) = last.get(&Some(&*branch.name)).filter(|one| one.result == "fail") {
            found.push(wait(
                "verification",
                branch.feature.as_deref(),
                one.to,
                Some("verifications"),
                Some(&branch.name),
                Some(&one.commit),
            ));
        }
    }
    if let Some(one) =
        results.last().filter(|one| one.result == "fail" && found.iter().all(|said| said.commit.as_ref() != Some(&one.commit)))
    {
        // its branch was changed, or is gone
        let own = model.feature_of(Some(&one.commit), one.branch.as_deref()).map(String::as_str);
        found.push(wait("verification", own, one.to, Some("verifications"), one.branch.as_deref(), Some(&one.commit)));
    }
    found
}
