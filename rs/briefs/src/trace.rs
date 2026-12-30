//! `trace`: which tests each requirement of a feature has, by the names of the tests that it added.
use std::collections::{BTreeMap, BTreeSet};

use base::chars::is_word;
use base::error::{Found, Trouble, wrong};
use base::files::{join, open, plain_path};
use base::text::{decoded, path, squeezed, strip};
use kernel::impl_log;
use kernel::look;
use kernel::safe_fs::{self, Name};

use crate::added::{Files, added};
use crate::phase::Place;
use crate::project::{Project, field, label};
use crate::table::{self, Old};
use crate::tasks::requirements;

const LARGEST: u64 = 2 * 1024 * 1024;
const MODES: [&str; 7] = [".each", ".only", ".skip", ".concurrent", ".todo", ".failing", ".serial"];

pub struct Asked<'a> {
    pub root: &'a str,
    pub id: Option<&'a str>,
    pub workdir: Option<&'a str>,
    pub base: Option<&'a str>,
    pub all: bool,
    pub write: bool,
    pub force: bool,
}

pub enum Said {
    Whole(String),
    /// A requirement has no test.
    Lacks(String),
    /// The table that is there is better, and nothing was written.
    NotWritten(String),
}

/// The numbers at the start of the name of a function: `test_r1_r2_reads`, `h3_r4_waits`.
fn of_function(name: &str) -> Vec<u64> {
    let name = name.to_ascii_lowercase();
    let mut rest = name.strip_prefix("test").map_or(name.as_str(), |rest| rest.strip_prefix('_').unwrap_or(rest));
    let mut found = Vec::new();
    while let Some(after) = rest.strip_prefix(|one: char| one.is_ascii_lowercase()) {
        let end = after.trim_start_matches(|one: char| one.is_ascii_digit());
        let digits = &after[..after.len() - end.len()];
        let Some(next) = end.strip_prefix('_').filter(|_| !digits.is_empty()) else { break };
        if rest.starts_with('r') {
            found.push(base::text::number(digits));
        }
        rest = next;
    }
    found
}

/// The numbers at the start of a title: `R1, R2: it waits`.
fn of_title(title: &str) -> Vec<u64> {
    let mut found = Vec::new();
    let mut rest = title;
    while let Some(after) = rest.strip_prefix('R') {
        let end = after.trim_start_matches(|one: char| one.is_ascii_digit());
        if end.len() == after.len() || end.starts_with(is_word) {
            break;
        }
        found.push(base::text::number(&after[..after.len() - end.len()]));
        rest = end.trim_start_matches(|one: char| one.is_whitespace() || ",/&:+–—-".contains(one));
    }
    found
}

fn quote(one: u8) -> bool {
    matches!(one, b'\'' | b'"' | b'`')
}

/// Past the text in quotes that begins at `at`.
fn past_text(text: &[u8], at: usize) -> usize {
    let mut end = at + 1;
    while end < text.len() && text[end] != text[at] {
        end += if text[end] == b'\\' { 2 } else { 1 };
    }
    (end + 1).min(text.len())
}

/// Past the brackets, or the text, that begin at `at`.
fn past(text: &[u8], mut at: usize) -> usize {
    let mut open = Vec::new();
    while at < text.len() {
        let one = text[at];
        if quote(one) {
            at = past_text(text, at);
            if open.is_empty() {
                return at;
            }
            continue;
        }
        match one {
            b'(' => open.push(b')'),
            b'[' => open.push(b']'),
            b'{' => open.push(b'}'),
            _ if open.last() == Some(&one) => {
                open.pop();
                if open.is_empty() {
                    return at + 1;
                }
            }
            _ => (),
        }
        at += 1;
    }
    at
}

fn blank(text: &[u8], at: usize) -> usize {
    at + text[at.min(text.len())..].iter().take_while(|one| one.is_ascii_whitespace()).count()
}

/// The title of a call of `it` or `test` whose word ends at `at`, and where it is. One that is off has none.
fn title(text: &str, mut at: usize) -> Option<(String, usize)> {
    let bytes = text.as_bytes();
    let (mut each, mut off) = (false, false);
    while let Some(mode) = MODES.iter().find(|mode| text[at..].starts_with(**mode)) {
        each |= *mode == ".each";
        off |= matches!(*mode, ".skip" | ".todo");
        at += mode.len();
    }
    at = blank(bytes, at);
    if off || !matches!(bytes.get(at), Some(b'(' | b'`')) {
        return None;
    }
    if each {
        at = blank(bytes, past(bytes, at));
    }
    if bytes.get(at) != Some(&b'(') {
        return None;
    }
    at = blank(bytes, at + 1);
    let mark = *bytes.get(at).filter(|one| quote(**one))?;
    let end = past_text(bytes, at) - 1;
    // One that nobody closes is no title.
    let said = text.get(at + 1..end).filter(|_| bytes[end] == mark)?;
    if mark != b'`' && said.contains('\n') {
        return None;
    }
    let mark = char::from(mark);
    // A code of Markdown, in one line.
    Some((squeezed(&said.replace(&format!("\\{mark}"), &mark.to_string())).replace('`', "'"), at))
}

/// The requirements that the name of a test says, in any language.
pub fn numbers(name: &str) -> Vec<u64> {
    let found = of_title(name);
    if found.is_empty() { of_function(name) } else { found }
}

/// Whether all of a line is a comment.
fn comment(line: &str) -> bool {
    let line = strip(line);
    ["//", "/*", "*", "--"].iter().any(|mark| line.starts_with(mark))
        || line.strip_prefix('#').is_some_and(|rest| !rest.starts_with(['[', '!']))
}

/// Whether what is above the function at `at`, or before it in its line, says that no run has it: `#[ignore]`, `@skip`. One with a
/// condition, `@skipif`, may run.
fn off(text: &str, at: usize) -> bool {
    let ignored = |line: &str| {
        let rest = |part: &str| strip(part).strip_prefix("ignore").is_some_and(|rest| !rest.starts_with(is_word));
        line.split("#[").skip(1).any(rest)
    };
    for (above, line) in text[..at].rsplit('\n').map(strip).enumerate() {
        if let Some(name) = line.strip_prefix('@') {
            let name = name.split(|one| !is_word(one) && one != '.').next().unwrap_or_default();
            if name.rsplit('.').next() == Some("skip") {
                return true;
            }
        } else if above == 0 || line.starts_with("#[") && line.ends_with(']') {
            if ignored(line) {
                return true;
            }
        } else if !comment(line) && line.split(|one| !is_word(one)).any(|word| matches!(word, "fn" | "def" | "func" | "class")) {
            return false;
        }
    }
    false
}

/// Each test of a text that names a requirement: its numbers, its name and where it is.
fn tests_of(text: &str) -> Vec<(Vec<u64>, String, usize)> {
    let mut found = Vec::new();
    let (mut before, mut end) = ("", 0);
    let mut at = 0;
    while let Some(next) = text[at..].find(is_word) {
        let start = at + next;
        at = text[start..].find(|one| !is_word(one)).map_or(text.len(), |size| start + size);
        let word = &text[start..at];
        if matches!(before, "fn" | "def" | "func") && text[end..start].chars().all(char::is_whitespace) {
            let numbers = of_function(word);
            if !numbers.is_empty() && !comment(line(text, start)) && !off(text, start) {
                found.push((numbers, word.to_string(), start));
            }
        }
        if matches!(word, "it" | "test")
            && let Some((title, place)) = title(text, at)
            && !comment(line(text, start))
        {
            found.push((of_title(&title), title, place));
        }
        (before, end) = (word, at);
    }
    found.retain(|(numbers, ..)| !numbers.is_empty());
    found
}

fn line(text: &str, at: usize) -> &str {
    let start = text[..at].rfind('\n').map_or(0, |end| end + 1);
    &text[start..text[at..].find('\n').map_or(text.len(), |end| at + end)]
}

/// The text of a file that can have tests. None: one that is deleted, a link, the folder of another repository, or Markdown, where a
/// test is only shown.
fn searchable(work: &str, name: &str) -> Found<Option<String>> {
    let lower = name.to_ascii_lowercase();
    if [".md", ".mdx", ".markdown"].iter().any(|end| lower.ends_with(end)) {
        return Ok(None);
    }
    let place = join(work, name);
    let Some(info) = look::entry(&path(&place))?.filter(std::fs::Metadata::is_file) else { return Ok(None) };
    if info.len() > LARGEST {
        return wrong("it is over 2 MB");
    }
    match open(&place, &[work.to_string()]).and_then(read) {
        Ok(bytes) => Ok(Some(decoded(&bytes).into_owned())),
        Err(Trouble::Missing(_)) => Ok(None),
        Err(why) => Err(why),
    }
}

/// The tests of each requirement, `file::test`, in the lines that the feature wrote; and how many files were searched.
fn named(work: &str, files: &Files, notes: &mut Vec<String>) -> (BTreeMap<u64, Vec<String>>, usize) {
    let mut found: BTreeMap<u64, Vec<String>> = BTreeMap::new();
    let mut searched = 0;
    for (name, wrote) in files {
        let text = match searchable(work, name) {
            Ok(Some(text)) => text,
            Ok(None) => continue,
            Err(why) => {
                notes.push(format!("{name} was not searched: {why}"));
                continue;
            }
        };
        searched += 1;
        for (numbers, test, at) in tests_of(&text) {
            if !wrote.has(line(&text, at)) {
                continue;
            }
            for one in numbers {
                found.entry(one).or_default().push(format!("{name}::{test}"));
            }
        }
    }
    for tests in found.values_mut() {
        tests.sort();
        tests.dedup();
    }
    (found, searched)
}

/// Of the tests that a table names, those that are in their file and run, also of before this feature.
fn standing(work: &str, named: BTreeSet<String>) -> BTreeSet<String> {
    let mut files: BTreeMap<String, BTreeSet<String>> = BTreeMap::new();
    let mut there = |code: &String| {
        let Some((name, test)) = code.split_once("::").filter(|(name, _)| plain_path(name)) else { return false };
        let tests = files.entry(name.into()).or_insert_with(|| {
            let text = searchable(work, name).ok().flatten().unwrap_or_default();
            tests_of(&text).into_iter().map(|(_, test, _)| test).collect()
        });
        tests.contains(test)
    };
    named.into_iter().filter(|code| there(code)).collect()
}

fn read(file: std::fs::File) -> Found<Vec<u8>> {
    use std::io::Read;
    let mut said = Vec::new();
    file.take(LARGEST + 1).read_to_end(&mut said)?;
    Ok(said)
}

pub fn trace(asked: &Asked) -> Found<Said> {
    let project = Project::at(asked.root)?;
    let feature = project.feature(asked.id)?;
    let folder = project.spec_with_tasks(&feature)?;
    let Some(text) = project.text(&format!("{folder}/requirements.md"))? else {
        return wrong(format!("{folder}/requirements.md is not there"));
    };
    let numbers: Vec<u64> = requirements(&text).into_keys().collect();
    if numbers.is_empty() {
        return wrong(format!("{} defines no R<n>", label(&feature)));
    }
    let place = Place::of(&project, asked.workdir)?;
    let (files, mut notes) = added(&path(place.work()), project.root(), asked.base, asked.all)?;
    let (found, searched) = named(place.work(), &files, &mut notes);
    let log = impl_log::path(&feature);
    let name = Name::new(&log)?;
    // One that is not a text is an error: to write it again would lose what cannot be read.
    let before = safe_fs::read_text(project.root(), &name)?;
    let text = before.as_deref().unwrap_or_default();
    let old = Old::of(text);
    let new = table::new(&numbers, &found, &old, &standing(place.work(), old.made()));
    let mut said = vec![format!(
        "trace: {} — {} requirements, {} with a named test, {} tests in {} files",
        field(&feature, "id"),
        numbers.len(),
        numbers.iter().filter(|one| found.contains_key(one)).count(),
        found.values().map(Vec::len).sum::<usize>(),
        searched
    )];
    let missing: Vec<String> = new.missing.iter().map(|one| format!("R{one}")).collect();
    said.push(format!("without a test: {}", if missing.is_empty() { "none".into() } else { missing.join(", ") }));
    if !new.lost.is_empty() {
        let rows: Vec<String> = new.lost.iter().map(|one| format!("R{one}")).collect();
        notes.insert(0, format!("the table names no test that is there and runs for {}", rows.join(", ")));
    }
    said.extend(notes.iter().map(|note| format!("note: {note}")));
    if !asked.write {
        said.extend([String::new(), new.text]);
    } else {
        let refused = if asked.force {
            None
        } else if !old.is_there() {
            table::elsewhere(text).map(|(title, tests)| {
                format!(
                    "{log} already has a table of requirements under \"{title}\" ({tests} tests named), written by hand; this would add \
                     a second one. Keep that one, or pass --force to add this"
                )
            })
        } else if new.named * 2 < old.named {
            Some(format!(
                "the table in {log} names {} tests and the new one only {}, from {} files. Check --base (after a merge: the main line \
                 as it was before it), or pass --force to replace the table anyway",
                old.named, new.named, searched
            ))
        } else {
            None
        };
        if let Some(why) = refused {
            said.push(format!("not written: {why}."));
            return Ok(Said::NotWritten(said.join("\n")));
        }
        safe_fs::replace_if_unchanged(project.root(), &name, before.as_deref(), &old.replaced(text, &new))?;
        said.push(format!("written to {log}"));
    }
    let said = said.join("\n");
    Ok(if missing.is_empty() { Said::Whole(said) } else { Said::Lacks(said) })
}

#[cfg(test)]
#[path = "../tests/unit/trace.rs"]
mod tests;
