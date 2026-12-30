//! The table of the tests of each requirement, in the log of a feature. What a person wrote in it stays when it is made again: in the row
//! of a requirement, or beside the table.
use std::collections::{BTreeMap, BTreeSet};

use base::chars::is_space;
use base::text::{number, strip};

use crate::tasks::heading;
use crate::trace::numbers;

pub const SECTION: &str = "## Traceability R<n> ↔ test";
const ABOUT: [&str; 2] = [
    "From the names of the tests in the files this feature changed (`trace`); a row no",
    "test name covers keeps what was written in it by hand.",
];

/// The requirement of a row and the rest of it, also `| **R1** | … |`.
fn row(line: &str) -> Option<(u64, &str)> {
    let (name, rest) = strip(line).strip_prefix('|')?.split_once('|')?;
    let name = strip(name);
    let name = ["**", "__"].iter().find_map(|mark| name.strip_prefix(mark)?.strip_suffix(mark)).unwrap_or(name);
    let digits = name.strip_prefix('R').filter(|digits| !digits.is_empty() && digits.bytes().all(|one| one.is_ascii_digit()))?;
    Some((number(digits), strip(rest.strip_suffix('|')?)))
}

/// How many tests a row names: each code, or one if it says something else.
fn names(cell: &str) -> usize {
    let codes = cell.matches('`').count() / 2;
    if codes > 0 { codes } else { usize::from(cell.split('|').any(|one| !matches!(strip(one), "" | "—" | "-"))) }
}

/// The parts of a cell that say something.
fn parts(cell: &str) -> impl Iterator<Item = &str> {
    cell.split("<br>").map(strip).filter(|part| !matches!(*part, "" | "—" | "-"))
}

/// The `file::test` of a part that is as `trace` writes it in the row of this requirement, whose number is in the name of the test.
/// Any other is of a person.
fn made(part: &str, one: u64) -> Option<&str> {
    let code = part.strip_prefix('`')?.strip_suffix('`').filter(|code| !code.contains('`'))?;
    code.split_once("::").filter(|(_, test)| numbers(test).contains(&one)).map(|_| code)
}

/// The table that a log has, if it has one.
pub struct Old {
    /// Where its section is, in bytes.
    span: Option<(usize, usize)>,
    rows: BTreeMap<u64, String>,
    /// The lines of the section that are of nobody but a person.
    rest: Vec<String>,
    /// Tests that its rows name.
    pub named: usize,
}

fn section(text: &str) -> Option<(usize, usize)> {
    let (mut at, mut start) = (0, None);
    for line in text.split_inclusive('\n') {
        let level = line.len() - line.trim_start_matches('#').len();
        if let Some(start) = start {
            if (1..=2).contains(&level) && line[level..].starts_with(is_space) {
                return Some((start, at));
            }
        } else if strip(line).to_lowercase() == SECTION.to_lowercase() {
            start = Some(at);
        }
        at += line.len();
    }
    start.map(|start| (start, text.len()))
}

fn rule(line: &str) -> bool {
    line.contains('-') && line.chars().all(|one| matches!(one, '|' | '-' | ':') || is_space(one))
}

impl Old {
    pub fn of(text: &str) -> Self {
        let span = section(text);
        let mut old = Self { span, rows: BTreeMap::new(), rest: Vec::new(), named: 0 };
        let lines: Vec<&str> = span.map(|(start, end)| text[start..end].lines().skip(1).collect()).unwrap_or_default();
        let mut lines = &lines[..];
        while let Some(first) = lines.first() {
            let bars = lines.iter().take_while(|line| strip(line).starts_with('|')).count();
            if bars == 0 {
                if !ABOUT.contains(&strip(first)) {
                    old.rest.push((*first).into());
                }
                lines = &lines[1..];
                continue;
            }
            let (table, after) = lines.split_at(bars);
            let head = if table.get(1).is_some_and(|line| rule(line)) { 2 } else { 0 };
            let mut others = Vec::new();
            for line in &table[head..] {
                let Some((one, cell)) = row(line) else {
                    others.push(*line);
                    continue;
                };
                old.named += names(cell);
                let kept = old.rows.entry(one).or_default();
                if !kept.is_empty() && !cell.is_empty() {
                    kept.push_str("<br>");
                }
                kept.push_str(cell);
            }
            if !others.is_empty() {
                old.rest.extend(table[..head].iter().chain(&others).map(|line| line.to_string()));
            }
            lines = after;
        }
        old
    }

    pub fn is_there(&self) -> bool {
        self.span.is_some()
    }

    /// The tests that its rows name as `trace` does.
    pub fn made(&self) -> BTreeSet<String> {
        self.rows.iter().flat_map(|(one, cell)| parts(cell).filter_map(|part| made(part, *one))).map(String::from).collect()
    }

    /// The row of a requirement, and whether it has a test: those that were found, and what a person wrote or is still `there`. Without
    /// any of them, all that it had.
    fn cell(&self, one: u64, found: &[String], there: &BTreeSet<String>) -> (String, bool) {
        let had = self.rows.get(&one).map(String::as_str).unwrap_or_default();
        let mut stays = parts(had).filter(|part| made(part, one).is_none_or(|code| there.contains(code)));
        if found.is_empty() {
            return (if had.is_empty() { "—" } else { had }.into(), stays.next().is_some());
        }
        let tests = found.iter().map(|test| format!("`{test}`"));
        // The Python left as they are the quotes of a title that has some.
        let same = |part: &&str| found.iter().any(|test| part.trim_matches('`').replace('`', "'") == *test);
        (tests.chain(stays.filter(|part| !same(part)).map(String::from)).collect::<Vec<_>>().join("<br>"), true)
    }

    /// The log with its new section.
    pub fn replaced(&self, text: &str, new: &New) -> String {
        let mut section = format!("{}\n", new.text);
        let rest = self.rest.join("\n");
        let rest = rest.trim_matches('\n');
        if !strip(rest).is_empty() {
            section.push_str(&format!("\n{rest}\n"));
        }
        match self.span {
            None if strip(text).is_empty() => section,
            None => format!("{}\n\n{section}", text.trim_end()),
            Some((start, end)) if end == text.len() => format!("{}{section}", &text[..start]),
            Some((start, end)) => format!("{}{section}\n{}", &text[..start], &text[end..]),
        }
    }
}

pub struct New {
    pub text: String,
    /// The requirements without any test.
    pub missing: Vec<u64>,
    /// Those of them whose row names one.
    pub lost: Vec<u64>,
    pub named: usize,
}

/// The table of these requirements. A row by hand of one that the spec has no more stays at the end.
pub fn new(numbers: &[u64], found: &BTreeMap<u64, Vec<String>>, old: &Old, there: &BTreeSet<String>) -> New {
    let mut lines: Vec<String> = [SECTION, "", ABOUT[0], ABOUT[1], "", "| R | Tests |", "|---|---|"].map(String::from).into();
    let (mut missing, mut lost, mut named) = (Vec::new(), Vec::new(), 0);
    for one in numbers {
        let (cell, has) = old.cell(*one, found.get(one).map(Vec::as_slice).unwrap_or_default(), there);
        if !has {
            missing.push(*one);
            lost.extend(parts(&cell).next().map(|_| *one));
        }
        named += names(&cell);
        lines.push(format!("| R{one} | {cell} |"));
    }
    let by_hand = |one: u64, cell: &str| parts(cell).any(|part| made(part, one).is_none());
    for (one, cell) in old.rows.iter().filter(|(one, cell)| !numbers.contains(one) && by_hand(**one, cell)) {
        lines.push(format!("| R{one} | {cell} |"));
    }
    New { text: lines.join("\n"), missing, lost, named }
}

/// A table of requirements in another section, which a person made: its title and how many tests it names.
pub fn elsewhere(text: &str) -> Option<(String, usize)> {
    let mut tables: Vec<(&str, usize, usize)> = vec![("(no heading)", 0, 0)];
    for line in text.lines() {
        if let Some(title) = heading(line) {
            tables.push((title, 0, 0));
        } else if let (Some((_, cell)), Some(last)) = (row(line), tables.last_mut()) {
            last.1 += 1;
            last.2 += names(cell);
        }
    }
    // The first of the longest.
    let (title, rows, named) = tables.into_iter().rev().max_by_key(|(_, rows, _)| *rows)?;
    (rows > 0).then(|| (title.into(), named))
}

#[cfg(test)]
#[path = "../tests/unit/table.rs"]
mod tests;
