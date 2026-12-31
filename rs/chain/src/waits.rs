//! The time between the steps, and what it waited for.
use std::collections::HashMap;

use crate::{Event, MINUTE, Step, Wait, Work};

/// Seconds that work without an end can last.
const LIMIT: i64 = 12 * 3600;

pub(crate) fn waits(work: &Work, steps: &[Step]) -> Vec<Wait> {
    let mut found = Vec::new();
    let busy = Busy::new(work.project.events);
    // The step that ended last of all the earlier ones. An approval without a beginning does not say what came before it.
    let mut before: Option<(&Step, i64)> = None;
    // Whether the end of the column before is known, and that of every phase.
    let (mut known, mut built) = (true, true);
    for column in steps.chunk_by(|one, other| one.column == other.column) {
        let from = column.iter().map(|one| one.from).min().flatten();
        if let (Some((last, end)), Some(from)) = (before.filter(|_| known && (built || column[0].kind != "phase")), from)
            && from - end > MINUTE
        {
            let whom = match column[0].kind {
                "approval" => Some("person"),
                _ if work.of("approval recorded").any(|one| one.at == from) => Some("person"),
                "verify" if turn(work.project.events, end, from) => Some("turn"),
                _ => busy.nobody(end, from).then_some("nobody"),
            };
            found.push(Wait { after: last.id.clone(), seconds: Some(from - end), whom });
        }
        if let [one] = column
            && one.kind == "approval"
            && one.from.is_some()
        {
            // All the time of an approval is a wait for who approves.
            let seconds = one.from.zip(one.to).map(|(from, to)| to - from);
            if one.state == "now" || seconds.is_some_and(|seconds| seconds > MINUTE) {
                found.push(Wait { after: "spec".into(), seconds, whom: Some("person") });
            }
        }
        known = column.iter().all(|one| one.to.is_some());
        built &= known || column[0].kind != "phase";
        let ends = column.iter().filter_map(|one| Some((one, one.to?)));
        for (one, end) in ends {
            before = match before {
                Some((last, latest)) if vague(one) || latest > end && !vague(last) => before,
                _ => Some((one, end)),
            };
        }
    }
    let waits = |one: &Step| one.kind == "verify" && one.state == "todo";
    let queued = || work.project.queued.iter().any(|one| work.lines.has(one) || work.lines.names().any(|name| name == *one));
    if let Some(place) = steps.iter().position(waits).filter(|_| queued())
        && let Some(last) = steps[..place].iter().rfind(|one| one.to.is_some())
    {
        found.push(Wait { after: last.id.clone(), seconds: None, whom: Some("turn") });
    }
    found
}

/// Whether another verification had the turn, and left it to the one that begins.
fn turn(events: &[Event], from: i64, to: i64) -> bool {
    let left = |one: &&Event| one.event == "verification finished" && (to - MINUTE..=to).contains(&one.at) && one.at > from;
    events.iter().any(|one| left(&one))
}

/// An approval whose beginning is not recorded.
fn vague(one: &Step) -> bool {
    one.kind == "approval" && one.from.is_none()
}

/// The seconds of work, those of wait, and those that no record explains: together, all from the first record to the last. What was
/// at the same time counts once, and as work before as a wait; what goes on counts up to the last record.
pub(crate) fn sums(steps: &[Step], waits: &[Wait]) -> [i64; 3] {
    let mut times: Vec<i64> = steps.iter().flat_map(|one| [one.from, one.to]).flatten().collect();
    times.sort_unstable();
    let last = times.last().copied();
    let spans = |approval: bool| {
        let some = steps.iter().filter(move |one| (one.kind == "approval") == approval);
        some.filter_map(|one| one.from.zip(one.to.or(last.filter(|_| one.goes_on()))))
    };
    let waited = waits.iter().filter_map(|wait| {
        let from = steps.iter().find(|one| one.id == wait.after)?.to?;
        Some((from, from + wait.seconds?))
    });
    let (work, waited): (Vec<_>, Vec<_>) = (spans(false).collect(), spans(true).chain(waited).collect());
    let mut found = [0; 3];
    for pair in times.windows(2) {
        let has = |all: &[(i64, i64)]| all.iter().any(|(from, to)| *from <= pair[0] && pair[1] <= *to);
        let place = if has(&work) { 0 } else { 2 - usize::from(has(&waited)) };
        found[place] += pair[1] - pair[0];
    }
    found
}

/// When some session or some agent was at work.
struct Busy {
    spans: Vec<(i64, i64)>,
    first: Option<i64>,
}

impl Busy {
    fn new(events: &[Event]) -> Busy {
        let mut open: HashMap<(&str, &str), i64> = HashMap::new();
        let (mut spans, mut first) = (Vec::new(), None);
        for one in events {
            let Some(session) = one.text("session") else { continue };
            let key = (session, if one.event.starts_with("agent ") { one.text("id").unwrap_or_default() } else { "" });
            match one.event {
                "turn started" | "agent started" => {
                    first.get_or_insert(one.at);
                    open.entry(key).or_insert(one.at);
                }
                "turn finished" | "agent finished" => spans.extend(open.remove(&key).map(|from| (from, one.at))),
                "session finished" => {
                    open.retain(|(its, _), from| {
                        if *its == session {
                            spans.push((*from, one.at.min(*from + LIMIT)));
                        }
                        *its != session
                    });
                }
                _ => {}
            }
        }
        spans.extend(open.into_values().map(|from| (from, from + LIMIT)));
        Busy { spans, first }
    }

    /// Only where the log tells who works: nothing is said of the time before.
    fn nobody(&self, from: i64, to: i64) -> bool {
        self.first.is_some_and(|first| first <= from)
            && self.spans.iter().all(|(began, ended)| ended.min(&to) - began.max(&from) <= MINUTE)
    }
}
