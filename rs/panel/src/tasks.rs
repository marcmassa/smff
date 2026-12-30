//! What the texts of a spec and the log of a feature say: its phases, its requirements, and those that a test covers.
use std::collections::BTreeSet;

use briefs::tasks::heading;

use crate::chars::is_space;
use crate::patterns::Said;
use crate::record::record;
use crate::text::{clean, lines, strip};

record! {
    /// A phase of `tasks.md`: how many tasks it has, how many are done and, of the rest, how many build and how many close.
    Phase { title: String, tasks: usize, done: usize, open: usize, closing: usize }
}

/// The numbers of requirements that count.
const NUMBERS: u64 = 10_000;
/// Requirements that a range can name: the text may be anybody's.
const RANGE: u64 = 199;

fn skip_bold(said: &Said, place: usize) -> Option<usize> {
    said.exactly(place, "**").or_else(|| said.exactly(place, "__"))
}

/// Whether a task is done, and its text:
/// `^\s*(?:>\s?)*(?:[-*+]|\d+[.)])?\s*\[(.?)\]\s*(?:\*\*|__)?(T\d+(?:\.\d+)*)(?:\*\*|__)?\s*(?:[:—–-]\s*)?(.*)$`.
fn task(line: &str) -> Option<(bool, String)> {
    let said = Said::new(line);
    let mut place = said.spaces(0);
    while said.is(place, '>') {
        place += 1;
        place += usize::from(said.at(place).is_some_and(is_space));
    }
    if matches!(said.at(place), Some('-' | '*' | '+')) {
        place += 1;
    } else if let Some(end) = said.digits(place).filter(|&end| matches!(said.at(end), Some('.' | ')'))) {
        place = end + 1;
    }
    place = said.exactly(said.spaces(place), "[")?;
    let done = matches!(said.at(place), Some('x' | 'X'));
    place = if said.is(place + 1, ']') { place + 2 } else { said.exactly(place, "]")? };
    place = said.spaces(place);
    place = skip_bold(&said, place).unwrap_or(place);
    place = said.digits(said.exactly(place, "T")?)?;
    while let Some(end) = said.exactly(place, ".").and_then(|more| said.digits(more)) {
        place = end;
    }
    place = said.spaces(skip_bold(&said, place).unwrap_or(place));
    if matches!(said.at(place), Some(':' | '—' | '–' | '-')) {
        place += 1;
    }
    Some((done, strip(&said.part(place, said.len())).to_string()))
}

/// `^(?:phase\s*\d+\s*[—–:.-]\s*)?(?:closure|cierre|delivery|entrega)\b`.
fn is_closure(title: &str) -> bool {
    let said = Said::new(strip(title));
    let after = said.letters(0, "phase").and_then(|end| said.digits(said.spaces(end))).map(|end| said.spaces(end));
    let after = after.filter(|&end| matches!(said.at(end), Some('—' | '–' | ':' | '.' | '-'))).map(|end| said.spaces(end + 1));
    let closes = |place| {
        let ends = ["closure", "cierre", "delivery", "entrega"].into_iter().filter_map(|word| said.letters(place, word));
        ends.into_iter().any(|end| !said.is_word(end))
    };
    after.is_some_and(closes) || closes(0)
}

/// `\b(?:run|ejecutar?|pasar|correr|lanzar)\b[^.;]*\./check\.sh|workflow-transition|review-brief|progress/progress\.md|
/// traceability|trazabilidad`.
fn asks_to_close(text: &str) -> bool {
    const WORDS: [&str; 5] = ["workflow-transition", "review-brief", "progress/progress.md", "traceability", "trazabilidad"];
    const RUN: [&str; 6] = ["run", "ejecutar", "ejecuta", "pasar", "correr", "lanzar"];
    let said = Said::new(text);
    (0..said.len()).any(|place| {
        WORDS.iter().any(|word| said.letters(place, word).is_some())
            || said.begins(place)
                && RUN.iter().filter_map(|word| said.letters(place, word)).any(|end| {
                    !said.is_word(end) && said.letters(said.skip(end, |one| !matches!(one, '.' | ';')), "./check.sh").is_some()
                })
    })
}

pub fn phases(text: &str) -> Vec<Phase> {
    let (mut found, mut title): (Vec<(&str, Phase)>, &str) = (Vec::new(), "Tasks");
    for line in lines(text) {
        if let Some(named) = heading(line) {
            title = named;
            continue;
        }
        let Some((done, task)) = task(line) else { continue };
        if found.last().is_none_or(|(last, _)| *last != title) {
            found.push((title, Phase { title: clean(title), tasks: 0, done: 0, open: 0, closing: 0 }));
        }
        let Some((_, phase)) = found.last_mut() else { continue };
        phase.tasks += 1;
        if done {
            phase.done += 1;
        } else if is_closure(title) || asks_to_close(&task) {
            phase.closing += 1;
        } else {
            phase.open += 1;
        }
    }
    found.into_iter().map(|(_, phase)| phase).collect()
}

pub fn requirements(text: &str) -> Vec<u64> {
    briefs::tasks::requirements(text).into_keys().filter(|number| *number < NUMBERS).collect()
}

/// The end of a requirement that a text cites: `R\d+\b`.
fn cites(said: &Said, place: usize) -> Option<usize> {
    said.exactly(place, "R").and_then(|place| said.digits(place)).filter(|&end| !said.is_word(end))
}

/// The requirements that a text cites, one by one or in a range.
fn cited(said: &Said) -> BTreeSet<u64> {
    let (mut found, mut place, mut ranged) = (BTreeSet::new(), 0, 0);
    while place < said.len() {
        let begins = place;
        place += 1;
        if !said.begins(begins) {
            continue;
        }
        if let Some(end) = cites(said, begins) {
            found.insert(said.number(begins + 1, end));
        }
        let first = said.exactly(begins, "R").and_then(|place| said.digits(place)).filter(|_| begins >= ranged);
        let dash = first.map(|end| said.spaces(end)).filter(|&place| matches!(said.at(place), Some('–' | '-')));
        let last = dash.map(|place| said.spaces(place + 1)).and_then(|from| cites(said, from).map(|end| (from, end)));
        if let (Some(end), Some((from, to))) = (first, last) {
            let (one, other) = (said.number(begins + 1, end), said.number(from + 1, to));
            found.extend(one..=other.min(one.saturating_add(RANGE)));
            ranged = to;
        }
    }
    found
}

/// Whether a text names a test, and not only the word: `test_reads`, `tests/a.sh`, `a.test.ts`, `src/a.rs::reads`, `ReadTests`:
/// `::|(?<![A-Za-z])tests?[_/]\w|\w_test\b|\.(?:test|spec)\.\w|[a-z]Tests?\b`.
fn names_a_test(said: &Said, from: usize) -> bool {
    let letter = |place: usize| place > 0 && said.at(place - 1).is_some_and(|one| one.is_ascii_alphabetic());
    (from..said.len()).any(|place| match said.0[place] {
        ':' => said.is(place + 1, ':'),
        't' if !letter(place) && said.exactly(place, "test").is_some() => {
            let end = place + 4 + usize::from(said.is(place + 4, 's'));
            matches!(said.at(end), Some('_' | '/')) && said.is_word(end + 1)
        }
        '.' => said.exactly(place, ".test.").or_else(|| said.exactly(place, ".spec.")).is_some_and(|end| said.is_word(end)),
        '_' => place > from && said.is_word(place - 1) && said.exactly(place, "_test").is_some_and(|end| !said.is_word(end)),
        'T' => {
            let after = |word| said.exactly(place, word).is_some_and(|end| !said.is_word(end));
            place > from && said.0[place - 1].is_ascii_lowercase() && (after("Test") || after("Tests"))
        }
        _ => false,
    })
}

/// `\s*(?:[-*+|#>]|\d+[.)]|R\d|$)`.
fn is_new_item(line: &str) -> bool {
    let said = Said::new(line);
    let place = said.spaces(0);
    match said.at(place) {
        None | Some('-' | '*' | '+' | '|' | '#' | '>') => true,
        Some('R') => said.digits(place + 1).is_some(),
        _ => said.digits(place).is_some_and(|end| matches!(said.at(end), Some('.' | ')'))),
    }
}

/// The parts of an item: `[;.] (?=R\d)` is between two.
fn split(item: &str) -> Vec<&str> {
    let (mut found, mut begins) = (Vec::new(), 0);
    for (place, _) in item.match_indices([';', '.']) {
        if let Some(rest) = item[place + 1..].strip_prefix(" R")
            && rest.starts_with(|one| crate::chars::digit(one).is_some())
        {
            found.push(&item[begins..place]);
            begins = place + 2;
        }
    }
    found.push(&item[begins..]);
    found
}

/// The requirements that a log joins to a test by its name. What cites them begins an item, or comes after `; `:
/// `^[|>*+#_ -]*((?:R\d+\b[\s,/&:+*_–-]*)+)`.
pub fn tested(text: &str) -> BTreeSet<u64> {
    let mut items: Vec<String> = Vec::new();
    for line in text.split('\n') {
        match items.last_mut().filter(|_| !is_new_item(line)) {
            Some(item) => {
                item.push(' ');
                item.push_str(line);
            }
            None => items.push(line.into()),
        }
    }
    let mut found = BTreeSet::new();
    for part in items.iter().flat_map(|item| split(item)) {
        let said = Said::new(part);
        let begins = said.skip(0, |one| "|>*+#_ -".contains(one));
        let mut end = begins;
        while let Some(after) = cites(&said, end) {
            end = said.skip(after, |one| is_space(one) || ",/&:+*_–-".contains(one));
        }
        if end > begins && names_a_test(&said, end) {
            found.extend(cited(&Said(said.0[begins..end].to_vec())));
        }
    }
    found
}

#[cfg(test)]
#[path = "../tests/unit/tasks.rs"]
mod tests;
