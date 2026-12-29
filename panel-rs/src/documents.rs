//! The documents of the panel: the reports that agents left beside a log, and the texts of a feature.
use std::io::Read;

use crate::chars::digit;
use crate::digest::sha256;
use crate::files::{base_name, entries, is_link, join, open, read_bytes, real};
use crate::json::{Json, Object};
use crate::raw::Raw;
#[path = "decision.rs"]
mod decision;
#[path = "spec_text.rs"]
mod spec_text;
use crate::read::folders_of;
use crate::text::{clean_lines, decoded, number, path, word_of};
use crate::trouble::{Found, Notes, Problem};

/// Bytes of a report and of its header; reports of a repository.
const REPORT: u64 = 512 * 1024;
const HEAD: usize = 16384;
const KEPT: usize = 50;
/// The fields of a header, and the characters of each one.
const FIELDS: [(&str, usize); 5] = [("title", 200), ("by", 100), ("feature", 100), ("ask", 2000), ("order", 100)];
type Header = [Option<String>; FIELDS.len()];
const TEXTS: [&str; 3] = ["requirements", "design", "tasks"];

/// A report as the listing says it.
#[derive(Clone, Debug)]
pub struct Report {
    fields: Header,
    pub id: String,
    at: u64,
    waits: bool,
    answered: bool,
    own: Option<bool>,
    pub path: String,
}

impl Report {
    pub(crate) fn asks(&self) -> bool {
        self.fields[3].is_some()
    }

    pub(crate) fn order(&self) -> Option<&str> {
        self.fields[4].as_deref()
    }

    pub(crate) fn link(&mut self, own: bool, answered: bool, title: Option<&str>) {
        self.own = Some(own);
        self.answered |= answered;
        if self.fields[0].as_deref().is_some_and(|s| s.starts_with("Answer of "))
            && let Some(title) = title.filter(|s| !s.is_empty())
        {
            self.fields[0] = Some(title.into());
        }
    }

    pub fn put(&self, object: &mut Object) {
        FIELDS.iter().zip(&self.fields).for_each(|((name, _), value)| {
            object.put(name, value);
        });
        object.put("id", &self.id).put("at", &self.at).put("waits", &self.waits).put("answered", &self.answered);
        if let Some(own) = self.own {
            object.put("own", &own);
        }
    }
}

impl Json for Report {
    fn write(&self, out: &mut String) {
        let mut object = Object::new(out);
        self.put(&mut object);
        object.end();
    }
}

fn place(said: &[u8], what: &[u8]) -> Option<usize> {
    said.windows(what.len()).position(|part| part == what)
}

/// The fields of a header, and where the text begins. A header that is broken, or of another thing, is text.
fn head(said: &[u8]) -> (Header, usize) {
    let (mut found, mut seen) = ([const { None }; FIELDS.len()], [false; FIELDS.len()]);
    let end = place(&said[..said.len().min(HEAD)], b"\n---\n").filter(|_| said.starts_with(b"---\n"));
    for line in end.map(|end| decoded(said.get(4..end).unwrap_or_default())).unwrap_or_default().split('\n') {
        let Some((name, value)) = line.split_once(':') else { continue };
        if let Some(place) = FIELDS.iter().position(|(field, _)| *field == name).filter(|&place| !seen[place]) {
            (seen[place], found[place]) = (true, word_of(value, FIELDS[place].1));
        }
    }
    (found, end.filter(|_| seen.contains(&true)).map_or(0, |end| end + 5))
}

fn headed(place: &str, home: &[String]) -> Found<Header> {
    let mut said = Vec::new();
    open(place, home)?.take(HEAD as u64).read_to_end(&mut said)?;
    Ok(head(&said).0)
}

/// When a report was left and its title, by its name: `(\d{13})-([a-z0-9-]{1,60})\.md`.
fn named(name: &str) -> Option<(u64, &str)> {
    let (at, title) = name.strip_suffix(".md")?.split_once('-')?;
    let is_title = (1..=60).contains(&title.len()) && title.bytes().all(|one| matches!(one, b'a'..=b'z' | b'0'..=b'9' | b'-'));
    (is_title && at.chars().count() == 13 && at.chars().all(|one| digit(one).is_some())).then(|| (number(at) / 1000, title))
}

/// The reports beside the log of a project, the newest first.
pub fn reports(folder: Option<&str>, notes: &mut Notes) -> Vec<Report> {
    let Some(folder) = folder else { return Vec::new() };
    let home = [real(folder)];
    let held = notes.attempt("reports", &join(folder, "reports"), entries(folder, "reports", &home)).unwrap_or_default();
    let all = held.iter().rev().filter_map(|(name, place)| Some((named(name)?, place))).filter(|(_, place)| !is_link(place));
    let mut found = Vec::new();
    for (number, ((at, title), place)) in all.enumerate() {
        let waits = crate::held::held(place);
        if number >= KEPT && !waits {
            continue;
        }
        let Some(mut fields) = notes.attempt("reports", place, headed(place, &home)) else { continue };
        fields[0].get_or_insert_with(|| title.replace('-', " "));
        let id = sha256(path(place).as_os_str().as_encoded_bytes())[..24].into();
        let answered = held.contains_key(&sidecar(base_name(place)));
        found.push(Report { fields, id, at, path: place.clone(), waits, answered, own: None });
    }
    found
}

/// A text as it is shown: with one kind of end of line, without tabs, and clean.
fn shown(said: &[u8]) -> String {
    clean_lines(&plain(said), usize::MAX)
}

fn plain(said: &[u8]) -> String {
    let (said, mut text, mut column) = (decoded(said).replace("\r\n", "\n").replace('\r', "\n"), String::new(), 0);
    for one in said.chars() {
        let wide = if one == '\t' { 4 - column % 4 } else { 1 };
        if one == '\t' {
            text.extend(std::iter::repeat_n(' ', wide))
        } else {
            text.push(one)
        }
        column = if one == '\n' { 0 } else { column + wide };
    }
    text
}

fn sidecar(place: &str) -> String {
    format!("{}.answer.md", place.strip_suffix(".md").unwrap_or(place))
}

/// An answer is plain text, even when it starts with a report header.
pub fn answer(place: &str) -> Option<String> {
    let folder = place.rsplit_once('/').map_or("", |(folder, _)| folder);
    read_bytes(&sidecar(place), REPORT, &[folder.to_string()]).ok().map(|said| shown(&said))
}

/// The text of a report, or None when it can no longer be read.
pub fn report(place: &str) -> Option<String> {
    let folder = place.rsplit_once('/').map_or("", |(folder, _)| folder);
    let said = read_bytes(place, REPORT, &[folder.to_string()]).ok()?;
    Some(shown(&said[head(&said).1..]))
}

/// The texts of a feature, and what could not be read of them.
pub struct Spec {
    texts: [Option<String>; 3],
    pub(crate) decision: decision::Decision,
    problems: Vec<Problem>,
}

impl Json for Spec {
    fn write(&self, out: &mut String) {
        struct Texts<'a>(&'a [Option<String>]);
        impl Json for Texts<'_> {
            fn write(&self, out: &mut String) {
                let mut object = Object::new(out);
                TEXTS.iter().zip(self.0).for_each(|(name, text)| {
                    object.put(name, text);
                });
                object.end();
            }
        }
        let mut object = Object::new(out);
        object.put("texts", &Texts(&self.texts)).put("problems", &self.problems).put("decision", &self.decision);
        object.end();
    }
}

/// The texts of a feature, from the worktree in which its spec was found; or None.
pub fn spec(raw: &Raw, key: &str) -> Option<Spec> {
    let item = raw.features.iter().find(|item| item.key == key && item.spec.is_some())?;
    let directory = join(item.spec_in.as_ref()?, item.spec.as_ref()?);
    let mut notes = Notes::default();
    let folders = folders_of(&raw.worktrees);
    let snapshot = spec_text::Snapshot::read(&directory, &folders, &mut notes);
    let decision = decision::decide(raw, item, &folders, &snapshot);
    Some(Spec { texts: snapshot.texts, problems: notes.problems, decision })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_header_is_only_one_with_a_field_that_is_known() {
        let (fields, from) = head(b"---\ntitle: A: b \nby:\nother: x\ntitle: c\n---\ntext");
        assert_eq!((fields[0].as_deref(), fields[1].as_deref(), from), (Some("A: b"), None, 43));
        assert_eq!(head(b"---\nother: x\n---\ntext").1, 0);
        assert_eq!((head(b"---\n---\ntext").1, head(b"a\n---\n").1, head(b"").1), (0, 0, 0));
    }

    #[test]
    fn a_name_says_when_and_what() {
        assert_eq!(named("1766318400123-a-title.md"), Some((1_766_318_400, "a-title")));
        for name in ["176631840012-a.md", "1766318400123-A.md", "1766318400123-.md", "1766318400123-a.txt", "1766318400123.md"] {
            assert_eq!(named(name), None, "{name}");
        }
        assert_eq!(shown(b"a\tb\r\n\tc\rd"), "a   b\n    c\nd");
    }
}
