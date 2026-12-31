//! The rounds of review with their corrections, the verifications and the entry in the main line.
use crate::branches::Joined;
use crate::{MINUTE, Source, Step, When, Work};

/// A round of review: when it was asked for, when its findings were recorded, and whether it asks for changes.
struct Round {
    n: usize,
    from: Option<i64>,
    to: Option<i64>,
    changes: bool,
}

fn rounds(work: &Work) -> Vec<Round> {
    let mut found: Vec<Round> = Vec::new();
    let mut asked = None;
    for one in &work.own {
        let last = found.last().map_or(0, |last| last.n);
        match one.event {
            "review started" => {
                asked.get_or_insert(one.at);
            }
            "review recorded" => {
                let (from, changes) = (asked.take(), one.text("result") == Some("changes"));
                let n = one.count("round").unwrap_or(last + 1);
                match found.last_mut().filter(|last| last.n == n && from.is_none()) {
                    Some(last) => last.changes = changes, // said again
                    None => found.push(Round { n: n.max(last + 1), from, to: Some(one.at), changes }),
                }
            }
            _ => {}
        }
    }
    if let Some(from) = asked {
        let n = found.last().map_or(1, |last| last.n + 1);
        found.push(Round { n, from: Some(from), to: None, changes: false });
    }
    found
}

const LOG: fn(i64) -> (i64, Source) = |at| (at, Source::Log);

/// Each round, with the corrections that it asked for. `built` is when the last phase ended.
pub(crate) fn reviews(work: &Work, built: Option<i64>) -> Vec<Step> {
    let all = rounds(work);
    if all.is_empty() {
        return vec![Step::new("review", Some(1), if work.is("done") { "unknown" } else { "todo" })];
    }
    // Rounds that were written down one after another: the record of one does not say when it ended.
    let at_once = |place: usize| {
        let (one, next) = (&all[place], all.get(place + 1));
        next.is_some_and(|next| next.from.is_none() && one.to.zip(next.to).is_some_and(|(one, next)| next - one <= MINUTE))
    };
    let lost = (0..all.len()).filter(|&place| all[place].changes && at_once(place)).count();
    let start = all.iter().find_map(|one| one.from).or(built);
    let last = all.last().and_then(|one| one.to);
    let phases = briefs::tasks::phases(work.feature.tasks).iter().filter(|one| !briefs::tasks::closes(&one.title)).count();
    let joined = start.map(|start| groups(work.lines.joined(start, phases), last)).unwrap_or_default();
    let mut ends = joined.into_iter().filter(|_| lost > 0).collect::<Vec<_>>();
    if ends.len() != lost {
        ends.clear();
    }
    let mut ends = ends.into_iter();
    // Of what is still open in a feature that is done, nobody wrote the end.
    let going = if work.is("done") { "unknown" } else { "now" };
    let mut steps = Vec::new();
    for (place, one) in all.iter().enumerate() {
        let together = at_once(place);
        let state = if one.to.is_some() { "done" } else { going };
        steps.push(Step::new("review", Some(one.n), state).at(one.from.map(LOG), one.to.filter(|_| !together).map(LOG)));
        if one.changes {
            let next = all.get(place + 1);
            let (from, to): (When, When) = if together {
                (None, ends.next().map(|at| (at, Source::Deduced)))
            } else {
                (one.to.map(LOG), next.and_then(|next| next.from).map(LOG))
            };
            steps.push(Step::new("fix", Some(one.n), if next.is_some() { "done" } else { going }).at(from, to));
        }
    }
    steps
}

/// The end of each group of works that were side by side.
fn groups(mut all: Vec<Joined>, last: Option<i64>) -> Vec<i64> {
    all.retain(|one| last.is_none_or(|last| one.at <= last));
    all.sort_by_key(|one| one.cut);
    let mut found: Vec<i64> = Vec::new();
    for one in all {
        match found.last_mut().filter(|end| one.cut < **end) {
            Some(end) => *end = one.tip.max(*end),
            None => found.push(one.tip),
        }
    }
    found
}

/// Whether the main line took this commit.
fn taken(work: &Work, commit: &str) -> Option<i64> {
    let took = |one: &&crate::Event| {
        one.event == "merge finished" && one.text("result") == Some("merged") && one.text("commit") == Some(commit)
    };
    work.project.events.iter().find(took).map(|one| one.at)
}

/// Those since the last review, or since the last phase, up to the main line: one before is of a part of the feature.
pub(crate) fn verifications(work: &Work, before: &[Step], main: &Step) -> Vec<Step> {
    let of = |kind: &str| before.iter().filter(|one| one.kind == kind).filter_map(|one| one.to.or(one.from)).max();
    let since = of("review").or_else(|| of("phase")).unwrap_or(i64::MIN);
    let events = work.project.events;
    if !events.iter().any(|one| one.event.starts_with("verification ")) && !work.is("done") && work.project.queued.is_empty() {
        return Vec::new(); // this project does not verify its merges
    }
    let its = |one: &&crate::Event| {
        let commit = one.text("commit");
        one.event == "verification started"
            && one.at >= since
            && main.to.is_none_or(|to| one.at <= to)
            && commit.is_some_and(|commit| work.lines.has(commit))
    };
    let starts: Vec<_> = events.iter().filter(its).collect();
    let mut steps: Vec<Step> = Vec::new();
    for (place, one) in starts.iter().enumerate() {
        let (run, commit) = (one.text("run"), one.text("commit").unwrap_or_default());
        let end = events.iter().find(|end| end.event == "verification finished" && run.is_some() && end.text("run") == run);
        let state = match end.and_then(|end| end.text("result")) {
            Some("pass") => "done",
            Some("fail") => "failed",
            _ if taken(work, commit).is_some() => "done", // it was enough for the main line
            None if end.is_none() && run.is_some_and(|run| work.project.running.contains(&run)) => "now",
            _ => "unknown",
        };
        let n = (starts.len() > 1).then_some(place + 1);
        steps.push(Step::new("verify", n, state).at(Some(LOG(one.at)), end.map(|end| LOG(end.at))));
    }
    if steps.is_empty() {
        steps.push(Step::new("verify", None, if work.is("done") { "unknown" } else { "todo" }));
    }
    steps
}

/// It is there when the feature is done, or when its last review approved what was joined.
pub(crate) fn main_line(work: &Work, before: &[Step]) -> Step {
    // By its commit: older logs give the merge of a spec to its feature too.
    let last = work.lines.merges.last();
    let log = last.and_then(|last| taken(work, last.commit));
    let (reviews, phases) = (|one: &&Step| one.kind == "review", |one: &&Step| one.kind == "phase");
    let review = before.iter().rfind(reviews).filter(|one| one.state == "done").and_then(|one| one.to);
    let open = before.iter().any(|one| one.kind == "fix" && one.to.is_none() && one.state == "now");
    let built = before.iter().filter(phases).all(|one| one.state == "done");
    let when = log.map(LOG).or(last.and_then(|one| one.at).map(|at| (at, Source::Git)));
    let after = built && !open && review.zip(when).is_some_and(|(review, (at, _))| at >= review);
    if work.is("done") {
        let said = when.or_else(|| work.moved("done").next_back().map(|at| (at, Source::Deduced)));
        return Step::new("main", None, "done").at(said, said);
    }
    let when = when.filter(|_| after);
    Step::new("main", None, if when.is_some() { "done" } else { "todo" }).at(when, when)
}
