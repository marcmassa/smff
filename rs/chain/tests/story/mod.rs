//! An invented project and its feature F-1. Times are minutes, which the reader gets as seconds.
use std::collections::HashMap;
use std::sync::Arc;

use base::json::{Value, parse};
use chain::{Branch, Chain, Commit, Event, Feature, Merge, Project, chain};

pub const TASKS: &str = "# Tasks\n\n## Phase 1 — Reads\n- [x] **T1** — one _(R1)_\n- [x] **T2** — two\n\n## Phase 2 — Writes\n- [x] **T3** — three\n\n\
                     ## Closure\n- [ ] **T4** — Hand over to the independent review and resolve its findings\n";
pub const CHECKS: &str = r#"[{"id": "unit", "when": ["edit", "phase"]}]"#;

pub type Told = (String, i64, Option<String>, Vec<(&'static str, Value)>);
/// A commit: its name, its parents, its minute, the branch that holds it, and the merge that brought it.
pub type Made = (&'static str, &'static [&'static str], i64, &'static str, Option<&'static str>);

/// A merge: its commit, its minute, what it brings, its branch and the features that it names.
pub type Joined = (&'static str, i64, &'static str, &'static str, &'static str);

pub struct Story {
    pub status: &'static str,
    pub tasks: String,
    pub checks: &'static str,
    pub approved: bool,
    pub spec_at: Option<i64>,
    pub events: Vec<Told>,
    pub marks: HashMap<String, Option<i64>>,
    pub agents: Vec<(usize, i64)>,
    pub commits: &'static [Made],
    pub merges: &'static [Joined],
    pub branches: &'static [(&'static str, &'static str, Option<&'static str>)],
    pub queued: &'static [&'static str],
    pub running: &'static [&'static str],
}

impl Default for Story {
    fn default() -> Self {
        Story {
            status: "in_progress",
            tasks: TASKS.into(),
            checks: "[]",
            approved: true,
            spec_at: None,
            events: Vec::new(),
            marks: HashMap::new(),
            agents: Vec::new(),
            commits: &[],
            merges: &[],
            branches: &[],
            queued: &[],
            running: &[],
        }
    }
}

pub const NAMES: [&str; 12] =
    ["from", "to", "phase", "phases", "result", "failed_checks", "round", "majors", "run", "commit", "session", "id"];

impl Story {
    /// `event` is `minute|name|{fields}`, of F-1 unless its fields have another feature.
    pub fn told(mut self, events: &[&str]) -> Self {
        for line in events {
            let parts: Vec<&str> = line.splitn(3, '|').collect();
            let fields = parse(parts[2]).unwrap();
            let feature = match fields.get("feature") {
                None => Some("F-1".to_owned()),
                Some(said) => said.text().map(str::to_owned),
            };
            let of = |name: &'static str| Some((name, fields.get(name)?.clone()));
            let fields = NAMES.into_iter().filter_map(of).collect();
            self.events.push((parts[1].into(), parts[0].parse::<i64>().unwrap() * 60, feature, fields));
        }
        self
    }

    pub fn marked(mut self, marks: &[(&str, i64)]) -> Self {
        self.marks = marks.iter().map(|(id, at)| ((*id).into(), Some(at * 60))).collect();
        self
    }

    /// Whatever it tells, its three sums are all the time between its first record and its last.
    pub fn chain(&self) -> Chain {
        let made = self.made();
        let times: Vec<i64> = made.steps.iter().flat_map(|one| [one.from, one.to]).flatten().collect();
        let whole = times.iter().max().zip(times.iter().min()).map_or(0, |(last, first)| last - first);
        assert!(made.work >= 0 && made.waited >= 0 && made.unknown >= 0, "{made:?}");
        assert_eq!(made.work + made.waited + made.unknown, whole, "{made:?}");
        made
    }

    fn made(&self) -> Chain {
        let events: Vec<Event> = self
            .events
            .iter()
            .map(|(event, at, feature, fields)| Event { event, at: *at, feature: feature.as_deref(), fields })
            .collect();
        let parents: Vec<Vec<Arc<str>>> =
            self.commits.iter().map(|one| one.1.iter().map(|one| (*one).into()).collect()).collect();
        let commit = |(one, parents): (&Made, &'_ Vec<Arc<str>>)| (one.0, parents.clone(), one.2 * 60, one.3, one.4);
        let owned: Vec<_> = self.commits.iter().zip(&parents).map(commit).collect();
        let commits: Vec<Commit> = owned
            .iter()
            .map(|(id, parents, at, on, merge)| Commit { id, parents, at: Some(*at), on: Some(on), merge: *merge })
            .collect();
        let names: Vec<Vec<String>> =
            self.merges.iter().map(|one| one.4.split_whitespace().map(str::to_owned).collect()).collect();
        let merges: Vec<Merge> = self
            .merges
            .iter()
            .zip(&names)
            .map(|(one, names)| Merge {
                commit: one.0,
                at: Some(one.1 * 60),
                tip: one.2,
                branch: Some(one.3).filter(|one| !one.is_empty()),
                names,
            })
            .collect();
        let branches: Vec<Branch> = self.branches.iter().map(|&(name, tip, feature)| Branch { name, tip, feature }).collect();
        let (checks, sides) = (parse(self.checks), HashMap::from([("refused".into(), "f2".into())]));
        let project = Project {
            main: Some("main"),
            events: &events,
            commits: &commits,
            merges: &merges,
            branches: &branches,
            sides: &sides,
            running: self.running,
            queued: self.queued,
            checks: checks.as_ref(),
        };
        chain(
            &project,
            &Feature {
                key: "F-1",
                id: Some("F-1"),
                name: Some("reader"),
                status: Some(self.status),
                sdd: true,
                approved: self.approved,
                approved_at: None,
                spec_at: self.spec_at.map(|at| at * 60),
                tasks: &self.tasks,
                marks: &self.marks,
                agents: &self.agents,
                pieces: &|title| if title.contains("Reads") { vec![("rs/map".into(), "map".into())] } else { Vec::new() },
            },
        )
    }
}
