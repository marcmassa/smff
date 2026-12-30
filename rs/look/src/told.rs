//! The answers in words, for a terminal.
use base::error::Found;
use base::files::join;
use base::json::Value;
use base::text::{from_os, visible};

use crate::folder::FIELDS;
use crate::search::MOST;
use crate::values::{rows, said};

/// A folder that a person names from where the terminal is.
pub(crate) fn here(name: &str) -> Found<String> {
    Ok(crate::place::plain(&join(&from_os(std::env::current_dir()?.as_os_str()), name)))
}

/// What goes beside the projects that a search found.
pub(crate) fn beside(answer: &Value) -> Vec<String> {
    let end = said(answer, "end").unwrap_or_default();
    let limits = [("seconds", MOST.seconds as usize), ("folders", MOST.folders), ("projects", MOST.projects)];
    let limit = limits.iter().filter(|(what, _)| *what == end);
    let mut lines: Vec<String> = limit.map(|(what, most)| format!("it ended at its limit: {most} {what}")).collect();
    let word = |one: &Value, name: &str| said(one, name).unwrap_or("?").to_string();
    lines.extend(rows(answer, "closed").iter().map(|one| format!("not searched: {}: {}", word(one, "folder"), word(one, "why"))));
    lines.extend(
        rows(answer, "copies")
            .iter()
            .map(|one| format!("a copy: {} of {}", word(one, "shown"), visible(&word(one, "of"), false))),
    );
    lines
}

/// What a folder is: each field that says something, in a line.
pub(crate) fn told(answer: &Value) -> Vec<String> {
    let mut lines = Vec::new();
    for name in &FIELDS[1..10] {
        let words = match (*name, answer.get(name)) {
            ("left", Some(left @ Value::Dict(_))) => {
                let place = |one: &Value| match one.list() {
                    Some([Value::Text(file), Value::Int(line), Value::Text(what)]) => Some(format!("{file}:{line}: {what}")),
                    _ => None,
                };
                said(left, "what").map(String::from).into_iter().chain(rows(left, "places").iter().filter_map(place)).collect()
            }
            ("programs", Some(Value::List(all))) => {
                all.iter().filter_map(|one| Some(format!("{} = {}", said(one, "name")?, said(one, "value")?))).collect()
            }
            (_, Some(Value::List(all))) => all.iter().filter_map(Value::text).map(String::from).collect(),
            (_, Some(Value::Text(said))) => vec![visible(said, false)],
            _ => Vec::new(),
        };
        lines.extend(words.into_iter().filter(|said| !said.is_empty()).map(|said| format!("{name}: {said}")));
    }
    lines
}
