//! The measures of a project.
//!
//! Each one names its record and since when there is one. Its `value` is None when no record gives it, never a zero that nobody
//! measured, and `rows` are the data of its chart and of its table. The time of several is their median.
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};

use crate::agents::Kind;
use crate::clock::{day_of, hour_of, written};
use crate::events::Number;
use crate::json::Value;
use crate::model::{Model, Stage};
use crate::moments::Moments;
use crate::record::told;
use crate::swarm::{twice, worked};
use crate::tests_run::{test_time, unstable};
use crate::timeline::{Merged, merged};
use crate::values::dict;

told! {
    /// `record`: `git`, `log`, `verifications` or `specs`.
    Measure { id: String, record: String, since: Option<Number>, value: Option<Value>, rows: Vec<Value> }
}

pub fn measure(id: &str, record: &str, since: Option<Number>, value: Option<Value>, rows: Vec<Value>) -> Measure {
    let known = value.is_some();
    Measure {
        id: id.into(),
        record: record.into(),
        since: since.filter(|_| known),
        value,
        rows: if known { rows } else { Vec::new() },
    }
}

/// The median of some times, as a whole number, and a half to the even one.
fn middle(times: impl Iterator<Item = Number>) -> Option<i64> {
    let mut times: Vec<f64> = times.map(Number::value).collect();
    times.sort_by(f64::total_cmp);
    let half = times.len() / 2;
    let last = *times.get(half)?;
    let found = if times.len() % 2 == 1 { last } else { (times[half - 1] + last) / 2.0 };
    Some(found.round_ties_even() as i64)
}

/// The first of some times; of two that are equal, the one that is said first.
fn first(times: impl Iterator<Item = Option<Number>>) -> Option<Number> {
    times.flatten().reduce(|one, other| if other.value() < one.value() { other } else { one })
}

fn first_of(times: impl Iterator<Item = Option<i64>>) -> Option<Number> {
    times.flatten().min().map(Number::Whole)
}

/// From the first commit to the main line. A merge of a spec, or of a part, takes nothing there.
fn lead(merges: &[Merged], since: Option<Number>) -> Measure {
    let (mut rows, mut times, mut unknown) = (Vec::new(), Vec::new(), 0usize);
    for Merged { merge, deduced, .. } in merges.iter().filter(|one| one.closes) {
        let at = merge.at.unwrap_or(0);
        match merge.first.filter(|first| *first <= at && !deduced) {
            None => unknown += 1,
            Some(first) => {
                times.push(Number::Whole(at - first));
                rows.push(dict!("features" => &merge.names[..], "commit" => &merge.commit, "at" => at, "seconds" => at - first));
            }
        }
    }
    let value =
        middle(times.into_iter()).map(|seconds| dict!("seconds" => seconds, "merges" => rows.len(), "unknown" => unknown));
    measure("lead", "git", since, value, rows)
}

/// How long each spec waited for its approval.
fn approval(model: &Model, since: Option<Number>) -> Measure {
    let (mut ready, mut rows, mut times) = (HashMap::new(), Vec::new(), Vec::new());
    for event in model.raw.events.iter() {
        let Some(key) = model.named.key(event.feature.as_deref()) else { continue }; // two lines of no feature say nothing of each other
        if event.event == "feature transitioned" {
            ready.remove(key);
            if event.text("to") == Some("spec_ready") {
                ready.insert(key, event.at);
            }
        } else if event.event == "approval recorded"
            && let Some(from) = ready.remove(key)
        {
            times.push(Number::Whole(event.at - from));
            rows.push(dict!("feature" => key, "at" => event.at, "seconds" => event.at - from));
        }
    }
    let value = middle(times.into_iter()).map(|seconds| dict!("seconds" => seconds, "approvals" => rows.len()));
    measure("approval", "log", since, value, rows)
}

fn rounds(model: &Model, since: Option<Number>) -> Measure {
    let (mut counts, again): (BTreeMap<&str, (usize, usize)>, _) = (BTreeMap::new(), twice(model.raw));
    for (number, event) in model.raw.events.iter().enumerate() {
        let Some(key) = model.named.key(event.feature.as_deref()) else { continue };
        if event.event == "review recorded" {
            counts.entry(key).or_default().0 += 1;
        } else if event.event == "phase checked" {
            let failed = event.text("result") == Some("checks_failed") && !again.contains(&number);
            counts.entry(key).or_default().1 += usize::from(failed);
        }
    }
    let rows = counts.iter().map(|(key, count)| dict!("feature" => *key, "rounds" => count.0, "repeated" => count.1)).collect();
    let (rounds, repeated) = counts.values().fold((0, 0), |all, one| (all.0 + one.0, all.1 + one.1));
    let value = dict!("rounds" => rounds, "repeated" => repeated, "features" => counts.len());
    measure("rounds", "log", since, (!counts.is_empty()).then_some(value), rows)
}

fn verification(model: &Model) -> Measure {
    let results = &model.raw.verifications.results;
    let (mut firsts, mut rows, mut times, mut unknown): (HashMap<&str, bool>, _, _, _) =
        (HashMap::new(), Vec::new(), Vec::new(), 0usize);
    for one in results {
        let merge = model.brought.get(&*one.commit); // a branch that was merged is still one, whatever its name
        let branch = merge.map_or(one.branch.as_deref(), |merge| merge.branch.as_deref());
        let key = merge.map(|merge| &*merge.commit).or(branch.filter(|name| Some(*name) != model.raw.main.as_deref()));
        if let Some(key) = key {
            firsts.entry(key).or_insert(one.result == "pass");
        }
        unknown += usize::from(merge.is_none() && one.branch.is_none());
        let ended = one.from.zip(one.to).filter(|(from, to)| *to as f64 >= from.value());
        let seconds = ended.map(|(from, to)| Number::Whole(to).minus(from));
        times.extend(seconds);
        rows.push(
            dict!("commit" => &one.commit, "branch" => branch, "result" => &one.result, "at" => one.to, "seconds" => seconds),
        );
    }
    let passed = results.iter().filter(|one| one.result == "pass").count();
    let value = dict!(
        "seconds" => middle(times.into_iter()), "first" => firsts.values().filter(|passed| **passed).count(), "branches" => firsts.len(),
        "passed" => passed, "failed" => results.len() - passed, "unknown" => unknown,
    );
    let since = first(results.iter().map(|one| one.from).chain(results.iter().map(|one| one.to.map(Number::Whole))));
    measure("verification", "verifications", since, (!rows.is_empty()).then_some(value), rows)
}

fn of_merge(one: &Merged) -> Value {
    dict!("commit" => &one.merge.commit, "at" => one.merge.at, "kind" => one.kind, "features" => &one.merge.names[..])
}

fn merges(all: &[Merged], since: Option<Number>) -> Measure {
    let count = |kind: &str| all.iter().filter(|one| one.kind == kind).count();
    let value = dict!(
        "feature" => count("feature"), "amendment" => count("amendment"), "fix" => count("fix"), "other" => count("other"),
        "deduced" => all.iter().filter(|one| one.deduced).count(),
    );
    measure("merges", "git", since, (!all.is_empty()).then_some(value), all.iter().map(of_merge).collect())
}

/// The commits of each hour of the day.
fn rhythm(model: &Model, since: Option<Number>) -> Measure {
    let mut hours = [0usize; 24];
    model.raw.commits.iter().filter_map(|commit| commit.at).for_each(|at| hours[hour_of(at)] += 1);
    let all: usize = hours.iter().sum();
    let rows = hours.iter().enumerate().map(|(hour, count)| dict!("hour" => hour, "commits" => *count)).collect();
    measure("rhythm", "git", since, (all > 0).then(|| dict!("commits" => all)), rows)
}

fn agents(model: &Model, now: i64, since: Option<Number>) -> Measure {
    let (mut days, mut turns): (BTreeMap<i64, usize>, Vec<(i64, i64)>) = Default::default();
    let mut kinds: Vec<(String, usize, i64)> = Vec::new();
    let (mut all, mut unended) = (0usize, 0usize);
    for one in worked(model.raw, now) {
        let Kind::Agent { r#type, .. } = one.kind else { continue };
        let (from, end) = (one.span.from, one.span.to.unwrap_or(now));
        let ended = matches!(one.span.ended, Some("log" | "session"));
        let kind = r#type.unwrap_or_else(|| "unknown".into());
        let spent = if ended { end - from } else { 0 };
        match kinds.iter_mut().find(|(known, ..)| *known == kind) {
            Some((_, count, seconds)) => (*count, *seconds) = (*count + 1, *seconds + spent),
            None => kinds.push((kind, 1, spent)),
        }
        *days.entry(day_of(from)).or_default() += 1;
        turns.extend([(from, 1), (end.max(from + 1), -1)]);
        (all, unended) = (all + 1, unended + usize::from(!ended));
    }
    turns.sort_unstable(); // one that ends in the second in which another starts leaves first
    let most = turns.iter().scan(0, |now, (_, change)| {
        *now += change;
        Some(*now)
    });
    let value = dict!("agents" => all, "most" => most.max().unwrap_or(0), "unended" => unended);
    kinds.sort_by_key(|(_, count, _)| std::cmp::Reverse(*count));
    let days = days.iter().map(|(day, count)| dict!("day" => &written(*day), "agents" => *count));
    let kinds = kinds.iter().map(|(kind, count, seconds)| dict!("type" => kind, "agents" => *count, "seconds" => *seconds));
    measure("agents", "log", since, (all > 0).then_some(value), days.chain(kinds).collect())
}

fn requirements(model: &Model, closed: &HashSet<&str>) -> Measure {
    let (mut rows, mut tested, mut all, mut unread) = (Vec::new(), 0, 0, 0usize);
    for item in model.raw.features.iter().filter(|item| closed.contains(&*item.key)) {
        let Some(required) = item.requirements.as_ref().filter(|required| !required.is_empty()) else { continue };
        let said = item.tested.as_ref();
        let missing = required.iter().copied().filter(|number| said.is_some_and(|said| !said.contains(number)));
        (tested, all, unread) = (tested + said.map_or(0, Vec::len), all + required.len(), unread + usize::from(said.is_none()));
        let missing: Vec<u64> = missing.collect();
        rows.push(dict!("feature" => &item.key, "all" => required.len(), "tested" => said.map(Vec::len), "missing" => missing));
    }
    let value = dict!("tested" => tested, "all" => all, "unread" => unread);
    measure("requirements", "specs", None, (!rows.is_empty()).then_some(value), rows)
}

/// The fixes that came after a feature was closed.
fn escaped(moments: &Moments, merges: &[Merged], closed: &HashSet<&str>, since: Option<Number>) -> Measure {
    let paths = moments.0.iter().filter(|(key, _)| closed.contains(&**key)).flat_map(|(_, path)| path);
    let first = paths.filter(|one| one.stage == Stage::Main).filter_map(|one| one.from).min();
    let fixes = merges.iter().filter(|one| one.kind == "fix" && first.is_some_and(|first| one.merge.at > Some(first)));
    let rows: Vec<Value> =
        fixes.map(|one| dict!("commit" => &one.merge.commit, "at" => one.merge.at, "features" => &one.merge.names[..])).collect();
    let value = dict!("fixes" => rows.len(), "features" => closed.len());
    measure("escaped", "git", since, (!merges.is_empty() && first.is_some()).then_some(value), rows)
}

fn faults(model: &Model, since: Option<Number>) -> Measure {
    let runs = model.raw.events.iter().filter(|event| event.event == "faults finished");
    let runs: Vec<_> = runs.filter_map(|event| Some((event.at, event.count("caught")?, event.count("missed")?))).collect();
    let value = runs.last().map(|(_, caught, missed)| dict!("caught" => *caught, "all" => caught + missed));
    let rows = runs.iter().filter(|(_, caught, missed)| caught + missed > 0);
    let rows = rows.map(|(at, caught, missed)| dict!("at" => *at, "caught" => *caught, "all" => caught + missed)).collect();
    measure("faults", "log", since, value, rows)
}

/// All of them, in the order of the table of the design.
pub fn measures(model: &Model, moments: &Moments, now: i64) -> Vec<Measure> {
    let raw = model.raw;
    let mut all = merged(model);
    all.retain(|one| one.merge.at.is_some());
    all.sort_by_key(|one| one.merge.at);
    let closed: HashSet<&str> =
        model.present.iter().filter(|(_, one)| one.stage == Some(Stage::Main)).map(|(key, _)| *key).collect();
    let git = first_of(raw.commits.iter().map(|commit| commit.at)).or_else(|| first_of(all.iter().map(|one| one.merge.at)));
    let log = first_of(raw.events.iter().map(|event| Some(event.at)));
    let tests: BTreeSet<i64> = raw.tests.iter().map(|run| run.at).collect();
    let tests = tests.first().copied().map(Number::Whole);
    vec![
        lead(&all, git),
        approval(model, log),
        rounds(model, log),
        verification(model),
        merges(&all, git),
        rhythm(model, git),
        agents(model, now, log),
        test_time(&raw.tests, tests),
        unstable(&raw.tests, tests),
        requirements(model, &closed),
        escaped(moments, &all, &closed, git),
        faults(model, log),
    ]
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_median_of_two_goes_to_the_even_number() {
        let of = |times: &[i64]| middle(times.iter().map(|&time| Number::Whole(time)));
        assert_eq!((of(&[1, 2]), of(&[3, 2]), of(&[9, 1, 4]), of(&[])), (Some(2), Some(2), Some(4), None));
    }
}
