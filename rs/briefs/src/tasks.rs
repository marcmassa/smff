//! What the texts of a spec say: tasks by phase, the requirements that a text cites or defines, and the rows of questions. It reads as a
//! person would: a mark that is neither blank nor `x` is an open task, and never one that is not there.
use std::collections::{BTreeMap, BTreeSet};

use base::chars::{digit, is_space, is_word};
use base::text::{lines, number, strip};

pub struct Task {
    pub done: bool,
    pub id: String,
    pub text: String,
}

pub struct Phase {
    pub title: String,
    pub tasks: Vec<Task>,
}

/// The digits that a text begins with, and the rest.
fn digits(text: &str) -> Option<(&str, &str)> {
    let rest = text.trim_start_matches(|one| digit(one).is_some());
    (rest.len() < text.len()).then(|| text.split_at(text.len() - rest.len()))
}

fn spaces(text: &str) -> &str {
    text.trim_start_matches(is_space)
}

fn emphasis(text: &str) -> &str {
    text.strip_prefix("**").or_else(|| text.strip_prefix("__")).unwrap_or(text)
}

pub fn heading(line: &str) -> Option<&str> {
    let rest = line.trim_start_matches('#');
    let title = strip(rest);
    ((1..=6).contains(&(line.len() - rest.len())) && rest.starts_with(is_space) && !title.is_empty()).then_some(title)
}

/// The mark of a checkbox, and what follows it.
fn checkbox(line: &str) -> Option<(&str, &str)> {
    let mut rest = spaces(line);
    while let Some(quoted) = rest.strip_prefix('>') {
        rest = spaces(quoted);
    }
    let numbered = || digits(rest).and_then(|(_, rest)| rest.strip_prefix(['.', ')']));
    let inside = spaces(rest.strip_prefix(['-', '*', '+']).or_else(numbered).unwrap_or(rest)).strip_prefix('[')?;
    inside.split_once(']').filter(|(mark, _)| mark.chars().count() <= 1)
}

fn task(line: &str) -> Option<Task> {
    let (mark, rest) = checkbox(line)?;
    let whole = emphasis(spaces(rest));
    let (_, mut rest) = digits(whole.strip_prefix('T')?)?;
    while let Some((_, after)) = rest.strip_prefix('.').and_then(digits) {
        rest = after;
    }
    let id = whole[..whole.len() - rest.len()].into();
    let text = spaces(emphasis(rest));
    let text = strip(text.strip_prefix([':', '—', '–', '-']).unwrap_or(text)).into();
    Some(Task { done: matches!(mark, "x" | "X"), id, text })
}

/// An open checkbox that is no task, for it has no `T<n>`.
pub struct Loose {
    pub line: usize,
    pub text: String,
    /// It is for `/done`.
    pub delivers: bool,
}

impl Loose {
    pub fn said(&self) -> String {
        format!("line {}: {}", self.line, self.text)
    }
}

/// Those that are not in a block of code. `[ ](x)` is a link.
pub fn loose(text: &str) -> Vec<Loose> {
    let (mut found, mut title, mut code) = (Vec::new(), "", false);
    for (at, line) in lines(text).enumerate() {
        if spaces(line).starts_with("```") {
            code = !code;
        } else if let Some(named) = heading(line).filter(|_| !code) {
            title = named;
        } else if let Some((mark, rest)) = checkbox(line).filter(|_| !code)
            && matches!(strip(mark), "" | "-")
            && !rest.starts_with('(')
            && task(line).is_none()
        {
            let text = strip(rest);
            found.push(Loose { line: at + 1, text: text.into(), delivers: for_done(title, text) });
        }
    }
    found
}

/// Each heading that has tasks below, with them.
pub fn phases(text: &str) -> Vec<Phase> {
    let mut found: Vec<Phase> = Vec::new();
    let mut title = "Tasks";
    for line in lines(text) {
        if let Some(named) = heading(line) {
            title = named;
        } else if let Some(task) = task(line) {
            match found.last_mut() {
                Some(phase) if phase.title == title => phase.tasks.push(task),
                _ => found.push(Phase { title: title.into(), tasks: vec![task] }),
            }
        }
    }
    found
}

impl Phase {
    /// Whether a task is for the delivery (`/done`) and not for who builds: by the title of its phase, or by what it asks.
    pub fn delivers(&self, task: &Task) -> bool {
        for_done(&self.title, &task.text)
    }
}

fn for_done(title: &str, text: &str) -> bool {
    closes(title) || asks_to_deliver(&text.to_lowercase())
}

/// Whether it is the title of the phase that closes a feature. Another one can begin with *Delivery*.
pub fn closes(title: &str) -> bool {
    let title = title.to_lowercase();
    let numbered = || {
        let (_, rest) = digits(spaces(title.strip_prefix("phase")?))?;
        Some(spaces(spaces(rest).strip_prefix(['—', '–', ':', '.', '-'])?))
    };
    let name = numbered().unwrap_or(&title);
    let begins = |word| name.strip_prefix(word).is_some_and(|rest: &str| !rest.starts_with(is_word));
    begins("closure") || begins("cierre") || matches!(name, "delivery" | "entrega")
}

/// Only the forms in which the templates write it. A task that names the traceability or a transition is work of somebody.
fn asks_to_deliver(text: &str) -> bool {
    const RUN: [&str; 6] = ["run", "ejecuta", "ejecutar", "pasar", "correr", "lanzar"];
    const ORDERS: [&str; 3] = ["./check.sh", "bootstrap.sh workflow-transition", "bootstrap.sh review-brief"];
    const LOG: [&str; 5] = ["log", "append", "registrar", "registra", "añadir"];
    let words =
        |text: &str| text.split(|one| !is_word(one)).filter(|word| !word.is_empty()).map(String::from).collect::<Vec<_>>();
    // An order: at the start of a sentence or joined to it, and what it runs is in the same one.
    let runs = |(at, _): (usize, &str)| {
        let start = ["; ", ". "].iter().filter_map(|end| text[..at].rfind(end)).max().map_or(0, |end| end + 2);
        let said = &text[start..at];
        let asks = |(at, run): (usize, &str)| {
            let (before, after) = (&said[..at], &said[at + run.len()..]);
            let joined = || words(before).last().is_some_and(|word| matches!(word.as_str(), "and" | "then" | "y" | "luego"));
            let begins = before.trim_end().is_empty() || before.trim_end().ends_with([',', ':', '(', '—']) || joined();
            begins && !before.ends_with(is_word) && !after.starts_with(is_word)
        };
        RUN.iter().any(|run| said.match_indices(run).any(asks))
    };
    let traces = ["document traceability", "documentar trazabilidad", "documentar la trazabilidad"];
    let logs = || {
        let before = words(text.split_once("progress/progress.md")?.0);
        let what = before.iter().any(|word| matches!(word.as_str(), "summary" | "resumen" | "entrada"));
        Some(what && LOG.contains(&before[0].as_str()))
    };
    traces.iter().any(|form| text.starts_with(form)) && (text.contains("r<n>") || text.contains("progress/impl_"))
        || text.starts_with("hand over to the independent review")
        || logs() == Some(true)
        || ORDERS.iter().any(|order| text.match_indices(order).any(runs))
}

/// The requirements that a text names: `R3`, and those of `R1–R5`, at most 200 of each range, as the text can be of anybody.
pub fn cited(text: &str) -> BTreeSet<u64> {
    let mut found = BTreeSet::new();
    let mut last: Option<(u64, usize)> = None;
    for (at, _) in text.match_indices('R') {
        let Some((said, rest)) = digits(&text[at + 1..]) else { continue };
        if text[..at].ends_with(is_word) || rest.starts_with(is_word) {
            continue;
        }
        let one = number(said);
        if let Some((first, end)) = last
            && matches!(strip(&text[end..at]), "–" | "-")
        {
            found.extend(first..=one.min(first.saturating_add(199)));
        }
        found.insert(one);
        last = Some((one, text.len() - rest.len()));
    }
    found
}

fn defined(line: &str) -> Option<u64> {
    let line = strip(line);
    let hashes = line.trim_start_matches('#');
    let rest = if (1..=6).contains(&(line.len() - hashes.len())) { Some(hashes) } else { line.strip_prefix(['-', '*']) };
    let rest = rest.filter(|rest| rest.starts_with(is_space)).map_or(line, spaces);
    let (said, rest) = digits(emphasis(rest).strip_prefix('R')?)?;
    let ends = |rest: &str| {
        let rest = spaces(rest);
        rest.is_empty() || rest.starts_with("**") || rest.starts_with(['—', '–', ':', '.', '-'])
    };
    (ends(rest) || ends(emphasis(rest))).then(|| number(said))
}

/// The text of each requirement, from its line to the next one or to another heading.
pub fn requirements(text: &str) -> BTreeMap<u64, String> {
    let group = |line: &str| ["**", "__"].iter().any(|mark| line.len() > 4 && line.starts_with(mark) && line.ends_with(mark));
    let mut found: BTreeMap<u64, String> = BTreeMap::new();
    let mut current = None;
    for line in lines(text) {
        if let Some(one) = defined(line) {
            current = Some(one);
        } else if heading(line).is_some() || group(strip(line)) {
            current = None;
        }
        if let Some(one) = current {
            let block = found.entry(one).or_default();
            block.push_str(line.trim_end_matches(is_space));
            block.push('\n');
        }
    }
    found.values_mut().for_each(|block| *block = strip(block).into());
    found
}

/// The name and the other cells of a row `| Q1 | … |`, for its letter.
pub fn row(line: &str, letter: char) -> Option<(String, Vec<&str>)> {
    let (name, rest) = strip(line).strip_prefix('|')?.split_once('|')?;
    let name = strip(name).trim_matches('*');
    let (_, "") = digits(name.strip_prefix(letter)?)? else { return None };
    Some((name.into(), rest.split('|').map(strip).collect()))
}

#[cfg(test)]
#[path = "../tests/unit/tasks.rs"]
mod tests;
