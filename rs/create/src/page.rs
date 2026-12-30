//! What is left to write in the documents of a project.
use base::json::{Value, parse};
use base::text::{cut, decoded, strip, visible};
use kernel::pending::{BRIEF, FEATURES, Place, SECTIONED, marker, of_document, of_features};
use kernel::python::str_of;

use crate::files;
use crate::look::{GOES, REST, Seen};

/// Whether a line is that of the agreement, not signed yet.
pub fn is_sign(line: &str) -> bool {
    marker(line).is_some_and(|what| what.starts_with("Who agreed"))
}

fn places(name: &str, said: &str) -> Vec<Place> {
    let mut found =
        if strip(said).is_empty() { vec![(1, "It is empty".into())] } else { of_document(said, SECTIONED.contains(&name)) };
    let broken = said.split('\n').enumerate().filter(|(_, line)| line.contains('\u{fffd}'));
    found.extend(broken.map(|(at, _)| (at + 1, "Something here is not UTF-8".into())));
    found.into_iter().map(|(line, what)| Place { file: name.into(), line, what }).collect()
}

/// The line of the agreement, from 0, or None when it has one that `create` did not write; and what else of the page is left.
pub fn page(said: &str, record: &Value) -> (Option<usize>, Vec<Place>) {
    let signed = record.get("lines").and_then(Value::list).unwrap_or_default();
    let last = |is: &dyn Fn(&str) -> bool| said.split('\n').enumerate().filter(|(_, line)| is(line)).last().map(|(at, _)| at);
    let at = last(&is_sign).or_else(|| last(&|line| signed.iter().any(|one| one.text() == Some(strip(line)))));
    let left = places(BRIEF, said).into_iter().filter(|one| at.is_none_or(|at| one.line != at + 1)).collect();
    (at, left)
}

fn safe(name: Option<&Value>) -> bool {
    name.and_then(Value::text).is_some_and(|name| {
        name.starts_with(|one: char| one.is_ascii_alphanumeric())
            && name.bytes().all(|byte| byte.is_ascii_alphanumeric() || b"._-".contains(&byte))
    })
}

/// What is wrong in the list of features: of which one, and a word.
pub type Fault = (String, &'static str);

fn faults(said: &Value) -> Vec<Fault> {
    let mut found: Vec<Fault> = Vec::new();
    let limit = match said.get("rules") {
        None => true,
        Some(Value::Dict(rules)) => {
            rules.iter().find(|(name, _)| name == "maxConcurrent").is_none_or(|(_, limit)| matches!(limit, Value::Int(1..)))
        }
        Some(_) => false,
    };
    if !limit {
        found.push((String::new(), "rules"));
    }
    if !said.get("project").and_then(Value::text).is_some_and(|name| !strip(name).is_empty()) {
        found.push((String::new(), "project"));
    }
    let features = match said.get("features") {
        Some(Value::List(all)) => all.as_slice(),
        Some(other) if other.is_true() => {
            found.push((String::new(), "features"));
            return found;
        }
        _ => &[],
    };
    for (at, one) in features.iter().enumerate() {
        let (id, is) = (one.get("id"), |name: &str, wanted: &str| one.get(name).and_then(Value::text) == Some(wanted));
        let word = if !safe(id) || features[..at].iter().any(|before| before.get("id") == id) {
            "id"
        } else if !safe(one.get("name")) {
            "name"
        } else if !is("status", "pending") {
            "status"
        } else if one.get("spec_approval").is_some_and(Value::is_true) {
            "approval"
        } else if !is("agent", "implementer") {
            "agent"
        } else {
            continue;
        };
        let named = id.filter(|id| id.is_true()).map_or_else(|| (at + 1).to_string(), str_of);
        found.push((visible(cut(&named, 200), false), word));
    }
    found
}

/// What is left out of the page, and the faults of the list of features.
pub fn rest(root: &str, seen: &Seen, record: &Value) -> (Vec<Place>, Vec<Fault>) {
    let mut found = Vec::new();
    for (name, mark) in seen.iter().filter_map(|(name, mark)| Some((name.as_str(), mark.as_ref()?))) {
        let is_text = name != FEATURES && (REST.contains(&name) || name.starts_with("steering/") && name.ends_with(".md"));
        let as_made = record.get("files").and_then(|all| all.get(name)?.text()) == Some(mark);
        if is_text && (name != GOES || !as_made) {
            let said = files::get(root, name).unwrap_or_default().0;
            found.extend(places(name, &decoded(&said)));
        }
    }
    let said = String::from_utf8(files::get(root, FEATURES).unwrap_or_default().0).ok();
    let said = said.and_then(|said| Some((of_features(&said).ok()?, parse(&said)?)));
    let Some((left, list)) = said else { return (found, vec![(String::new(), "json")]) };
    found.extend(left.into_iter().map(|(line, what)| Place { file: FEATURES.into(), line, what }));
    (found, faults(&list))
}
