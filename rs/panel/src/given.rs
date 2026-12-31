//! What each sub-agent was given: its short title, the tasks of its phase with the time of each mark, and the pieces of the map
//! where it works. What is not recorded stays without a value.
use std::collections::{BTreeSet, HashMap};
use std::sync::Arc;

use briefs::tasks::{heading, phases};

use crate::agents::{HANDED, Kind, Task, Worked};
use crate::chars::is_word;
use crate::files::{MANIFEST, is_there, join, load, plain_path, real, responds, text_of};
use crate::json::{Object, Value};
use crate::named::Named;
use crate::panel_git::run;
use crate::project_map::Maps;
use crate::raw::{Feature, Raw};
use crate::read::folders_of;
use crate::record::record;
use crate::refs::Id;
use crate::sync::{locked, within};
use crate::text::{clean_to, decoded, lines, strip};
#[path = "chained.rs"]
mod chained;

/// Seconds that the answer waits for what the agents of a project were given.
const SECONDS: u64 = 5;
/// Tasks of a phase, and characters of each one.
const TASKS: usize = 40;
const TEXT: usize = 200;
/// Paths of the line *Owns*.
const PATHS: usize = 200;

record! {
    Place { id: String, name: String }
}

record! {
    Todo { text: String, done: bool, at: Option<i64> }
}

record! {
    /// `of`: how many phases there are. `source`: `log` when its event or its kept title says the phase, or else `deduced`.
    Tasks { phase: usize, of: usize, title: String, source: &'static str, list: Vec<Todo> }
}

#[derive(Clone, Debug, Default)]
pub struct Given {
    title: Option<String>,
    places: Vec<Place>,
    source: Option<&'static str>,
    tasks: Option<Tasks>,
}

impl Given {
    pub fn put(&self, object: &mut Object) {
        object.put("given", &self.title).put("pieces", &self.places).put("pieces_source", &self.source).put("tasks", &self.tasks);
    }
}

/// Task -> the time of the commit that marked it, or None for one whose last mark was taken away.
type Times = HashMap<String, Option<i64>>;
/// No task has this name: the time of the first commit of the file.
const FIRST: &str = "";
/// Worktree and file of tasks -> the times up to a commit.
pub type Marks = HashMap<(String, String), (Id, Arc<Times>)>;
/// Project and feature -> what was already looked at in this answer.
type Of<'a, T> = HashMap<(&'a str, &'a str), T>;
pub type Raws = HashMap<String, Arc<Raw>>;

/// `tasks.md` of a feature, where it works.
#[derive(Debug, Default)]
struct Spec {
    text: String,
    times: Arc<Times>,
}

impl Maps {
    /// What each of these was given, in their order. A project that does not answer in time gives none.
    pub fn given(self: &Arc<Self>, raws: &Arc<Raws>, root: &str, agents: &[Worked]) -> Vec<Given> {
        if !agents.iter().any(Worked::is_agent) || !responds(root) {
            return Vec::new();
        }
        let (own, raws, home, agents) = (Arc::clone(self), Arc::clone(raws), root.to_string(), agents.to_vec());
        within(&format!("given {root}"), SECONDS, move || own.each(&raws, &home, &agents)).unwrap_or_default()
    }

    fn each(&self, raws: &Raws, root: &str, agents: &[Worked]) -> Vec<Given> {
        let Some(log) = raws.get(root) else { return Vec::new() };
        let (titles, named) = (titles(log), Named::new(&log.features));
        let (mut specs, mut changed): (Of<Option<Spec>>, Of<BTreeSet<String>>) = Default::default();
        let mut graphs = HashMap::new();
        let title = |one: &Worked| match &one.kind {
            Kind::Agent { id, .. } => titles.get(&(one.cli.clone(), one.session.clone(), id.clone())).cloned(),
            _ => None,
        };
        let told: Vec<_> = agents.iter().map(title).collect();
        let phases = agents.iter().zip(&told).map(|(one, title)| phase(one, title.as_deref(), log, &named));
        let phases = alone(agents, phases.collect());
        let one = |(place, one): (usize, &Worked)| {
            let mut given = Given { title: told[place].clone(), ..Given::default() };
            let Worked { kind: Kind::Agent { task, .. }, home, .. } = one else { return given };
            let raw = home.as_ref().and_then(|home| raws.get(home)).unwrap_or(log);
            let feature = task.feature.as_ref().and_then(|key| raw.features.iter().find(|one| one.key == *key));
            let Some(feature) = feature else { return given };
            let key = (raw.root.as_str(), feature.key.as_str());
            let mut owns = Vec::new();
            if let Some((phase, said)) = phases[place]
                && let Some(spec) = specs.entry(key).or_insert_with(|| self.spec(raw, feature))
            {
                given.tasks = spec.tasks(phase, if said { "log" } else { "deduced" });
                owns = given.tasks.as_ref().map(|tasks| spec.owns(&raw.root, &tasks.title)).unwrap_or_default();
            }
            let Some(graph) = graphs.entry(raw.root.as_str()).or_insert_with(|| self.graph(&raw.root).ok()).as_deref() else {
                return given;
            };
            let mut ids = graph.owned(owns.iter().map(String::as_str));
            given.source = Some("declared");
            if owns.is_empty() {
                let files = changed.entry(key).or_insert_with(|| self.changed(raw, feature));
                (ids, given.source) = (graph.pieces(files.iter().map(String::as_str)), Some("deduced"));
            }
            given.source = given.source.filter(|_| !ids.is_empty());
            given.places = places(graph, &ids);
            given
        };
        agents.iter().enumerate().map(one).collect()
    }

    fn spec(&self, raw: &Raw, feature: &Feature) -> Option<Spec> {
        let (tree, name) = (feature.spec_in.as_ref()?, format!("{}/tasks.md", feature.spec.as_ref()?));
        let text = text_of(&join(tree, &name), &folders_of(&raw.worktrees)).ok()?;
        let head = raw.worktrees.iter().find(|one| one.path == *tree).and_then(|one| one.head.clone());
        let times = head.map(|head| self.times(tree, name, head)).unwrap_or_default();
        Some(Spec { text, times })
    }

    fn times(&self, tree: &str, name: String, head: Id) -> Arc<Times> {
        let key = (tree.to_string(), name);
        if let Some((_, times)) = locked(&self.marks).get(&key).filter(|(of, _)| *of == head) {
            return times.clone();
        }
        let quiet = ["--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", "--max-count=500", "--format=%x00%ct"];
        let args = [&["log", "-p", "-U0"], &quiet[..], &[&head, "--", &key.1]].concat();
        let Ok(said) = run(tree, &args) else { return Arc::default() };
        let times = Arc::new(times(&decoded(&said)));
        let mut kept = locked(&self.marks);
        if kept.len() >= PATHS {
            kept.clear();
        }
        kept.insert(key, (head, times.clone()));
        times
    }
}

/// The pieces with these identifiers, in the order of the map.
fn places(graph: &map::Graph, ids: &BTreeSet<&str>) -> Vec<Place> {
    let pieces = graph.answer().get("pieces").and_then(|all| all.list()).unwrap_or_default();
    let word = |piece: &Value, name| piece.get(name).and_then(|said| said.text()).unwrap_or_default().to_string();
    let all = pieces.iter().map(|piece| Place { id: word(piece, "id"), name: word(piece, "name") });
    all.filter(|place| ids.contains(place.id.as_str())).collect()
}

/// Only of a project that has `insight`: what one that took it away left behind is not shown.
fn titles(raw: &Raw) -> std::collections::BTreeMap<(String, String, String), String> {
    let manifest = load(&join(&raw.root, MANIFEST), &[real(&raw.root)]).ok();
    let has = crate::catalogue::of_program(&raw.root, Some("insight")) == Some(true);
    raw.log.as_ref().filter(|_| has).map(|log| activity::titles(log, manifest.as_ref())).unwrap_or_default()
}

/// Words that a title can have before the phase that it gives.
const GIVES: &str = " the of la de build implement finish fix correct do haz implementa construye termina corrige arregla ";

/// The phase that a title gives as its own task: `Phase 5a` and `Haz la fase 5` do, but not what only speaks of a phase, nor what
/// names another feature. `own` and `all` are identifiers of features, `name` that of its own, and `others` all their names: one of a
/// single word is also a common word, so it counts only after `of`.
fn said<'a>(
    title: &str,
    own: &str,
    name: Option<&str>,
    all: impl Iterator<Item = &'a str> + Clone,
    others: &[&'a str],
) -> Option<usize> {
    let lower = |text: &str| text.to_lowercase();
    let (title, own, name) = (lower(title), lower(own), name.map(lower));
    let number = |text: &str| text.split(|one: char| !one.is_ascii_digit()).next()?.parse::<usize>().ok();
    // Whether a word is an identifier with the form of those of the project, and of this feature.
    let its = |word: &str| {
        all.clone().find_map(|id| {
            let id = lower(id);
            let form = id.trim_end_matches(|one: char| one.is_ascii_digit());
            let of = |text: &str| number(text.strip_prefix(form).filter(|_| !form.is_empty())?);
            of(word).map(|found| of(&own) == Some(found))
        })
    };
    let words = title.split(|one: char| !is_word(one) && one != '-').filter(|word| !word.is_empty());
    let other = |(before, word): (&str, &str)| {
        let named = |one: &str| lower(one) == word && word != own && name.as_deref() != Some(word);
        (word.contains('-') || matches!(before, "of" | "de")) && all.clone().chain(others.iter().copied()).any(named)
    };
    let pairs = [""].into_iter().chain(words.clone()).zip(words.clone());
    if words.clone().any(|word| its(word) == Some(false)) || pairs.into_iter().any(other) {
        return None;
    }
    let before = |word: &&str| its(word).is_some() || name.as_deref() == Some(word) || GIVES.contains(&format!(" {word} "));
    let mut words = words.skip_while(before);
    let first = words.next()?;
    let rest = first.strip_prefix("phase").or_else(|| first.strip_prefix("fase"))?.trim_start_matches('-');
    number(if rest.is_empty() { words.next()? } else { rest })
}

/// The phase of an agent, and whether it is said: by its event, or else by its title. A review and a spec have none.
fn phase(one: &Worked, title: Option<&str>, log: &Raw, named: &Named) -> Phase {
    let Kind::Agent { task, source, .. } = &one.kind else { return None };
    if matches!(task.work, Some("review" | "spec")) {
        return None;
    }
    let event = task.phase.filter(|_| *source == Some("log")).and_then(|phase| usize::try_from(phase).ok());
    let title = || {
        let own = log.features.iter().find(|one| Some(&one.key) == task.feature.as_ref())?;
        let id = |one: &'_ Feature| -> String { one.id.as_ref().unwrap_or(&one.key).clone() };
        let all: Vec<String> = log.features.iter().map(id).collect();
        let names: Vec<&str> = log.features.iter().filter_map(|one| one.name.as_deref()).collect();
        said(title?, &id(own), own.name.as_deref(), all.iter().map(String::as_str), &names)
    };
    let known = event.or_else(title);
    Some((known.or_else(|| phase_of(task, one.span.from, log, named))?, known.is_some()))
}

/// A phase, and whether the event or the title of its agent says it.
type Phase = Option<(usize, bool)>;

/// The phases, but those that are only deduced and that another agent of the same session would have at the same time: nobody
/// knows whose it is.
fn alone(agents: &[Worked], phases: Vec<Phase>) -> Vec<Phase> {
    let meet = |one: &Worked, other: &Worked| {
        let before = |one: &Worked, other: &Worked| other.span.to.is_none_or(|to| one.span.from < to);
        one.cli == other.cli
            && one.session == other.session
            && one.feature() == other.feature()
            && before(one, other)
            && before(other, one)
    };
    let shared = |place: usize, phase: usize| {
        let mut others = agents.iter().zip(&phases).enumerate().filter(|(other, _)| *other != place);
        others.any(|(_, (other, its))| its.is_some_and(|its| its.0 == phase) && meet(&agents[place], other))
    };
    let one = |(place, one): (usize, &Phase)| one.filter(|(phase, said)| *said || !shared(place, *phase));
    phases.iter().enumerate().map(one).collect()
}

/// The phase that was handed out. An agent whose event names its feature has none, so it is the last one of that feature that was
/// handed out just before it started.
fn phase_of(task: &Task, from: i64, log: &Raw, named: &Named) -> Option<usize> {
    let handed = || {
        let near = log.events.iter().rev().filter(|one| one.event == "phase checked" && (from - HANDED..=from).contains(&one.at));
        let mut near = near.filter(|one| named.key(one.feature.as_deref()) == task.feature.as_deref());
        near.next().filter(|one| matches!(one.text("result"), Some("build" | "checks_failed")))?.count("phase")
    };
    usize::try_from(task.phase.or_else(handed)?).ok()
}

impl Spec {
    fn tasks(&self, phase: usize, source: &'static str) -> Option<Tasks> {
        let all = phases(&self.text);
        let one = all.get(phase.checked_sub(1)?)?;
        let same = |id: &str| all.iter().flat_map(|phase| &phase.tasks).filter(|task| task.id == id).count();
        let list = one.tasks.iter().take(TASKS).map(|task| {
            // With two of one name, nobody knows whose mark it was.
            let at = self.times.get(&task.id).copied().flatten().filter(|_| task.done && same(&task.id) == 1);
            Todo { text: clean_to(strip(&plain(&task.text)), TEXT), done: task.done, at }
        });
        Some(Tasks {
            phase,
            of: all.iter().filter(|one| !briefs::tasks::closes(&one.title)).count().max(phase),
            title: clean_to(&one.title, TEXT),
            source,
            list: list.collect(),
        })
    }

    /// The paths between quotes of the line *Owns* of a phase, which can go on in the next ones.
    fn owns(&self, root: &str, title: &str) -> Vec<String> {
        let mut inside =
            lines(&self.text).skip_while(|line| heading(line).is_none_or(|one| clean_to(one, TEXT) != title)).skip(1);
        let owns = |line: &&str| line.trim_start_matches(['*', '_', '>', '-', ' ']).starts_with("Owns");
        let Some(first) = inside.by_ref().take_while(|line| heading(line).is_none()).find(owns) else { return Vec::new() };
        let more = inside.take_while(|line| !strip(line).is_empty() && phases(line).is_empty() && heading(line).is_none());
        let said = [first].into_iter().chain(more).collect::<Vec<_>>().join(" ");
        // A name without a folder can be short for a file of the one that was named before.
        let known = |path: &&str| path.find('/').is_some_and(|at| at > 0) || plain_path(path) && is_there(&join(root, path));
        said.split('`').skip(1).step_by(2).filter(known).take(PATHS).map(str::to_string).collect()
    }
}

/// From the newest commit to the oldest: the first one that changed the mark of a task says when it was made.
fn times(said: &str) -> Times {
    let mut found = Times::new();
    for commit in said.split('\0').skip(1) {
        let (at, rest) = commit.split_once('\n').unwrap_or((commit, ""));
        let marks = |sign: char| {
            let each = lines(rest).filter_map(move |line| phases(line.strip_prefix(sign)?).pop()?.tasks.pop());
            each.map(|task| (task.id, task.done)).collect::<HashMap<_, _>>()
        };
        let before = marks('-');
        for (id, done) in marks('+') {
            if done != before.get(&id).copied().unwrap_or(false) {
                found.entry(id).or_insert_with(|| at.parse().ok().filter(|_| done));
            }
        }
        found.insert(FIRST.into(), at.parse().ok());
    }
    found
}

/// Without the marks of Markdown; what is between quotes stays as it is.
fn plain(text: &str) -> String {
    let mut found = String::new();
    for (place, part) in text.split('`').enumerate() {
        let mut before = ' ';
        let mut rest = part.chars().peekable();
        while let Some(one) = rest.next() {
            let joins = one == '_' && is_word(before) && rest.peek().is_some_and(|next| is_word(*next));
            if place % 2 == 1 || !matches!(one, '*' | '_') || joins {
                found.push(one);
            }
            before = if one == '_' && !joins { ' ' } else { one };
        }
    }
    found
}

#[cfg(test)]
#[path = "../tests/unit/given.rs"]
mod tests;
