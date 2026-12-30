//! Index the Markdown once. Keep the decisions about each block independent of the requested prose budget.
use std::collections::HashSet;

use base::text::lines;

use super::markers::Marks;
use super::trace::{self, Trace};
use super::values::{self, Keep};

#[derive(Default)]
pub(super) struct Map {
    entries: Vec<Entry>,
    trace: Trace,
    trace_at: Option<usize>,
    last_next: usize,
}

enum Entry {
    Heading { text: String, start: usize, end: usize },
    Item { text: String, keep: Keep, next: usize },
}

#[derive(Default, Clone, Copy)]
struct Context {
    review: bool,
    decisions: bool,
    open: bool,
    trace: bool,
    next: usize,
}

impl Context {
    fn under(self, marks: Marks, line: usize) -> Self {
        Self {
            review: self.review || marks.review,
            decisions: self.decisions || marks.decision || marks.deviation,
            open: self.open || marks.open,
            trace: self.trace || marks.trace,
            next: if marks.next { line } else { self.next },
        }
    }
}

fn heading(line: &str) -> Option<usize> {
    let title = line.trim_start_matches('#');
    let level = line.len() - title.len();
    ((1..=6).contains(&level) && title.starts_with(char::is_whitespace)).then_some(level)
}

fn list(text: &str) -> bool {
    let tail = text.trim_start_matches(|c: char| c.is_ascii_digit());
    if tail.len() == text.len() { tail.strip_prefix(['-', '+', '*']) } else { tail.strip_prefix(['.', ')']) }
        .is_some_and(|s| s.starts_with(char::is_whitespace))
}

fn output(text: &str) -> bool {
    let raw = text.trim_start_matches(['-', '*', ' ']).to_ascii_lowercase();
    let count = raw.trim_start_matches(|c: char| c.is_ascii_digit());
    raw.starts_with("$ ")
        || raw.starts_with("test result:")
        || raw.starts_with("running ") && raw.ends_with(" tests")
        || count.len() < raw.len()
            && [" tests passed", " tests failed", " passed", " failed"].iter().any(|s| count.starts_with(s))
}

fn fence(line: &str) -> Option<&str> {
    let ch = line.chars().next()?;
    if !matches!(ch, '`' | '~') {
        return None;
    }
    let count = line.len() - line.trim_start_matches(ch).len();
    (count >= 3).then_some(&line[..count])
}

#[derive(Default)]
struct Sections {
    open: Vec<(usize, usize, Context)>,
    label: Option<Context>,
    last: usize,
}

impl Sections {
    fn context(&self) -> Context {
        self.open.last().map(|(_, _, ctx)| *ctx).unwrap_or_default()
    }

    fn close(&mut self, map: &mut Map, level: usize) {
        while let Some(&(parent, at, _)) = self.open.last() {
            if parent < level {
                break;
            }
            if let Entry::Heading { end, .. } = &mut map.entries[at] {
                *end = self.last;
            }
            self.open.pop();
        }
    }

    fn start(&mut self, map: &mut Map, level: usize, text: &str, line: usize) {
        // A digest keeps all six levels. The brief's impl_log::index intentionally puts # and ## at the same level.
        self.close(map, level);
        let marks = Marks::read(text);
        if marks.trace {
            map.trace_at = Some(map.entries.len());
        }
        let context = self.context().under(marks, line);
        map.last_next = map.last_next.max(context.next);
        self.open.push((level, map.entries.len(), context));
        map.entries.push(Entry::Heading { text: text.into(), start: line, end: line });
        self.label = None;
    }
}

impl Map {
    pub fn read(text: &str) -> Self {
        let mut map = Self::default();
        let mut sections = Sections::default();
        let mut seen = HashSet::new();
        let rows = lines(text).map(str::trim).collect::<Vec<_>>();
        let mut at = 0;
        while at < rows.len() {
            let line = at + 1;
            let row = rows[at];
            at += 1;
            if row.is_empty() {
                continue;
            }
            if let Some(level) = heading(row) {
                sections.start(&mut map, level, row, line);
                sections.last = line;
                continue;
            }
            let section = sections.context();
            if let Some(start) = fence(row) {
                let first = at;
                while at < rows.len() && !rows[at].starts_with(start) {
                    at += 1;
                }
                let context = sections.label.unwrap_or(section);
                if at < rows.len()
                    && at - first <= 3
                    && (context.decisions || context.open || context.next != 0)
                    && !rows[first..at].iter().any(|line| output(line))
                {
                    map.entries.push(Entry::Item { text: rows[first - 1..=at].join("\n"), keep: Keep::Full, next: context.next });
                }
                at += usize::from(at < rows.len());
                sections.last = at;
                continue;
            }
            let table = row.starts_with('|');
            let mut item = row.to_owned();
            while !table && !item.ends_with(':') && at < rows.len() {
                let other = rows[at];
                if other.is_empty()
                    || heading(other).is_some()
                    || list(other)
                    || other.starts_with('|')
                    || fence(other).is_some()
                    || trace::starts_row(other)
                    || other.starts_with("Verdict:")
                    || other.starts_with("Veredicto:")
                {
                    break;
                }
                item.push(' ');
                item.push_str(other);
                at += 1;
            }
            sections.last = at;
            if output(&item) || map.trace.record(line, &item, section.trace) {
                continue;
            }
            if table
                && (section.trace
                    || row.chars().all(|c| "| :-".contains(c))
                    || row.trim_start_matches('|').trim_start().starts_with("R |"))
            {
                continue;
            }
            let marks = Marks::read(&item);
            if !list(row) && !table {
                sections.label = None;
                if item.trim_end_matches('*').ends_with(':') {
                    sections.label = Some(section.under(marks, line));
                    if marks.next {
                        map.last_next = line;
                    }
                }
            }
            let context = sections.label.unwrap_or(section);
            let issue = marks.issue() || context.open;
            let (keep, text) = if marks.verdict || marks.unfixed {
                (Keep::Full, item)
            } else if issue {
                (Keep::Issue, item)
            } else if context.review || marks.review {
                (Keep::Finding, item)
            } else if context.decisions || context.next != 0 || marks.decision || marks.deviation || marks.reason || marks.next {
                (Keep::Item, item)
            } else {
                (Keep::Full, values::narrative(&item))
            };
            let next = if issue || marks.verdict { 0 } else { context.next };
            if !text.is_empty() && seen.insert((next, text.clone())) {
                map.entries.push(Entry::Item { text, keep, next });
            }
        }
        sections.close(&mut map, 0);
        map
    }

    pub fn body(&self, cap: usize) -> String {
        let mut out = Vec::new();
        let mut seen = HashSet::new();
        for (at, entry) in self.entries.iter().enumerate() {
            match entry {
                Entry::Heading { text, start, end } => {
                    seen.clear();
                    if !out.is_empty() {
                        out.push(String::new());
                    }
                    out.push(format!("{text} [L{start}-{end}]"));
                    if self.trace_at == Some(at) {
                        self.trace.render(cap, &mut out);
                    }
                }
                Entry::Item { text, keep, next } if *next == 0 || *next == self.last_next => {
                    out.push(values::compact(text, *keep, cap, &mut seen));
                }
                _ => (),
            }
        }
        if self.trace_at.is_none() {
            if !out.is_empty() {
                out.push(String::new());
            }
            out.push(trace::TITLE.into());
            self.trace.render(cap, &mut out);
        }
        out.push(String::new());
        out.join("\n")
    }
}
