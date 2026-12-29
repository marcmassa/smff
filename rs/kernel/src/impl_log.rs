//! `impl_log.py`: which sections of the log of a feature, `progress/impl_<name>.md`, somebody has to read.
use std::collections::BTreeMap;
use std::path::Path;

use base::chars::{digit, is_space, is_word};
use base::error::{Found, wrong};
use base::files::{LIST, MANIFEST};
use base::json::{Value, parse};
use base::text::{lines, number, squeezed, strip};

use crate::look;
use crate::python::str_of;

pub const BUDGET: i64 = 40;
const LISTED: usize = 20;

/// The lines of a title and all that is under it, from 1.
#[derive(Clone, Debug, Eq, Ord, PartialEq, PartialOrd)]
pub struct Section {
    pub start: usize,
    pub end: usize,
    pub title: String,
}

pub type Chosen = (Section, Vec<&'static str>);

pub fn path(feature: &Value) -> String {
    format!("progress/impl_{}.md", str_of(feature.get("name").unwrap_or(&Value::Null)))
}

fn heading(line: &str) -> Option<(usize, &str)> {
    let rest = line.trim_start_matches('#');
    let level = line.len() - rest.len();
    if !(1..=6).contains(&level) || !rest.starts_with(is_space) {
        return None;
    }
    let title = strip(strip(rest).trim_end_matches('#'));
    (!title.is_empty()).then_some((level.max(2), title))
}

pub fn index(text: &str) -> Vec<Section> {
    let mut sections: Vec<Section> = Vec::new();
    let mut open: Vec<(usize, usize)> = Vec::new();
    let mut fenced = false;
    let mut last = 0;
    for (i, line) in lines(text).enumerate() {
        let trimmed = strip(line);
        if trimmed.is_empty() {
            continue;
        }
        if trimmed.starts_with("```") || trimmed.starts_with("~~~") {
            fenced = !fenced;
        } else if !fenced && let Some((level, title)) = heading(line) {
            // A pasted report's # title closes the preceding ## section as well.
            while open.last().is_some_and(|&(parent, _)| parent >= level) {
                let (_, at) = open.pop().unwrap();
                sections[at].end = last;
            }
            open.push((level, sections.len()));
            sections.push(Section { start: i + 1, end: i + 1, title: title.into() });
        }
        last = i + 1;
    }
    for (_, at) in open {
        sections[at].end = last;
    }
    sections
}

// The case-insensitive patterns use ASCII plus ñ and ó. Python's re.I also
// matches dotted and dotless i, long s and the Kelvin sign.
fn folded(title: &str) -> String {
    title
        .chars()
        .map(|one| match one {
            'İ' | 'ı' => 'i',
            'ſ' => 's',
            'K' => 'k',
            'Ñ' => 'ñ',
            'Ó' => 'ó',
            _ => one.to_ascii_lowercase(),
        })
        .collect()
}

fn phase(title: &str) -> Option<u64> {
    let first = title.trim_start_matches(|c| !is_word(c));
    let rest = first.strip_prefix("phase").or_else(|| first.strip_prefix("fase"))?.trim_start_matches(is_space);
    let digits = rest.len() - rest.trim_start_matches(|c| digit(c).is_some()).len();
    (digits > 0).then(|| number(&rest[..digits]))
}

pub fn phase_number(position: usize, title: &str) -> u64 {
    phase(&folded(title)).unwrap_or(position as u64 + 1)
}

pub fn phase_heading(position: usize, title: &str) -> String {
    if phase(&folded(title)).is_some() { format!("## {title}") } else { format!("## Phase {} — {title}", position + 1) }
}

fn contains(title: &str, any: &[&str]) -> bool {
    any.iter().any(|word| title.contains(word))
}

fn deviation(title: &str) -> bool {
    contains(title, &["deviat", "desvia", "departure", "diverge"])
}

// A negative word lookbehind. For "open" and "review" a hyphen also joins words.
fn starts(title: &str, word: &str, hyphen: bool, after: impl Fn(&str) -> bool) -> bool {
    title
        .match_indices(word)
        .any(|(i, _)| !title[..i].ends_with(|c| is_word(c) || hyphen && c == '-') && after(&title[i + word.len()..]))
}

fn standalone(title: &str, word: &str) -> bool {
    starts(title, word, true, |rest| !rest.starts_with(|c| is_word(c) || c == '-'))
}

fn open_item(title: &str) -> bool {
    contains(
        title,
        &[
            "question",
            "pregunta",
            "dueño",
            "dueno",
            "blocker",
            "bloque",
            "unresolved",
            "sin resolver",
            "left for later",
            "pending",
            "pendiente",
            "por decidir",
            "abiert",
        ],
    ) || standalone(title, "open")
        || starts(title, "q", false, |rest| {
            let after = rest.trim_start_matches(|c| digit(c).is_some());
            rest.len() != after.len() && !after.starts_with(is_word)
        })
        || title.match_indices("owner").any(|(i, _)| {
            let rest = &title[i + "owner".len()..];
            let after = rest.trim_start_matches(|c| !is_word(c));
            rest.len() != after.len() && (after.starts_with("decision") || after.starts_with("answer"))
        })
}

fn review(title: &str) -> bool {
    standalone(title, "review")
        || standalone(title, "reviews")
        || contains(title, &["revision", "revisión"])
        || starts(title, "ronda", false, |_| true)
        || starts(title, "round", false, |rest| rest.trim_start_matches(is_space).starts_with(|c| digit(c).is_some()))
}

fn trace(title: &str) -> bool {
    starts(title, "r", false, |rest| {
        let rest = rest.strip_prefix("<n>").unwrap_or(rest).trim_start_matches(is_space);
        ["↔", "<->", "→", "->"].iter().any(|arrow| {
            rest.strip_prefix(arrow).is_some_and(|tail| {
                let tail = tail.trim_start_matches(is_space);
                tail.starts_with("test") || tail.starts_with("prueba")
            })
        })
    })
}

fn choose(wanted: Vec<(&Section, &'static str)>) -> Vec<Chosen> {
    let mut reasons: BTreeMap<&Section, Vec<&'static str>> = BTreeMap::new();
    for (entry, why) in wanted {
        let list = reasons.entry(entry).or_default();
        if !list.contains(&why) {
            list.push(why);
        }
    }
    let mut chosen = Vec::new();
    let mut through = 0;
    for (entry, why) in reasons {
        if entry.end > through {
            through = entry.end;
            chosen.push((entry.clone(), why));
        }
    }
    chosen
}

pub fn for_phase(sections: &[Section], previous: Option<u64>) -> Vec<Chosen> {
    let mut wanted = Vec::new();
    let mut latest = None;
    for entry in sections {
        let title = folded(&entry.title);
        let current = phase(&title);
        if previous.is_some_and(|n| n != 0) && current == previous {
            wanted.push((entry, "the previous phase: what this phase must know"));
        }
        if deviation(&title) {
            wanted.push((entry, "deviations"));
        }
        if open_item(&title) {
            wanted.push((entry, "open items, owner questions"));
        }
        if current.is_none() && review(&title) {
            latest = Some(entry);
        }
    }
    if let Some(entry) = latest {
        wanted.push((entry, "the latest review round"));
    }
    choose(wanted)
}

pub fn for_review(sections: &[Section]) -> Vec<Chosen> {
    let mut deviations = Vec::new();
    let mut tables = Vec::new();
    let mut traces = Vec::new();
    for entry in sections {
        let title = folded(&entry.title);
        if deviation(&title) {
            deviations.push((entry, "declared deviation"));
        }
        if contains(&title, &["traceab", "trazab"]) {
            tables.push((entry, "R↔test traceability"));
        } else if trace(&title) {
            traces.push((entry, "R↔test traceability"));
        }
    }
    let mut wanted = if tables.is_empty() { traces } else { tables };
    wanted.extend(deviations);
    choose(wanted)
}

fn read(root: &Path, log: &str) -> Found<Option<Vec<Section>>> {
    let bytes = look::read(&root.join(base::text::path(log)), LIST)?;
    Ok(bytes.map(|bytes| index(&String::from_utf8_lossy(&bytes))))
}

/// The lines of a brief that name the sections of `log` that `choose` takes. `shown` writes its path; `what` needs them.
pub fn pointers(
    root: &Path,
    log: &str,
    choose: &dyn Fn(&[Section]) -> Vec<Chosen>,
    shown: &dyn Fn(&str) -> String,
    what: &str,
) -> Vec<String> {
    let name = shown(log);
    let entries = match read(root, log) {
        Ok(Some(entries)) => entries,
        Ok(None) => return vec![format!("- No implementation log yet (`{name}`): nothing recorded to read.")],
        Err(why) => return vec![format!("- `{name}` cannot be read, so nobody knows what it records: {why}")],
    };
    if entries.is_empty() {
        return vec![format!("- `{name}` has no headings to point into: search it for what you need; do not read it whole.")];
    }
    let chosen = choose(&entries);
    if chosen.is_empty() {
        return vec![format!(
            "- `{name}`: no section of it is about what {what} needs; search it if you must, do not read it whole."
        )];
    }
    let mut lines = vec![format!("- `{name}`: read only these sections, each a ranged read of the lines given:")];
    for (Section { start, end, title }, reasons) in chosen.iter().take(LISTED) {
        lines.push(format!("  - [L{start}-{end}] {} ({})", squeezed(title), reasons.join("; ")));
    }
    if chosen.len() > LISTED {
        lines.push(format!(
            "  - … {} more sections of the same kinds, from L{} on.",
            chosen.len() - LISTED,
            chosen[LISTED].0.start
        ));
    }
    lines.push("  For anything else, search the full log; do not read it whole.".into());
    lines
}

// One that is broken says nothing, as in Python. One that cannot be read is an error.
fn json(file: &Path) -> Found<Option<Value>> {
    Ok(look::read(file, LIST)?.and_then(|bytes| parse(std::str::from_utf8(&bytes).ok()?)))
}

pub fn budget(root: &Path) -> Found<i64> {
    let data = json(&root.join(MANIFEST))?;
    match data.as_ref().and_then(|v| v.get("impl_log")).and_then(|settings| settings.get("phase_section_lines")) {
        None => Ok(BUDGET),
        Some(Value::Int(n)) if *n > 0 => Ok(*n),
        Some(Value::Big(n)) if !n.starts_with('-') => Ok(i64::MAX),
        _ => wrong("impl_log.phase_section_lines must be a whole number above 0"),
    }
}

fn active(root: &Path) -> Found<Vec<String>> {
    let data = json(&root.join("feature_list.json"))?;
    let features = data.as_ref().and_then(|v| v.get("features")).and_then(Value::list).unwrap_or_default();
    Ok(features
        .iter()
        .filter(|item| item.get("status").and_then(Value::text) == Some("in_progress"))
        .filter_map(|item| item.get("name").filter(|v| v.is_true()).map(str_of))
        .collect())
}

/// A line for each section over the budget, in the logs of these features, or of those in progress. It only advises.
pub fn over_budget(root: &Path, names: Option<&[String]>) -> Vec<String> {
    let mut said = Vec::new();
    let limit = budget(root).unwrap_or_else(|error| {
        said.push(format!("log budget: {error}; using {BUDGET}"));
        BUDGET
    });
    let in_progress;
    let names = match names {
        Some(names) => names,
        None => {
            in_progress = active(root).unwrap_or_else(|error| {
                said.push(format!("log budget: {error}"));
                Vec::new()
            });
            &in_progress
        }
    };
    for name in names {
        let log = format!("progress/impl_{name}.md");
        let sections = match read(root, &log) {
            Ok(sections) => sections.unwrap_or_default(),
            Err(error) => {
                said.push(format!("log budget: {error}"));
                continue;
            }
        };
        for Section { start, end, title } in sections {
            let size = end - start + 1;
            if size > limit as usize && phase(&folded(&title)).is_some() {
                let title = squeezed(&title);
                said.push(format!(
                    "log budget: {log} [L{start}-{end}] \"{title}\" has {size} lines (budget {limit}): \
                    keep R→test lines, deviations with their reason, decisions, open items, notes for the next phase"
                ));
            }
        }
    }
    said
}

#[cfg(test)]
#[path = "../tests/unit/impl_log.rs"]
mod tests;
