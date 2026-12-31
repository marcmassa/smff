//! The place of each step: what was at the same time shares a column, and what ended long ago becomes one step.
use crate::{MINUTE, Source, Step, Wait};

/// Steps that are drawn one by one.
const MOST: usize = 60;

/// The phases by their time. One without it goes after the one before it, and one that did not begin, last.
pub(crate) fn by_time(steps: Vec<Step>) -> Vec<Step> {
    let mut last = i64::MIN;
    let mut keyed: Vec<_> = steps
        .into_iter()
        .map(|one| {
            let at = match one.state {
                "todo" => i64::MAX,
                "now" => one.from.unwrap_or(i64::MAX - 1),
                _ => one.from.or(one.to).unwrap_or(last),
            };
            if at < i64::MAX - 1 {
                last = at;
            }
            (at, one)
        })
        .collect();
    keyed.sort_by_key(|(at, one)| (*at, one.n));
    keyed.into_iter().map(|(_, one)| one).collect()
}

/// Two phases that were together for more than a minute share a column.
pub(crate) fn columns(steps: &mut [Step]) {
    let (mut column, mut until) = (0, None);
    for (place, one) in steps.iter_mut().enumerate() {
        let end = if one.goes_on() { Some(i64::MAX) } else { one.to };
        let span = one.from.zip(end).filter(|_| one.kind == "phase");
        let shares = span.zip(until).is_some_and(|((from, end), until): (_, i64)| end.min(until).saturating_sub(from) > MINUTE);
        if place > 0 && !shares {
            (column, until) = (column + 1, None);
        }
        one.column = column;
        until = until.max(span.map(|(_, end)| end));
    }
}

/// With more than `MOST` steps, the phases that ended are one, and so are the rounds: each one opens.
pub(crate) fn fold(steps: &mut Vec<Step>, waits: &mut Vec<Wait>) {
    for kinds in [&["phase"][..], &["review", "fix"], &["verify"]] {
        if steps.len() <= MOST {
            return;
        }
        let open: Vec<usize> = steps
            .iter()
            .filter(|one| matches!(one.state, "now" | "todo" | "failed") && one.kind != "verify")
            .map(|one| one.column)
            .collect();
        let last = steps.iter().rfind(|one| kinds.contains(&one.kind)).map(|one| one.column);
        let ended = |one: &Step| {
            kinds.contains(&one.kind) && !open.contains(&one.column) && (kinds == ["phase"] || Some(one.column) != last)
        };
        let Some(first) = steps.iter().position(ended) else { continue };
        let (inside, mut rest): (Vec<Step>, Vec<Step>) = std::mem::take(steps).into_iter().partition(ended);
        rest.insert(first, whole(kinds[0], inside, waits));
        *steps = rest;
        // The columns follow one another again.
        let (mut before, mut column) = (None, 0);
        for one in steps.iter_mut() {
            column += usize::from(before.is_some_and(|before| before != one.column));
            before = Some(std::mem::replace(&mut one.column, column));
        }
    }
}

fn whole(kind: &'static str, inside: Vec<Step>, waits: &mut Vec<Wait>) -> Step {
    let id = format!("{kind}-all");
    let ends = || inside.iter().filter(|one| one.column == inside[inside.len() - 1].column);
    let last: Vec<&str> = ends().map(|one| one.id.as_str()).collect();
    // What was waited between two of them is no longer drawn; what came after the last one is.
    waits.retain(|wait| last.contains(&wait.after.as_str()) || inside.iter().all(|one| one.id != wait.after));
    waits.iter_mut().filter(|wait| last.contains(&wait.after.as_str())).for_each(|wait| wait.after.clone_from(&id));
    let sum = |place: usize| inside.iter().filter_map(|one| one.tasks).map(|tasks| tasks[place]).sum();
    let mut pieces: Vec<_> = Vec::new();
    for piece in inside.iter().flat_map(|one| &one.pieces) {
        if !pieces.contains(piece) {
            pieces.push(piece.clone());
        }
    }
    let agents: usize = inside.iter().filter_map(|one| one.agents).sum();
    let known = |at: Option<i64>| at.map(|at| (at, Source::Deduced));
    let state = if inside.iter().any(|one| one.state == "unknown") { "unknown" } else { "done" };
    let to = inside.iter().filter_map(|one| one.to).max().filter(|_| ends().all(|one| one.to.is_some()));
    let from = inside.iter().filter_map(|one| one.from.or(one.to)).min();
    Step {
        id,
        kind,
        state,
        column: inside[0].column,
        tasks: inside.iter().any(|one| one.tasks.is_some()).then(|| [sum(0), sum(1)]),
        pieces,
        agents: Some(agents).filter(|count| *count > 0),
        ..Step::default()
    }
    .at(known(from), known(to))
    .with(inside)
}

impl Step {
    fn with(mut self, inside: Vec<Step>) -> Step {
        self.inside = inside;
        self
    }
}
