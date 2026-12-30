//! The manifest is the person's own file. A change of modules writes in its text only where the list and the commands of those modules
//! are: every other byte stays, and what enters is written as what is beside it.
use crate::data::*;
use base::json::{parse, pretty};

use crate::write::sorted;

/// Where a member of an object or of a list is. In a list its value is all of it.
struct Member {
    key: Option<String>,
    start: usize,
    value: usize,
    end: usize,
}

fn after_space(text: &str, at: usize) -> usize {
    text.len() - text[at..].trim_start_matches([' ', '\t', '\r', '\n']).len()
}

/// Where the value that begins there ends. The text was read as JSON before.
fn end_of(text: &str, mut at: usize) -> Option<usize> {
    let (bytes, mut deep) = (text.as_bytes(), 0_usize);
    loop {
        match *bytes.get(at)? {
            b'"' => {
                at += 1;
                while *bytes.get(at)? != b'"' {
                    at += if bytes[at] == b'\\' { 2 } else { 1 };
                }
            }
            b'{' | b'[' => deep += 1,
            b'}' | b']' if deep > 0 => deep -= 1,
            _ if deep > 0 => {}
            b'}' | b']' | b',' | b' ' | b'\t' | b'\r' | b'\n' => return Some(at),
            _ => {
                at += 1;
                continue;
            }
        }
        at += 1;
        if deep == 0 {
            return Some(at);
        }
    }
}

/// The members of the object or the list that opens there, and where it closes.
fn inside(text: &str, opening: usize) -> Option<(Vec<Member>, usize)> {
    let (bytes, mut found, mut at) = (text.as_bytes(), Vec::new(), after_space(text, opening + 1));
    while !matches!(bytes.get(at)?, b'}' | b']') {
        let (start, mut key) = (at, None);
        if bytes[opening] == b'{' {
            let end = end_of(text, at)?;
            key = Some(parse(&text[at..end])?.text()?.to_string());
            at = after_space(text, after_space(text, end) + 1); // after the colon
        }
        let (value, end) = (at, end_of(text, at)?);
        found.push(Member { key, start, value, end });
        at = after_space(text, end);
        if bytes.get(at)? == &b',' {
            at = after_space(text, at + 1);
        }
    }
    Some((found, at))
}

/// Where the value of a key of the manifest begins, and that value.
fn value_of(text: &str, key: &str) -> Option<(usize, Value)> {
    let found = inside(text, text.find('{')?)?.0.into_iter().find(|one| one.key.as_deref() == Some(key))?;
    Some((found.value, parse(&text[found.value..found.end])?))
}

/// The spaces and tabs at the start of its last line.
fn margin(text: &str) -> &str {
    let row = text.rsplit('\n').next().unwrap_or(text);
    &row[..row.len() - row.trim_start_matches([' ', '\t']).len()]
}

/// The text without one member of a list, and without one comma.
fn without(text: &str, opening: usize, place: usize) -> Option<String> {
    let (items, close) = inside(text, opening)?;
    let (start, end) = match (place.checked_sub(1), items.get(1)) {
        (Some(before), _) => (items.get(before)?.end, items.get(place)?.end),
        (None, Some(next)) => (items[0].start, next.start),
        (None, None) => (opening + 1, close),
    };
    Some(format!("{}{}", &text[..start], &text[end..]))
}

/// A value in several lines, each with this margin, or in one.
fn written(value: &Value, lines: Option<(&str, &str)>) -> Option<String> {
    let (mut all, mut out) = (String::new(), String::new());
    pretty(value, 0, &mut all).ok()?;
    for (number, row) in all.split('\n').enumerate() {
        let said = row.trim_start_matches(' ');
        match lines {
            Some((line, unit)) if number > 0 => out += &format!("{line}{}", unit.repeat((row.len() - said.len()) / 2)),
            None if out.ends_with(',') => out.push(' '),
            _ => {}
        }
        out += said;
    }
    Some(out)
}

/// The text with one member more, set apart and indented as its neighbours are.
fn with(text: &str, opening: usize, place: usize, value: &Value, key: Option<&str>) -> Option<String> {
    let (items, close) = inside(text, opening)?;
    let (line, lines) = (if text.contains("\r\n") { "\r\n" } else { "\n" }, text.trim().contains('\n'));
    let first = text.find('{')?;
    let lead = inside(text, first)?.0.first().map_or("", |one| &text[first + 1..one.start]);
    let (unit, base) = (lead.rsplit_once('\n').map_or("  ", |(_, unit)| unit), margin(&text[..opening]));
    let apart = match &items[..] {
        [one, two, ..] => text[one.end..two.start].to_string(),
        [one] if one.start == opening + 1 => ", ".into(),
        [one] => format!(",{}", &text[opening + 1..one.start]),
        [] if lines => format!(",{line}{base}{unit}"),
        [] => ",".into(),
    };
    let column = if apart.contains('\n') { margin(&apart) } else { base };
    let beside = items.get(place.saturating_sub(1)).is_none_or(|one| text[one.start..one.end].contains('\n'));
    let each = format!("{line}{column}");
    let many = (lines && (key.is_some() || beside)).then_some((each.as_str(), unit));
    let name = key.map(|key| format!("\"{key}\": ")).unwrap_or_default();
    let said = name + &written(value, many)?;
    Some(match (items.first(), place.checked_sub(1)) {
        (None, _) => {
            let end = if lines { format!("{line}{base}") } else { String::new() };
            format!("{}{}{said}{end}{}", &text[..=opening], &apart[1..], &text[close..])
        }
        (_, Some(before)) => {
            let end = items.get(before)?.end;
            format!("{}{apart}{said}{}", &text[..end], &text[end..])
        }
        (Some(one), None) => format!("{}{said}{apart}{}", &text[..one.start], &text[one.start..]),
    })
}

/// What a change of modules writes in the manifest. A command is written as the release has it.
pub struct Edit<'a> {
    /// None: the project has no list and needs none.
    pub list: Option<&'a [String]>,
    pub take: Vec<&'a Value>,
    pub add: Vec<&'a Value>,
    /// All those of the release, by which it is known where one goes.
    pub shipped: Vec<&'a Value>,
}

impl Edit<'_> {
    pub fn text(&self, text: &str) -> Found<String> {
        let first = text.find('{').unwrap_or_default();
        let keys = inside(text, first).map(|(keys, _)| keys).unwrap_or_default();
        for key in ["modules", "commands"] {
            if keys.iter().filter(|one| one.key.as_deref() == Some(key)).count() > 1 {
                return refuse!("{MANIFEST} has \"{key}\" twice: leave one of them");
            }
        }
        if !self.add.is_empty() && value_of(text, "commands").is_some_and(|(_, value)| value.list().is_none()) {
            return refuse!("\"commands\" in {MANIFEST} is not a list");
        }
        let unknown = || refuse!("{MANIFEST} cannot be changed: nobody knows where its modules or its commands are");
        self.edited(text, first).map_or_else(unknown, Ok)
    }

    fn edited(&self, text: &str, first: usize) -> Option<String> {
        let mut text = text.to_string();
        let last = |text: &str| Some(inside(text, first)?.0.len());
        if let Some(list) = self.list {
            let all: Vec<Value> = list.iter().cloned().map(Value::Text).collect();
            if value_of(&text, "modules").is_none() {
                text = with(&text, first, last(&text)?, &Value::List(all.clone()), Some("modules"))?;
            }
            loop {
                let (opening, there) = value_of(&text, "modules")?;
                let there = there.list()?;
                text = if let Some(place) = there.iter().position(|one| !all.contains(one)) {
                    without(&text, opening, place)?
                } else if let Some(name) = all.iter().find(|one| !there.contains(one)) {
                    with(&text, opening, there.len(), name, None)?
                } else {
                    break;
                };
            }
        }
        for entry in &self.take {
            while let Some((opening, there)) = value_of(&text, "commands") {
                let Some(place) = there.list()?.iter().position(|one| same(one, entry)) else { break };
                text = without(&text, opening, place)?;
            }
        }
        for entry in &self.add {
            let Some((opening, there)) = value_of(&text, "commands") else {
                text = with(&text, first, last(&text)?, &Value::List(vec![(*entry).clone()]), Some("commands"))?;
                continue;
            };
            // After the one that it follows in the release, or before the first that it precedes, or at the end.
            let (there, at) = (there.list()?, self.shipped.iter().position(|one| one == entry)?);
            let place = |other: &&Value| there.iter().position(|one| same(one, other));
            let place = match self.shipped[..at].iter().rev().find_map(place) {
                Some(before) => before + 1,
                None => self.shipped[at..].iter().filter_map(place).min().unwrap_or(there.len()),
            };
            text = with(&text, opening, place, entry, None)?;
        }
        Some(text)
    }
}

/// Whatever the order of their names.
pub fn same(one: &Value, two: &Value) -> bool {
    sorted(one.clone()) == sorted(two.clone())
}

#[cfg(test)]
#[path = "../tests/unit/manifest.rs"]
mod tests;
