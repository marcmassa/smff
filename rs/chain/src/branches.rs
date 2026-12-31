//! The commits and the branches of a feature: its own line, what went into it, and what was cut from it.
use std::collections::{HashMap, HashSet};

use crate::{Branch, Commit, Feature, Merge, Project};

pub(crate) struct Lines<'a> {
    commits: &'a [Commit<'a>],
    places: HashMap<&'a str, usize>,
    sides: &'a HashMap<std::sync::Arc<str>, std::sync::Arc<str>>,
    main: Option<&'a str>,
    /// What only this feature brings, or brought, to the main line.
    held: HashSet<usize>,
    /// Its own line, by first parents, from the oldest.
    line: Vec<usize>,
    on_line: HashSet<usize>,
    pub merges: Vec<&'a Merge<'a>>,
    branches: Vec<&'a Branch<'a>>,
}

/// Work that went into the line of a feature: when it was cut, its last commit, and when it was joined.
pub(crate) struct Joined {
    pub cut: i64,
    pub tip: i64,
    pub at: i64,
}

fn last(name: &str) -> &str {
    name.rsplit('/').next().unwrap_or(name)
}

fn is_fix(name: &str) -> bool {
    let name = name.to_lowercase();
    name.starts_with("fix/") || name.starts_with("hotfix/")
}

/// Whether a branch is the one of the feature: `feat/<name>`, by any of its names.
fn is_own(name: &str, feature: &Feature) -> bool {
    let both = feature.id.zip(feature.name).map(|(id, name)| format!("{id}-{name}"));
    let mut names = [feature.id, feature.name, both.as_deref()].into_iter().flatten();
    !is_fix(name) && names.any(|one| last(name).eq_ignore_ascii_case(one))
}

impl<'a> Lines<'a> {
    pub fn new(project: &'a Project<'a>, feature: &'a Feature<'a>, began: Option<i64>) -> Lines<'a> {
        let its = |one: &&Merge| {
            // The text of a merge is free; the log says whose it was.
            let told = project.events.iter().any(|event| {
                event.event == "merge finished" && event.feature == Some(feature.key) && event.text("commit") == Some(one.commit)
            });
            let named = told || matches!(one.names, [only] if only == feature.key);
            let work = |name: &str| !is_fix(name) && !name.starts_with("spec/");
            one.branch.is_none_or(work) && (named || one.branch.is_some_and(|name| is_own(name, feature)))
        };
        let after = |one: &&Merge| began.is_none_or(|began| one.at.is_none_or(|at| at >= began));
        let mut merges: Vec<&Merge> = project.merges.iter().filter(its).filter(after).collect();
        merges.sort_by_key(|one| one.at);
        let mut found = Lines {
            commits: project.commits,
            places: project.commits.iter().enumerate().map(|(place, one)| (one.id, place)).collect(),
            sides: project.sides,
            main: project.main,
            held: HashSet::new(),
            line: Vec::new(),
            on_line: HashSet::new(),
            merges,
            branches: Vec::new(),
        };
        let brought: HashSet<&str> = found.merges.iter().map(|one| one.commit).collect();
        let all = found.commits.iter().enumerate();
        let held = all.filter(|(_, one)| one.merge.is_some_and(|merge| merge != one.id && brought.contains(merge)));
        found.held = held.map(|(place, _)| place).collect();
        let its = |one: &&Branch| one.feature == Some(feature.key) && !is_fix(one.name) && Some(one.name) != project.main;
        let own: Vec<&Branch> = project.branches.iter().filter(its).collect();
        for one in &own {
            let more = found.reached(one.tip);
            found.held.extend(more);
        }
        let named = own.iter().filter(|one| is_own(one.name, feature)).map(|one| one.tip);
        for tip in found.merges.iter().map(|one| one.tip).chain(named).collect::<Vec<_>>() {
            found.follow(tip);
        }
        let of_others = |one: &&Branch| one.feature.is_some_and(|key| key != feature.key);
        let shared: HashSet<usize> = project.branches.iter().filter(of_others).flat_map(|one| found.reached(one.tip)).collect();
        let sides: HashSet<&str> = found.held.iter().flat_map(|&at| found.joins(at)).collect();
        let belongs = |one: &&Branch| {
            if Some(one.name) == project.main || of_others(one) {
                return false;
            }
            let joined = sides.contains(one.tip) && found.has(one.tip);
            let cut = || found.fork(one.tip, &found.held).is_some_and(|at| !shared.contains(&at));
            joined || !is_fix(one.name) && (one.feature.is_some() || cut())
        };
        found.branches = project.branches.iter().filter(belongs).collect();
        found
    }

    fn in_main(&self, one: &Commit) -> bool {
        self.main.is_none() || one.on == self.main
    }

    /// Every commit that a tip has and the main line does not.
    fn reached(&self, tip: &str) -> HashSet<usize> {
        let (mut found, mut waiting) = (HashSet::new(), vec![tip]);
        while let Some(id) = waiting.pop() {
            let Some(&place) = self.places.get(id) else { continue };
            if !self.in_main(&self.commits[place]) && found.insert(place) {
                waiting.extend(self.commits[place].parents.iter().map(|parent| &**parent));
            }
        }
        found
    }

    fn follow(&mut self, tip: &str) {
        let (mut more, mut at) = (Vec::new(), self.places.get(tip).copied());
        while let Some(place) = at.filter(|place| self.held.contains(place) && self.on_line.insert(*place)) {
            more.push(place);
            at = self.before(place);
        }
        self.line.extend(more.into_iter().rev());
    }

    fn before(&self, place: usize) -> Option<usize> {
        self.places.get(&**self.commits[place].parents.first()?).copied()
    }

    fn joins(&self, place: usize) -> impl Iterator<Item = &'a str> + use<'a> {
        self.commits[place].parents.iter().skip(1).map(|side| &**side)
    }

    /// The first commit of these from a tip back, by first parents; None when the main line comes before.
    fn fork(&self, tip: &str, among: &HashSet<usize>) -> Option<usize> {
        let (mut at, mut seen) = (self.places.get(tip).copied(), HashSet::new());
        while let Some(place) = at.filter(|place| seen.insert(*place)) {
            if among.contains(&place) {
                return Some(place);
            }
            if self.in_main(&self.commits[place]) {
                return None;
            }
            at = self.before(place);
        }
        None
    }

    /// Whether a commit is of the feature, also as a merge that never got to the main line.
    pub fn has(&self, commit: &str) -> bool {
        let is = |id: &str| self.places.get(id).is_some_and(|place| self.held.contains(place));
        is(commit) || self.merges.iter().any(|one| one.commit == commit) || self.sides.get(commit).is_some_and(|side| is(side))
    }

    pub fn names(&self) -> impl Iterator<Item = &'a str> {
        self.branches.iter().map(|one| one.name)
    }

    /// The branches whose name gives them this phase, as `feat/<name>-p5a`: when the first was cut, and the last commit of all.
    pub fn of_phase(&self, phase: usize) -> Option<(i64, Option<i64>)> {
        let its = self.branches.iter().filter(|one| phase_of(one.name) == Some(phase));
        let mut found: Option<(i64, Option<i64>)> = None;
        for one in its {
            let Some(cut) = self.cut(one.tip) else { continue };
            let tip = self.places.get(one.tip).filter(|place| !self.on_line.contains(place)).and_then(|&at| self.commits[at].at);
            found = Some(found.map_or((cut, tip), |(from, to)| (from.min(cut), to.max(tip))));
        }
        found
    }

    /// When work was cut from the line of the feature, or from the main line.
    fn cut(&self, tip: &str) -> Option<i64> {
        let mut at = *self.places.get(tip)?;
        let mut seen = HashSet::new();
        while seen.insert(at) && !self.on_line.contains(&at) && !self.outside(at) {
            at = self.before(at)?;
        }
        self.commits[at].at
    }

    /// In the main line, and not by this feature.
    fn outside(&self, place: usize) -> bool {
        self.in_main(&self.commits[place]) && !self.held.contains(&place)
    }

    /// What went into the line of the feature after a moment, without the branches of a phase of the first `phases`.
    pub fn joined(&self, after: i64, phases: usize) -> Vec<Joined> {
        let named: HashSet<&str> =
            self.branches.iter().filter(|one| phase_of(one.name).is_some_and(|n| n <= phases)).map(|one| one.tip).collect();
        let sides = self.line.iter().flat_map(|&place| self.joins(place).map(move |side| (place, side)));
        let ours =
            sides.filter(|(_, side)| !named.contains(side) && self.places.get(side).is_some_and(|at| self.held.contains(at)));
        let one = |(place, side): (usize, &str)| {
            let (tip, at) = (self.commits[*self.places.get(side)?].at?, self.commits[place].at?);
            Some(Joined { cut: self.cut(side)?, tip, at }).filter(|one| one.at > after)
        };
        ours.filter_map(one).collect()
    }
}

/// `…-p5`, `…-p5a`, `…-phase-5`, `…-fase5`.
fn phase_of(name: &str) -> Option<usize> {
    let name = name.to_lowercase();
    let rest = name.trim_end_matches(|one: char| one.is_ascii_digit());
    let rest = if rest.len() == name.len() { name.strip_suffix(|one: char| one.is_ascii_lowercase())? } else { &name };
    let head = rest.trim_end_matches(|one: char| one.is_ascii_digit());
    let word = head.trim_end_matches('-');
    let is = ["phase", "fase", "p"].iter().any(|one| word.strip_suffix(one).is_some_and(|before| before.ends_with(['-', '/'])));
    rest[head.len()..].parse().ok().filter(|_| is)
}

#[cfg(test)]
mod tests {
    #[test]
    fn a_name_gives_a_phase_only_at_its_end() {
        let of = super::phase_of;
        assert_eq!(
            [of("feat/a-map-p5a"), of("feat/a-p12"), of("feat/a-phase-3"), of("x/fase2")],
            [Some(5), Some(12), Some(3), Some(2)]
        );
        assert_eq!([of("feat/map"), of("feat/map2"), of("feat/a-p2-more"), of("feat/top5"), of("feat/a-p")], [None; 5]);
    }
}
