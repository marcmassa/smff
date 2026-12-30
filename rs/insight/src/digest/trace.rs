//! Merge requirement rows across phases. Preserve the order of the log within each group of tests.
use std::collections::{BTreeMap, BTreeSet, HashSet};

use super::values::{path, spans};

pub(super) const TITLE: &str = "## Traceability R ↔ test (merged)";

#[derive(Default)]
pub(super) struct Trace {
    rows: BTreeMap<u32, Row>,
    paths: BTreeSet<String>,
}

#[derive(Default)]
struct Row {
    names: Vec<(String, String)>,
    lines: BTreeSet<usize>,
    note: String,
}

fn number(text: &str) -> Option<(u32, &str)> {
    let tail = text.trim_start_matches(['`', '*']).strip_prefix(['R', 'r'])?;
    let rest = tail.trim_start_matches(|c: char| c.is_ascii_digit());
    Some((tail[..tail.len() - rest.len()].parse().ok()?, rest))
}

pub(super) fn starts_row(text: &str) -> bool {
    number(text).is_some()
}

fn requirements(mut text: &str) -> Option<(Vec<u32>, &str)> {
    let mut ids = Vec::new();
    while let Some((n, rest)) = number(text) {
        ids.push(n);
        text = rest.trim_start_matches(['`', '*']).trim_start();
        if let Some(after) = text.strip_prefix(['–', '—', '-'])
            && let Some((end, tail)) = number(after.trim_start())
        {
            // A typo in a range cannot ask us to manufacture billions of requirements.
            if end.saturating_sub(n) > 10_000 {
                return None;
            }
            ids.extend(n.saturating_add(1)..=end);
            text = tail.trim_start_matches(['`', '*']).trim_start();
        }
        let Some(tail) = text.strip_prefix([',', '/', '+', '&']) else { break };
        text = tail.trim_start();
    }
    (!ids.is_empty()).then_some((ids, text))
}

fn owners(mut test: &str) -> Vec<u32> {
    let mut ids = Vec::new();
    while let Some((id, tail)) = number(test) {
        let Some(next) = tail.strip_prefix('_') else { break };
        ids.push(id);
        test = next;
    }
    ids
}

fn tests(cell: &str) -> Vec<(String, String)> {
    let mut names = Vec::new();
    let mut file = "";
    for (code, part) in spans(cell) {
        let part = part.trim_matches('`').trim();
        // A test title inside one span can contain spaces and punctuation.
        if code && let Some((prefix, test)) = part.split_once("::") {
            if !prefix.is_empty() {
                file = prefix;
            }
            if !test.is_empty() {
                names.push((file.to_owned(), test.to_owned()));
            }
            continue;
        }
        for token in part.split([',', ';', '\n']).flat_map(|s| s.split("<br>")) {
            for word in token.split_whitespace() {
                let name = word.trim_matches([':', '.', '(', ')', '[', ']', '*']);
                if let Some((prefix, test)) = word.trim_end_matches(['.', ':']).split_once("::") {
                    if !prefix.is_empty() {
                        file = prefix;
                    }
                    if !test.is_empty() {
                        names.push((file.to_owned(), test.to_owned()));
                    }
                } else if path(name) {
                    file = name;
                } else if !name.is_empty() && (code || name.contains('_') || name.starts_with("test") && name.contains('.')) {
                    names.push((file.to_owned(), name.to_owned()));
                }
            }
        }
    }
    names
}

impl Trace {
    pub fn record(&mut self, line: usize, item: &str, in_trace: bool) -> bool {
        let item = item.trim_start_matches(['-', '+', '*', ' ']);
        let table = item.starts_with('|');
        let Some((ids, tail)) = requirements(item.trim_start_matches('|').trim_start()) else { return false };
        let cell = if table {
            let Some(rest) = tail.strip_prefix('|') else { return false };
            rest.trim_end_matches('|').trim()
        } else {
            let Some(rest) = ["→", "↔", "->", "<->", ":", "—", "–", "-"].iter().find_map(|s| tail.strip_prefix(s)) else {
                return false;
            };
            rest.trim()
        };
        let tests = tests(cell);
        if !table && !in_trace && tests.is_empty() && !tail.starts_with(['→', '↔']) && !tail.starts_with("->") {
            return false;
        }
        let mut assigned = Vec::new();
        for (file, name) in tests {
            if !file.is_empty() {
                self.paths.insert(file.clone());
            }
            let mut own = owners(&name);
            own.retain(|n| ids.contains(n));
            assigned.push((file, name, own));
        }
        for id in &ids {
            let row = self.rows.entry(*id).or_default();
            if row.names.is_empty() {
                row.lines.clear();
                row.lines.insert(line);
                row.note = match cell.trim_start_matches(['—', '-']).trim() {
                    "" => "none given".into(),
                    note if assigned.is_empty() => note.into(),
                    _ => "no matching test in shared row".into(),
                };
            }
            for (file, name, own) in &assigned {
                if own.is_empty() || own.contains(id) {
                    row.names.push((file.clone(), name.clone()));
                    row.lines.insert(line);
                }
            }
        }
        true
    }

    pub fn render(&self, cap: usize, out: &mut Vec<String>) {
        out.push("Merged from every R<n> ↔ test table and item: each requirement's tests, verbatim, by file.".into());
        let mut full = BTreeMap::<&str, &str>::new();
        for path in &self.paths {
            let mut short = path.as_str();
            loop {
                let best = full.entry(short).or_insert(path);
                if path.len() > best.len() {
                    *best = path;
                }
                let Some((_, rest)) = short.split_once('/') else { break };
                short = rest;
            }
        }
        let mut named = Vec::new();
        for (&id, row) in &self.rows {
            if !row.names.is_empty() {
                named.push(id);
                out.push(format!("- R{id}: {}", row.show(id, cap, &full)));
            }
        }
        out.push(format!("- With named tests: {} ({}).", named.len(), ranges(&named)));
        for (&id, row) in &self.rows {
            if row.names.is_empty() {
                out.push(format!("- R{id}: no test name — {} ({})", row.note, row.lines()));
            }
        }
    }
}

fn ranges(ids: &[u32]) -> String {
    let mut ranges = Vec::new();
    let mut ids = ids.iter().copied().peekable();
    while let Some(start) = ids.next() {
        let mut end = start;
        while ids.peek().is_some_and(|&n| end.checked_add(1) == Some(n)) {
            end += 1;
            ids.next();
        }
        if end.saturating_sub(start) >= 2 {
            ranges.push(format!("R{start}–R{end}"));
        } else {
            ranges.extend((start..=end).map(|id| format!("R{id}")));
        }
    }
    ranges.join(", ")
}

impl Row {
    fn lines(&self) -> String {
        self.lines.iter().map(|n| format!("L{n}")).collect::<Vec<_>>().join(", ")
    }

    fn show(&self, id: u32, cap: usize, full: &BTreeMap<&str, &str>) -> String {
        let mut seen = HashSet::new();
        let mut names = self
            .names
            .iter()
            .filter_map(|(path, name)| {
                let path = full.get(path.as_str()).copied().unwrap_or(path);
                seen.insert((path, name)).then_some((path, name))
            })
            .collect::<Vec<_>>();
        let own = format!("r{id}_");
        names.sort_by_key(|(_, name)| !name.to_ascii_lowercase().starts_with(&own));
        let limit = (cap / 80).clamp(2, 6);
        let mut groups: Vec<(&str, Vec<String>)> = Vec::new();
        for &(file, name) in names.iter().take(limit) {
            let shown = format!("`{name}`");
            if let Some((_, group)) = groups.iter_mut().find(|(path, _)| *path == file) {
                group.push(shown);
            } else {
                groups.push((file, vec![shown]));
            }
        }
        let mut line = groups
            .into_iter()
            .map(|(file, names)| {
                let names = names.join(", ");
                if file.is_empty() { names } else { format!("`{file}`: {names}") }
            })
            .collect::<Vec<_>>()
            .join("; ");
        if names.len() > limit {
            line.push_str(&format!(" … +{} more, all at {}", names.len() - limit, self.lines()));
        }
        line
    }
}
