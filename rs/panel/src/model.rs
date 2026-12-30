//! Where each feature of a project is, now and before. All of it is worked out from what `read` gives: no file and no git.
//!
//! A past stage comes from the first record that has it: the log, git, or a text that only mentions it, which is marked as
//! deduced. What no record says is None, and is never filled in.
use std::collections::{HashMap, HashSet};

use crate::events::Event;
use crate::history::Merge;
use crate::json::Json;
use crate::named::Named;
use crate::patterns::{is_fix, is_spec};
use crate::raw::{Feature, Raw};

#[derive(Clone, Copy, Debug, Eq, Ord, PartialEq, PartialOrd)]
pub enum Stage {
    Pending,
    Spec,
    Approval,
    Building,
    Review,
    Verification,
    Main,
}

pub const STAGES: [Stage; 7] =
    [Stage::Pending, Stage::Spec, Stage::Approval, Stage::Building, Stage::Review, Stage::Verification, Stage::Main];

impl Stage {
    pub fn name(self) -> &'static str {
        ["pending", "spec", "approval", "building", "review", "verification", "main"][self as usize]
    }

    /// The stage of a status of the list of features.
    fn of(status: Option<&str>) -> Option<Stage> {
        match status? {
            "pending" => Some(Stage::Pending),
            "spec_ready" => Some(Stage::Approval),
            "in_progress" => Some(Stage::Building),
            "done" => Some(Stage::Main),
            _ => None,
        }
    }

    /// Whether it is one of a feature `in_progress`.
    fn is_working(self) -> bool {
        (Stage::Building..=Stage::Verification).contains(&self)
    }
}

impl Json for Stage {
    fn write(&self, out: &mut String) {
        self.name().write(out);
    }
}

/// Where a feature is. `stage` None: not known.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Place {
    pub stage: Option<Stage>,
    pub blocked: bool,
}

/// A stage that a feature got to by the log, and whether the event is the change itself, and not a sign of being there.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Step {
    pub stage: Stage,
    pub at: i64,
    pub sure: bool,
}

/// The merge that took a feature to the main line, by its place in `merges`; whether that is only deduced; when the log closed it.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Closing {
    pub merge: Option<usize>,
    pub deduced: bool,
    pub closed: Option<i64>,
}

pub struct Model<'a> {
    pub raw: &'a Raw,
    pub named: Named<'a>,
    /// Feature -> its merges into the main line that are no fix, from the oldest.
    pub merged: HashMap<&'a str, Vec<usize>>,
    /// Commit -> the merge that brought it to the main line, also of a merge that failed before that one.
    pub brought: HashMap<&'a str, &'a Merge>,
    owners: HashMap<&'a str, &'a String>,
    on: HashMap<&'a str, Option<&'a str>>,
    pub present: HashMap<&'a str, Place>,
    pub logged: HashMap<&'a str, Vec<Step>>,
    pub closings: HashMap<&'a str, Closing>,
}

impl<'a> Model<'a> {
    pub fn new(raw: &'a Raw) -> Self {
        let mut merged: HashMap<&str, Vec<usize>> = HashMap::new();
        for (place, merge) in raw.merges.iter().enumerate().rev().filter(|(_, merge)| !is_fix(merge.branch.as_deref())) {
            merge.names.iter().for_each(|key| merged.entry(key).or_default().push(place));
        }
        let owners = raw
            .branches
            .iter()
            .filter_map(|branch| Some((&*branch.name, branch.feature.as_ref().filter(|key| !key.is_empty())?)));
        let mut model = Model {
            raw,
            named: Named::new(&raw.features),
            merged,
            brought: brought(raw),
            owners: owners.collect(),
            on: raw.commits.iter().map(|commit| (&*commit.id, commit.on.as_deref())).collect(),
            present: HashMap::new(),
            logged: HashMap::new(),
            closings: HashMap::new(),
        };
        model.present = model.present();
        model.logged = model.logged();
        model.closings = model.closings();
        model
    }

    /// The features of a commit: those of its branch, or of the merge that brought it.
    pub fn features_of(&self, commit: Option<&str>, branch: Option<&str>) -> &'a [String] {
        if let Some(owner) = branch.and_then(|branch| self.owners.get(branch)) {
            return std::slice::from_ref(*owner);
        }
        let Some(commit) = commit else { return &[] };
        if let Some(merge) = self.brought.get(commit) {
            return &merge.names;
        }
        let commit = self.raw.sides.get(commit).map_or(commit, |side| side);
        let owner = self.on.get(commit).copied().flatten().and_then(|branch| self.owners.get(branch));
        owner.map_or(&[], |owner| std::slice::from_ref(*owner))
    }

    /// The feature of a commit, when it is of only one.
    pub fn feature_of(&self, commit: Option<&str>, branch: Option<&str>) -> Option<&'a String> {
        if let [one] = self.features_of(commit, branch) { Some(one) } else { None }
    }

    /// The features with a commit that waits for its full verification or is in it.
    fn verifying(&self) -> HashSet<&'a str> {
        let said = &self.raw.verifications;
        let open = said.open.iter().filter(|one| one.alive == Some(true)).filter_map(|one| one.branch.as_deref());
        let queued = said.queued.iter().filter_map(|one| one.branch.as_deref());
        let branches = open.chain(queued).chain(said.merging.iter().map(String::as_str));
        branches.filter_map(|name| self.owners.get(name)).map(|key| key.as_str()).collect()
    }

    fn present(&self) -> HashMap<&'a str, Place> {
        let verifying = self.verifying();
        let place = |item: &'a Feature| {
            let blocked = item.status.as_deref() == Some("blocked");
            let stage = Stage::of(if blocked { item.blocked_from.as_deref() } else { item.status.as_deref() });
            let phases = item.phases.as_deref().unwrap_or_default();
            let built = phases.iter().map(|phase| phase.tasks).sum::<usize>() > 0 && phases.iter().all(|phase| phase.open == 0);
            let own = self.merged.get(&*item.key).map_or(&[][..], Vec::as_slice);
            let arrived = || own.iter().any(|&place| !is_spec(self.raw.merges[place].branch.as_deref()));
            let stage = match stage {
                Some(Stage::Pending) if item.spec.as_deref().is_some_and(|spec| !spec.is_empty()) => Some(Stage::Spec),
                Some(Stage::Building) if built && verifying.contains(&*item.key) => Some(Stage::Verification),
                Some(Stage::Building) if built => Some(Stage::Review),
                None if !blocked && arrived() => Some(Stage::Main),
                stage => stage,
            };
            (&*item.key, Place { stage, blocked })
        };
        self.raw.features.iter().map(place).collect()
    }

    /// The path of each feature by the log.
    fn logged(&self) -> HashMap<&'a str, Vec<Step>> {
        let mut found: HashMap<&str, Vec<Step>> = HashMap::new();
        let raw = self.raw;
        for event in raw.events.iter() {
            let own = self.named.key(event.feature.as_deref());
            let of_commit = event.event.starts_with("verification ") && event.feature.is_none();
            let keys = if of_commit { self.features_of(event.text("commit"), None) } else { &[] };
            for key in own.into_iter().chain(keys.iter().map(String::as_str)).filter(|key| !key.is_empty()) {
                let path = found.entry(key).or_default();
                let before = path.last().map(|step| step.stage);
                if let Some(stage) = next(event, before).filter(|stage| Some(*stage) != before) {
                    let changed = event.text("from").is_some_and(|from| from != "blocked");
                    path.push(Step { stage, at: event.at, sure: event.event == "spec started" || changed });
                }
            }
        }
        found
    }

    /// A merge before the approval, or while the log has the feature at work, is of its spec or of a part.
    fn closings(&self) -> HashMap<&'a str, Closing> {
        let mut approved: HashMap<&str, i64> = HashMap::new();
        for item in self.raw.features.iter() {
            if let Some(at) = item.approval.as_ref().and_then(|approval| approval.at).filter(|at| *at != 0) {
                approved.insert(&item.key, at);
            }
        }
        for event in self.raw.events.iter().filter(|event| event.event == "approval recorded") {
            if let Some(key) = self.named.key(event.feature.as_deref()) {
                let at = approved.entry(key).or_insert(event.at);
                *at = event.at.min(*at);
            }
        }
        let merges = &self.raw.merges;
        let at = |place: usize| merges[place].at.unwrap_or(0);
        let close = |key: &str, all: &[usize]| {
            let path = self.logged.get(key).map_or(&[][..], Vec::as_slice);
            let own = all.iter().copied().filter(|&place| !is_spec(merges[place].branch.as_deref()));
            let closed = path.iter().find(|step| step.stage == Stage::Main).map(|step| step.at);
            let (mut some, mut sure): (Option<usize>, bool) = (None, true);
            if let Some(closed) = closed {
                let (before, after): (Vec<usize>, Vec<usize>) = own.partition(|&place| at(place) < closed);
                let after: Vec<usize> = after.into_iter().filter(|&place| merges[place].first.unwrap_or(0) <= closed).collect();
                let open = after.iter().copied().find(|&place| merges[place].first.is_some());
                some = open.or(before.last().copied()).or(after.first().copied());
                sure = open.is_some() || before.is_empty() || after.is_empty();
            } else if self.present.get(key).and_then(|place| place.stage) == Some(Stage::Main) {
                let (first, last) = path.first().zip(path.last()).map_or((0, 0), |(first, last)| (first.at, last.at));
                let own: Vec<usize> = own.collect();
                let away: Vec<usize> = own.iter().copied().filter(|&place| !(first..last).contains(&at(place))).collect();
                let since = approved.get(key).copied().unwrap_or(0).max(last);
                let after: Vec<usize> = away.iter().copied().filter(|&place| at(place) >= since).collect();
                some = after.first().or(away.first()).or(own.first()).copied();
                sure = after.len() == 1;
            }
            Closing { merge: some, deduced: !sure, closed }
        };
        self.merged.iter().map(|(&key, all)| (key, close(key, all))).collect()
    }
}

fn brought(raw: &Raw) -> HashMap<&str, &Merge> {
    let mut found: HashMap<&str, &Merge> = HashMap::new();
    for merge in raw.merges.iter() {
        found.insert(&merge.commit, merge);
        found.insert(&merge.tip, merge);
    }
    let held: Vec<_> =
        raw.commits.iter().filter_map(|commit| Some((&*commit.id, *found.get(commit.merge.as_deref()?)?))).collect();
    found.extend(held);
    let sides: Vec<_> = raw.sides.iter().filter_map(|(commit, side)| Some((&**commit, *found.get(&**side)?))).collect();
    for (commit, merge) in sides {
        found.entry(commit).or_insert(merge);
    }
    found
}

/// The stage of a feature after an event of the log, from the one it was in.
fn next(event: &Event, stage: Option<Stage>) -> Option<Stage> {
    let is_working = stage.is_some_and(Stage::is_working);
    if event.event == "feature transitioned" {
        let to = Stage::of(event.text("to"));
        if event.text("from") == Some("blocked") && to == Some(Stage::Building) && is_working {
            return stage; // it goes on where it was
        }
        return to.or(stage);
    }
    if stage == Some(Stage::Main) {
        return stage; // an amendment of a closed feature does not move it
    }
    match event.event {
        "spec started" | "spec checked" if stage <= Some(Stage::Spec) => Some(Stage::Spec),
        "phase checked" => match event.text("result") {
            Some("done") => Some(Stage::Review),
            Some(_) => Some(Stage::Building),
            None => stage,
        },
        "review started" => Some(Stage::Review),
        "verification started" if stage.is_none() || is_working => Some(Stage::Verification),
        "verification finished" if stage.is_none() || is_working => Some(Stage::Review),
        _ => stage,
    }
}
