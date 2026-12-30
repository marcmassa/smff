//! The measures of the runs of the tests that a log has: how long they take, and which ones are not stable.
use std::collections::{BTreeMap, BTreeSet, HashSet};
use std::sync::Arc;

use crate::events::{Event, Number};
use crate::json::Value;
use crate::measures::{Measure, measure};
use crate::values::dict;

const SLOWEST: usize = 10;

fn number(value: &Value) -> Option<Number> {
    match value {
        Value::Int(number) => Some(Number::Whole(*number)),
        Value::Float(number) => Some(Number::Part(*number)),
        _ => None,
    }
}

/// The sum of some times to the thousandth, whole when they all are.
fn sum(times: impl Iterator<Item = Number>) -> Number {
    match times.fold(Number::Whole(0), Number::plus) {
        Number::Part(all) => Number::Part(format!("{all:.3}").parse().unwrap_or(all)),
        whole => whole,
    }
}

/// The last run of each suite, in the order in which each one was first run.
pub fn last_runs(tests: &[Arc<Event>], is_whole: impl Fn(&Event) -> bool) -> Vec<(&str, &Event)> {
    let mut found: Vec<(&str, &Event)> = Vec::new();
    for run in tests.iter().filter(|run| is_whole(run)) {
        let Some(suite) = run.text("suite") else { continue };
        match found.iter_mut().find(|(known, _)| *known == suite) {
            Some((_, last)) => *last = run,
            None => found.push((suite, run)),
        }
    }
    found
}

fn field(run: &Event, name: &str) -> Value {
    run.get(name).cloned().unwrap_or(Value::Null)
}

pub fn test_time(tests: &[Arc<Event>], since: Option<Number>) -> Measure {
    let is_timed = |run: &Event| run.text("suite").is_some() && run.seconds().is_some();
    let last = last_runs(tests, is_timed);
    let mut rows: Vec<Value> = tests
        .iter()
        .filter(|run| is_timed(run))
        .map(|run| {
            dict!("suite" => field(run, "suite"), "at" => run.at, "seconds" => field(run, "seconds"), "tests" => field(run, "tests"),
                "failed" => field(run, "failed"), "skipped" => field(run, "skipped"))
        })
        .collect();
    let slowest = last.iter().flat_map(|(suite, run)| {
        let each = run.get("slowest").and_then(Value::list).unwrap_or_default().iter();
        each.filter_map(|one| Some((number(one.list()?.get(1)?)?, *suite, one.list()?.first()?.text()?)))
    });
    let mut slow: Vec<(Number, &str, &str)> = slowest.collect();
    slow.sort_by(|one, two| two.0.value().total_cmp(&one.0.value()).then_with(|| (one.1, one.2).cmp(&(two.1, two.2))));
    slow.truncate(SLOWEST);
    let value = dict!(
        "seconds" => sum(last.iter().filter_map(|(_, run)| run.seconds())), "suites" => last.len(),
        "slowest" => sum(slow.iter().map(|one| one.0)),
    );
    let known = !rows.is_empty();
    rows.extend(slow.iter().map(|(seconds, suite, test)| dict!("suite" => *suite, "test" => *test, "seconds" => *seconds)));
    measure("test_time", "log", since, known.then_some(value), rows)
}

/// A run whose failures are all known.
struct Run<'a> {
    at: i64,
    failures: BTreeSet<&'a str>,
    /// It names every test that failed.
    is_whole: bool,
}

/// How many times a test failed and passed in the same code, and when it last failed.
#[derive(Default)]
struct Row {
    failed: usize,
    passed: usize,
    at: i64,
}

/// The tests that a run tells and another denies. Two runs compare only when they ran the same tests of the same code: the same
/// tree, and as many tests and skipped.
pub fn unstable(tests: &[Arc<Event>], since: Option<Number>) -> Measure {
    let mut groups: BTreeMap<(&str, &str, i64, i64), Vec<Run>> = BTreeMap::new();
    for run in tests {
        let key = (|| Some((run.text("suite")?, run.text("tree")?, run.count("tests")?, run.count("skipped")?)))();
        let said = key.zip(run.count("failed")).zip(run.get("failures").and_then(Value::list));
        let Some(((key, failed), names)) = said else { continue };
        let is_whole = failed <= names.len() as i64;
        groups.entry(key).or_default().push(Run {
            at: run.at,
            failures: names.iter().filter_map(Value::text).collect(),
            is_whole,
        });
    }
    let (mut rows, compared): (BTreeMap<(&str, &str), Row>, _) =
        (BTreeMap::new(), groups.values().filter(|runs| runs.len() > 1).count());
    for ((suite, ..), runs) in &groups {
        for test in runs.iter().flat_map(|run| &run.failures).copied().collect::<HashSet<_>>() {
            let failed = runs.iter().filter(|run| run.failures.contains(test));
            let passed = runs.iter().filter(|run| run.is_whole && !run.failures.contains(test)).count();
            if passed > 0 {
                let row = rows.entry((suite, test)).or_default();
                row.at = failed.clone().map(|run| run.at).fold(row.at, i64::max);
                (row.failed, row.passed) = (row.failed + failed.count(), row.passed + passed);
            }
        }
    }
    let value = dict!("tests" => rows.len(), "compared" => compared);
    let mut rows: Vec<_> = rows.into_iter().collect();
    rows.sort_by_key(|(_, row)| std::cmp::Reverse(row.failed));
    let row = |((suite, test), row): ((&str, &str), Row)| dict!("suite" => suite, "test" => test, "failed" => row.failed, "passed" => row.passed, "at" => row.at);
    measure("unstable", "log", since, (compared > 0).then_some(value), rows.into_iter().map(row).collect())
}
