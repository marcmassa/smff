//! The chain of a feature: its steps in order, from the spec to the main line, with the time of each one and of each wait.
//!
//! It starts no process and opens no file: the one who asks gives the events, the tasks, the commits and the merges. What no
//! record says stays without a value, and what is taken from other facts is said to be deduced.
use std::collections::HashMap;
use std::sync::Arc;

use base::json::Value;

mod branches;
mod built;
mod next;
mod order;
mod rounds;
mod waits;
mod write;

use branches::Lines;
pub use write::{Next, Piece, Step, Wait};

/// Seconds that two times can differ and be the same moment.
const MINUTE: i64 = 60;

/// An event of the log. `feature` is the key of the one that it names, and `fields` what the table has of it.
#[derive(Clone, Copy, Debug)]
pub struct Event<'a> {
    pub event: &'a str,
    pub at: i64,
    pub feature: Option<&'a str>,
    pub fields: &'a [(&'static str, Value)],
}

impl<'a> Event<'a> {
    fn get(&self, name: &str) -> Option<&'a Value> {
        self.fields.iter().find(|(field, _)| *field == name).map(|(_, value)| value)
    }

    fn text(&self, name: &str) -> Option<&'a str> {
        self.get(name)?.text()
    }

    fn count(&self, name: &str) -> Option<usize> {
        if let Some(Value::Int(number)) = self.get(name) { usize::try_from(*number).ok() } else { None }
    }
}

/// `on` is the branch that holds it, and `merge` the merge that brought it to the main line.
#[derive(Clone, Copy, Debug)]
pub struct Commit<'a> {
    pub id: &'a str,
    pub parents: &'a [Arc<str>],
    pub at: Option<i64>,
    pub on: Option<&'a str>,
    pub merge: Option<&'a str>,
}

/// A merge into the main line. `names`: the keys of the features that it names.
#[derive(Clone, Copy, Debug)]
pub struct Merge<'a> {
    pub commit: &'a str,
    pub at: Option<i64>,
    pub tip: &'a str,
    pub branch: Option<&'a str>,
    pub names: &'a [String],
}

/// `feature`: the key of the one that its name has.
#[derive(Clone, Copy, Debug)]
pub struct Branch<'a> {
    pub name: &'a str,
    pub tip: &'a str,
    pub feature: Option<&'a str>,
}

/// What is the same for each feature of a project.
#[derive(Clone, Copy)]
pub struct Project<'a> {
    pub main: Option<&'a str>,
    /// In the order of the log.
    pub events: &'a [Event<'a>],
    pub commits: &'a [Commit<'a>],
    pub merges: &'a [Merge<'a>],
    pub branches: &'a [Branch<'a>],
    /// A merge that is not in the main line -> what it brings.
    pub sides: &'a HashMap<Arc<str>, Arc<str>>,
    /// The runs of a verification that began and whose process is not known to have ended.
    pub running: &'a [&'a str],
    /// The commits and the branches that wait for their verification.
    pub queued: &'a [&'a str],
    /// `quality_checks` of `.agents/agentic.json`.
    pub checks: Option<&'a Value>,
}

#[derive(Clone, Copy)]
pub struct Feature<'a> {
    pub key: &'a str,
    pub id: Option<&'a str>,
    pub name: Option<&'a str>,
    pub status: Option<&'a str>,
    pub sdd: bool,
    /// Its spec has an approval that still counts, and when that was committed.
    pub approved: bool,
    pub approved_at: Option<i64>,
    /// The first commit of its spec.
    pub spec_at: Option<i64>,
    /// `tasks.md`, and when each task was marked.
    pub tasks: &'a str,
    pub marks: &'a HashMap<String, Option<i64>>,
    /// The phase and the start of each agent that built it.
    pub agents: &'a [(usize, i64)],
    /// The pieces of the map, `id` and `name`, that the phase of this title touches.
    pub pieces: &'a dyn Fn(&str) -> Vec<(String, String)>,
}

/// What records a time, from the one that is most certain.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
enum Source {
    Log,
    Git,
    Deduced,
}

type When = Option<(i64, Source)>;

/// All that is asked while a chain is made.
struct Work<'a> {
    project: &'a Project<'a>,
    feature: &'a Feature<'a>,
    /// The events of this feature.
    own: Vec<Event<'a>>,
    lines: Lines<'a>,
    /// When its spec was approved for the first time and it began.
    began: Option<i64>,
}

impl<'a> Work<'a> {
    fn new(project: &'a Project<'a>, feature: &'a Feature<'a>) -> Work<'a> {
        let own: Vec<Event> = project.events.iter().filter(|one| one.feature == Some(feature.key)).copied().collect();
        let moved = |to: &str| own.iter().find(|one| one.event == "feature transitioned" && one.text("to") == Some(to));
        let began = moved("in_progress").map(|one| one.at).or(feature.approved_at);
        let lines = Lines::new(project, feature, began);
        Work { project, feature, own, lines, began }
    }

    fn of(&self, event: &str) -> impl Iterator<Item = Event<'a>> {
        self.own.iter().filter(move |one| one.event == event).copied()
    }

    fn moved(&self, to: &str) -> impl DoubleEndedIterator<Item = i64> {
        self.own.iter().filter(move |one| one.event == "feature transitioned" && one.text("to") == Some(to)).map(|one| one.at)
    }

    fn is(&self, status: &str) -> bool {
        self.feature.status == Some(status)
    }
}

/// What the page draws.
#[derive(Clone, Debug)]
pub struct Chain {
    pub steps: Vec<Step>,
    pub waits: Vec<Wait>,
    /// Seconds.
    pub work: i64,
    pub waited: i64,
    /// Of the time from the first record to the last, what is neither.
    pub unknown: i64,
    pub branches: Vec<String>,
    pub next: Option<Next>,
}

pub fn chain(project: &Project, feature: &Feature) -> Chain {
    let work = Work::new(project, feature);
    let mut steps = Vec::new();
    if feature.sdd {
        steps.extend(built::spec(&work));
    }
    let phases = built::phases(&work);
    let end = phases.iter().filter_map(|one| one.to).max();
    steps.extend(order::by_time(phases));
    steps.extend(rounds::reviews(&work, end));
    let main = rounds::main_line(&work, &steps);
    let checked = rounds::verifications(&work, &steps, &main);
    steps.extend(checked);
    steps.push(main);
    order::columns(&mut steps);
    let next = next::next(&work, &steps);
    let mut waits = waits::waits(&work, &steps);
    let [spent, waited, unknown] = waits::sums(&steps, &waits);
    order::fold(&mut steps, &mut waits);
    let mut names: Vec<String> = work.lines.names().map(str::to_string).collect();
    names.sort();
    Chain { steps, waits, work: spent, waited, unknown, branches: names, next }
}
