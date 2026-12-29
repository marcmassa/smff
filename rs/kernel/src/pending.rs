//! What is left to write in a new project. Only a marker alone on a line is an instruction.
use std::path::Path;

use base::chars::{is_space, is_word};
use base::error::{Found, Trouble};
use base::json::Value;
use base::text::{decoded, from_os, from_system, strip};

use crate::inventory::{self, document, lines};
use crate::look;
use crate::python::{Broken, loads, os_error, utf8};

pub const BRIEF: &str = "PROJECT.md";
pub const FEATURES: &str = "feature_list.json";
pub const SECTIONED: [&str; 2] = [BRIEF, "DESIGN.md"];
pub const WORD: &str = "smff:write";

#[derive(Clone, Debug, Eq, Ord, PartialEq, PartialOrd)]
pub struct Place {
    pub file: String,
    pub line: usize,
    pub what: String,
}

pub fn is_new(root: &Path, framework: &Path) -> Found<bool> {
    let brief = root.join(BRIEF);
    if inventory::seen(look::seen, &brief)?.is_some_and(|meta| meta.is_file()) {
        return Ok(true);
    }
    let installed = inventory::load(root, framework)?;
    Ok(installed.as_ref().and_then(|d| d.get("files")).and_then(|files| files.get(BRIEF)).is_some())
}

pub fn marker(line: &str) -> Option<String> {
    let tail = strip(line).strip_prefix("<!--")?.trim_start_matches(is_space).strip_prefix(WORD)?;
    if !tail.starts_with(is_space) && !tail.starts_with("-->") {
        return None;
    }
    let instruction = tail.strip_suffix("-->")?;
    (!instruction.contains('\n')).then(|| strip(instruction).to_owned())
}

// Remove only complete comments. The newlines align the visible text with the original lines carrying markers.
fn shown(mut text: &str) -> String {
    let mut visible = String::new();
    while let Some((before, comment)) = text.split_once("<!--") {
        let Some((inside, after)) = comment.split_once("-->") else { break };
        visible.push_str(before);
        visible.extend(inside.matches('\n').map(|_| '\n'));
        text = after;
    }
    visible.push_str(text);
    visible
}

fn fence(line: &str) -> Option<(&str, &str)> {
    let first = line.chars().next()?;
    if !matches!(first, '`' | '~') {
        return None;
    }
    let rest = line.trim_start_matches(first);
    let mark = &line[..line.len() - rest.len()];
    (mark.len() >= 3 && (first == '~' || !rest.contains(first))).then_some((mark, rest))
}

fn heading(line: &str) -> Option<(usize, &str)> {
    let title = line.trim_start_matches('#');
    let level = line.len() - title.len();
    if !(1..=6).contains(&level) || !title.is_empty() && !title.starts_with(is_space) {
        return None;
    }
    let title = title.trim_end_matches(is_space);
    let before = title.trim_end_matches('#');
    Some((level, strip(if before.ends_with(is_space) { before } else { title })))
}

/// A deeper heading alone does not fill the sections above it. Keep their line numbers until a sibling closes
/// them or a line of content fills them all. At most six headings are open.
pub fn of_document(text: &str, sectioned: bool) -> Vec<(usize, String)> {
    let mut found = Vec::new();
    let mut empty = Vec::new();
    let visible = if sectioned { shown(text) } else { String::new() };
    let mut block: Option<&str> = None;
    let mut shown = visible.split('\n');
    let report = |(_, line, title)| (line, format!("Write the section \"{title}\": it is empty"));
    for (index, whole) in text.split('\n').enumerate() {
        let number = index + 1;
        let instruction = marker(whole);
        let marked = instruction.is_some();
        if let Some(what) = instruction {
            found.push((number, if what.is_empty() { "Write this part".into() } else { what }));
        }
        if !sectioned {
            continue;
        }
        let line = shown.next().unwrap();
        let start = line.trim_start_matches(' ');
        let indented = line.len() - start.len() > 3;
        if !indented && let Some((mark, rest)) = fence(start) {
            match block {
                None => {
                    block = Some(mark);
                    continue;
                }
                Some(open) if mark.starts_with(open) && strip(rest).is_empty() => {
                    block = None;
                    continue;
                }
                _ => (),
            }
        }
        if !indented
            && block.is_none()
            && let Some((level, title)) = heading(start)
        {
            let at = empty.partition_point(|(above, _, _)| *above < level);
            found.extend(empty.drain(at..).map(report));
            empty.push((level, number, title));
        } else if marked || line.chars().any(|c| c != '_' && is_word(c)) {
            empty.clear();
        }
    }
    found.extend(empty.into_iter().map(report));
    found.sort();
    found
}

pub fn of_features(text: &str) -> Found<Vec<(usize, String)>> {
    let invalid = |why: String| Trouble::Other(format!("{FEATURES} is not a JSON object: {why}"));
    let data = match loads(text) {
        Err(Broken::Deep) => return Err(Trouble::Refused(format!("{FEATURES} is nested too deep"))),
        Err(Broken::Said(why)) => return Err(invalid(why)),
        Ok(data) => data,
    };
    if data.dict().is_none() {
        return Err(invalid(inventory::missing_get(&data)));
    }
    let mut found = Vec::new();
    let line = |key| text[..text.find(key).unwrap_or_default()].matches('\n').count() + 1;
    if let Some(what) = data.get("project").and_then(Value::text).and_then(|s| s.strip_prefix(WORD)).map(strip) {
        found.push((line("\"project\""), if what.is_empty() { "The project's name" } else { what }.to_owned()));
    }
    if !data.get("features").is_some_and(Value::is_true) {
        found.push((line("\"features\""), format!("Add the first features of {BRIEF}")));
    }
    found.sort();
    Ok(found)
}

pub fn pending(root: &Path) -> Found<Vec<Place>> {
    let mut steering = Vec::new();
    // Path.glob follows the named directory, and skips the errors of its list. document checks each target.
    let folder = root.join("steering");
    if inventory::seen(look::seen, &folder)?.is_some_and(|meta| meta.is_dir()) {
        let failed = |error: std::io::Error| Trouble::Refused(os_error(&error, &folder).to_string());
        for entry in folder.read_dir().map_err(failed)? {
            let name = from_os(&entry.map_err(failed)?.file_name());
            if name.ends_with(".md") {
                steering.push(format!("steering/{name}"));
            }
        }
    }
    steering.sort();
    let mut found = Vec::new();
    let names = [BRIEF, "README.md", "DESIGN.md"].into_iter().chain(steering.iter().map(String::as_str));
    for name in names.chain([FEATURES]) {
        let Some(bytes) = document(root, name)? else { continue };
        let places = if name == FEATURES {
            of_features(&lines(&utf8(bytes)?))?
        } else {
            let text = from_system(lines(&decoded(&bytes)).as_bytes());
            of_document(&text, SECTIONED.contains(&name))
        };
        found.extend(places.into_iter().map(|(line, what)| Place { file: name.into(), line, what }));
    }
    Ok(found)
}

pub fn left(root: &Path, framework: &Path, name: Option<&str>) -> Found<Vec<Place>> {
    // Python treats an invalid inventory as an old project. Never turn a refused or unstable read into success.
    match is_new(root, framework) {
        Ok(false) | Err(Trouble::Other(_)) => return Ok(Vec::new()),
        Err(error) => return Err(error),
        Ok(true) => (),
    }
    let Some(name) = name.filter(|s| !s.is_empty()) else { return pending(root) };
    // The path to check can have any spelling. Only an exact name selects a place below.
    let blank = |bytes: Vec<u8>| bytes.iter().all(|b| matches!(b, b' ' | b'\t'..=b'\r'));
    if document(root, name)?.is_none_or(blank) {
        return Ok(vec![Place {
            file: name.into(),
            line: 1,
            what: "This file is missing or empty: restore it, or copy it from .agents/skeletons/ of SMFF".into(),
        }]);
    }
    Ok(pending(root)?.into_iter().filter(|place| place.file == name).collect())
}

#[cfg(test)]
#[path = "../tests/unit/pending.rs"]
mod tests;
