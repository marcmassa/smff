//! The short title of what a session gave to a sub-agent, beside the activity log and never in it: other programs read the log, and
//! its contract has no titles. Of what the hook tells, only the title stays, with the identifiers that the log has.
use std::collections::BTreeMap;
use std::path::Path;
use std::time::{SystemTime, UNIX_EPOCH};

use base::error::{Found, wrong};
use base::files::{is_link, join, read_bytes, real};
use base::json::{Json, Value, parse_bytes};
use base::text::word_of;
use kernel::{git_state, optional};

use crate::activity::{LIMIT, append, folder, on};
use crate::agent_events::short;
use crate::turn::Turn;

const FILE: &str = "titles.jsonl";
/// Seconds that a title is kept.
const KEPT: i64 = 14 * 86_400;
const LONGEST: usize = 120;

/// The title of the event of the tool that starts a sub-agent, which was called `Task` before. None when it tells none.
pub fn title(given: &Value) -> Option<Vec<(String, Value)>> {
    if !matches!(given.get("tool_name")?.text()?, "Agent" | "Task") {
        return None;
    }
    let title = word_of(given.get("tool_input")?.get("description")?.text()?, LONGEST)?;
    let id = short(given.get("tool_response")?, "agentId")?;
    Some(vec![("session".into(), short(given, "session_id")?), ("id".into(), id), ("title".into(), Value::Text(title))])
}

pub fn keep(root: &Path, title: Vec<(String, Value)>, turn: &Turn) -> Found<()> {
    if !wanted(optional::manifest(root)?.get("activity")) || git_state::in_verification_tree(root)? {
        return Ok(());
    }
    let mut line = vec![("at".into(), Value::Text(before(0)))];
    line.extend(title);
    append(&folder(root, turn)?.join(FILE), Value::Dict(line).to_json() + "\n", turn, Some(&before(KEPT)))
}

/// The titles in `folder`, the one of the activity log, by the session and the identifier that the log has. None are given when the
/// project turns them or the log off, nor without its manifest, for nobody can tell then.
pub fn read(folder: &str, manifest: Option<&Value>) -> BTreeMap<(String, String), String> {
    let said =
        if manifest.is_some_and(|said| wanted(said.get("activity"))) { bytes(folder).unwrap_or_default() } else { Vec::new() };
    let since = before(KEPT);
    said.split(|byte| *byte == b'\n').filter_map(|line| told(line, &since)).collect()
}

fn bytes(folder: &str) -> Found<Vec<u8>> {
    if is_link(folder)? {
        return wrong("the folder of the log is a link");
    }
    read_bytes(&join(folder, FILE), LIMIT, &[real(folder)])
}

fn told(line: &[u8], since: &str) -> Option<((String, String), String)> {
    let line = parse_bytes(line)?;
    let text = |name| line.get(name).and_then(Value::text);
    let title = word_of(text("title")?, LONGEST)?;
    (text("at")? >= since).then_some(((text("session")?.into(), text("id")?.into()), title))
}

fn wanted(activity: Option<&Value>) -> bool {
    on(activity) && activity.and_then(|said| said.get("titles")).is_none_or(Value::is_true)
}

fn before(seconds: i64) -> String {
    git_state::moment(SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |since| since.as_secs() as i64) - seconds)
}

#[cfg(test)]
#[path = "../tests/unit/titles.rs"]
mod tests;
