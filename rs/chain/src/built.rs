//! The spec of a feature, its approval and its phases.
use std::collections::HashSet;

use base::json::Value;
use base::text::clean_to;
use briefs::tasks::{Phase, closes, phases as read};

use crate::{Piece, Source, Step, When, Work};

/// Characters of a title, as `given.rs` of the panel cuts it.
const TITLE: usize = 200;
const LOG: fn(i64) -> (i64, Source) = |at| (at, Source::Log);
const DEDUCED: fn(i64) -> (i64, Source) = |at| (at, Source::Deduced);

/// The spec and its approval.
pub(crate) fn spec(work: &Work) -> [Step; 2] {
    let waits = work.is("spec_ready");
    // One that went back to its spec waits for another approval.
    let limit = if waits { i64::MAX } else { work.began.unwrap_or(i64::MAX) };
    let ready = work.moved("spec_ready").rfind(|at| *at <= limit);
    let said = work.of("approval recorded").find(|one| ready.is_none_or(|ready| one.at >= ready)).map(|one| LOG(one.at));
    let approved = said.filter(|_| !waits || work.feature.approved);
    let approved = approved.or(work.feature.approved_at.filter(|_| work.feature.approved).map(|at| (at, Source::Git)));
    let first = work.of("spec checked").next().map(|one| one.at).into_iter().chain(work.feature.spec_at).min();
    let begins = work.of("spec started").next().map(|one| LOG(one.at)).or(first.map(DEDUCED));
    let pending = work.is("pending") || work.feature.status.is_none();
    let spec = if !pending || ready.is_some() {
        "done"
    } else if begins.is_some() {
        "now"
    } else {
        "todo"
    };
    let begun = !pending && !waits;
    let approval = match (approved.is_some() || work.feature.approved, waits, begun) {
        (true, ..) => "done",
        (_, true, _) => "now",
        (_, _, true) => "unknown",
        _ => "todo",
    };
    let ready = ready.map(LOG);
    [Step::new("spec", None, spec).at(begins, ready), Step::new("approval", None, approval).at(ready, approved)]
}

/// Whether the project has some check for a phase.
fn declared(checks: Option<&Value>) -> bool {
    let of = |one: &Value| {
        one.get("when").and_then(Value::list).is_some_and(|all| all.iter().any(|when| when.text() == Some("phase")))
    };
    checks.and_then(Value::list).is_some_and(|all| all.iter().any(of))
}

/// What the log says of a phase.
#[derive(Default)]
struct Told {
    built: Option<i64>,
    failed: Option<(i64, Vec<String>)>,
    passed: Option<i64>,
    /// After its checks failed another phase was handed out, or none was left.
    left: bool,
}

fn told(work: &Work, n: usize) -> Told {
    let mut said = Told::default();
    for one in work.of("phase checked") {
        let phase = one.count("phase");
        match one.text("result") {
            Some("build") if phase == Some(n) => {
                said.built.get_or_insert(one.at);
                said.passed = None; // it was opened again, and the last pass counts
            }
            Some("checks_failed") if phase == Some(n) => {
                let names = one.get("failed_checks").and_then(Value::list).unwrap_or_default();
                said.failed = Some((one.at, names.iter().filter_map(Value::text).map(str::to_string).collect()));
                (said.passed, said.left) = (None, false);
            }
            Some("pass") if phase == Some(n) => (said.passed, said.failed) = (Some(one.at), None),
            Some("build") if phase > Some(n) => said.left = true,
            Some("done") => said.left = true,
            _ => {}
        }
    }
    said
}

/// When the last task of a phase was marked: known only if each one is.
fn marked(work: &Work, phase: &Phase, twice: &HashSet<&str>) -> Option<i64> {
    let of = |id: &str| work.feature.marks.get(id).copied().flatten().filter(|_| !twice.contains(id));
    let times: Option<Vec<i64>> = phase.tasks.iter().filter(|task| !phase.delivers(task)).map(|task| of(&task.id)).collect();
    times?.into_iter().max()
}

pub(crate) fn phases(work: &Work) -> Vec<Step> {
    let all = read(work.feature.tasks);
    let (mut seen, mut twice) = (HashSet::new(), HashSet::new());
    for task in all.iter().flat_map(|phase| &phase.tasks).filter(|task| !seen.insert(task.id.as_str())) {
        twice.insert(task.id.as_str());
    }
    let declared = declared(work.project.checks);
    let each = all.iter().enumerate().filter(|(_, phase)| !closes(&phase.title));
    each.map(|(place, phase)| {
        let mut step = one(work, place + 1, phase, marked(work, phase, &twice));
        step.checks = step.checks.or(if declared { None } else { Some("none") });
        step
    })
    .collect()
}

fn one(work: &Work, n: usize, phase: &Phase, marked: Option<i64>) -> Step {
    let (said, branches) = (told(work, n), work.lines.of_phase(n));
    let done = phase.tasks.iter().filter(|task| task.done).count();
    let whole = said.passed.is_some() || phase.tasks.iter().all(|task| task.done || phase.delivers(task));
    let fails = said.failed.is_some() && !said.left;
    // A mark that was made when the review had begun says that something was left, and not that the phase lasted until then.
    let review = work.of("review started").next().map(|one| one.at);
    let marked = marked.filter(|at| review.is_none_or(|review| *at <= review));
    let tip = branches.and_then(|(_, tip)| tip);
    let ends: When = match (whole && !fails, said.passed) {
        (false, _) => None,
        (_, Some(at)) => Some(LOG(at)),
        _ => marked.or(tip).map(DEDUCED),
    };
    let before = |at: &i64| ends.is_none_or(|(end, _)| *at <= end);
    // An order that came when there was work already says nothing of its beginning.
    let marks = phase.tasks.iter().filter_map(|task| work.feature.marks.get(&task.id).copied().flatten());
    let early = marks.chain(tip.filter(|_| whole)).min();
    let first = |at: &i64| before(at) && early.is_none_or(|early| *at <= early);
    let agents: Vec<i64> = work.feature.agents.iter().filter(|(phase, _)| *phase == n).map(|(_, at)| *at).collect();
    let cut = || branches.filter(|(_, tip)| !whole || tip.is_some()).map(|(cut, _)| cut);
    let deduced = || agents.iter().copied().min().filter(before).or_else(|| cut().filter(before)).map(DEDUCED);
    let begins = said.built.filter(first).map(LOG).or_else(deduced);
    let state = match (fails, whole, begins.is_some() || done > 0) {
        (true, ..) => "failed",
        (_, true, _) => "done",
        _ if work.is("done") => "unknown",
        (.., true) => "now",
        _ => "todo",
    };
    let title = clean_to(&phase.title, TITLE);
    let pieces = (work.feature.pieces)(&title).into_iter().map(|(id, name)| Piece { id, name }).collect();
    Step {
        title: Some(title),
        tasks: Some([done, phase.tasks.len()]),
        pieces,
        agents: Some(agents.len()).filter(|count| *count > 0),
        checks: if fails { Some("failed") } else { said.passed.map(|_| "pass") },
        failed: said.failed.filter(|_| fails).map(|(_, names)| names).unwrap_or_default(),
        ..Step::new("phase", Some(n), state)
    }
    .at(begins, ends)
}
