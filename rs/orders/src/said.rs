//! What `order` says of an order: its record in a line of JSON for a program, and lines for a person.
use std::io::Write;

use base::json::{Json, Value};
use base::text::visible;
use kernel::python::{repr, str_of};

use crate::place::{Id, Orders};
use crate::record::{May, Record, of};

const SHOWN: usize = 50;

/// Why a new feature does not wait for the person: its word in a record, and what is said of it.
const WHYS: [(&str, &str); 9] = [
    ("ended", "the order did not end well, so its spec was not checked. Continue it with --resume"),
    (
        "list",
        "the list of features cannot be read, so what it added or approved is not known. Repair it, and approve again what you start",
    ),
    ("none", "it added no feature"),
    ("several", "it added several features. Continue it with --resume to leave one"),
    ("moved", "it is approved or begun already"),
    ("tools", "files that the commands of SMFF run changed. If they are right: workflow-transition to spec_ready"),
    ("check", "its spec does not pass. Continue the order with --resume"),
    ("team", "`team` was retired: take `team_policy` out of the manifest, then workflow-transition to spec_ready"),
    ("error", "its spec could not be checked"),
];

fn why(word: &str) -> &'static str {
    WHYS.iter().find(|(one, _)| *one == word).map_or("its record does not say why", |(_, said)| said)
}

/// Says how an order is. `answer`: with its last answer.
pub fn tell(orders: &Orders, id: &Id, record: &Record, json: bool, answer: bool) {
    let said = if json { record.value().to_json() } else { visible(&lines(orders, id, record, answer).join("\n"), true) };
    let mut out = std::io::stdout();
    let _ = writeln!(out, "{said}").and_then(|()| out.flush());
}

fn lines(orders: &Orders, id: &Id, record: &Record, answer: bool) -> Vec<String> {
    let word = |name: &str| str_of(record.get(name));
    let name = id.as_str();
    if record.running() {
        return vec![format!(
            "order: {name}: {} works in {}, may {}, {} minutes at most. To stop it: Ctrl-C or --stop={name}",
            word("cli"),
            word("folder"),
            word("may"),
            word("minutes")
        )];
    }
    let mut said = Vec::new();
    if answer && record.get("answer").is_true() {
        said.extend(orders.answer(id).ok());
    }
    let files = match record.get("files").list() {
        None => "not known".into(),
        Some([]) => "none".into(),
        Some(files) => files.iter().map(repr).collect::<Vec<_>>().join(", "),
    };
    let mut end = format!("order: {name}: {}. Files that changed: {files}", word("result"));
    if record.get("more").is_true() {
        end += &format!(" and {} more", word("more"));
    }
    if record.get("why").text() == Some("left") {
        end += ". Something that it started may still run";
    }
    said.push(end);
    let spec = record.get("spec");
    if let Some(ready) = spec.get("ready") {
        let added: Vec<String> = record.list("added").iter().map(str_of).collect();
        let how = if ready.is_true() {
            "It is in spec_ready: read its spec, and approve it".into()
        } else {
            format!("It does not wait for you: {}", why(of(spec, "why").text().unwrap_or_default()))
        };
        said.push(format!("order: new feature: {}. {how}", if added.is_empty() { "none".into() } else { added.join(", ") }));
        said.extend(of(spec, "said").list().unwrap_or_default().iter().map(|one| format!("  - {}", str_of(one))));
    } else if record.get("may").text() != Some(May::Read.as_str()) && *record.get("moved") == Value::Null {
        said.push(format!("order: WARNING: {}", why("list")));
    }
    let moved = record.list("moved");
    for one in moved.iter().take(SHOWN) {
        let got =
            if of(one, "approval").is_true() { "an approval".into() } else { format!("the state {}", str_of(of(one, "status"))) };
        said.push(format!(
            "order: WARNING: {} got {got} in {} while this order ran. Do not start it: read its spec, and approve it yourself",
            str_of(of(one, "id")),
            str_of(of(one, "folder"))
        ));
    }
    if moved.len() > SHOWN {
        said.push(format!("order: WARNING: and {} more, in its record", moved.len() - SHOWN));
    }
    said
}
