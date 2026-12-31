//! Which phases passed their checks now and have no `pass` in the activity log yet.
use std::collections::HashMap;
use std::path::Path;

use base::error::Found;
use base::json::{Value, parse_bytes};
use kernel::{git_state, look};

/// The log never passes this.
const LOG: u64 = 2_000_000;

/// `of`: the phase that the checks are of; `built`: those whose tasks are all marked. Both count from 0, and so does the answer:
/// `of`, and the one that was handed out last if it is built too, each only if its last record is not a `pass`.
pub fn unrecorded(root: &Path, id: &Value, of: usize, built: &[usize]) -> Found<Vec<usize>> {
    let shared = git_state::common_folder(root)?.map_or_else(|| root.join(".harness"), |common| common.join("smff"));
    let log = look::read(&shared.join("activity.jsonl"), LOG)?.unwrap_or_default();
    let (mut last, mut handed) = (HashMap::new(), None);
    for line in log.split(|byte| *byte == b'\n') {
        let Some(line) = parse_bytes(line) else { continue };
        let text = |name| line.get(name).and_then(Value::text);
        if text("event") != Some("phase checked") || line.get("feature") != Some(id) {
            continue;
        }
        let Some(&Value::Int(number @ 1..)) = line.get("phase") else { continue };
        let (at, result) = (number as usize - 1, text("result").unwrap_or_default());
        // `done` has the number of the last phase, and says nothing of its checks.
        if ["build", "checks_failed", "pass"].contains(&result) {
            last.insert(at, result == "pass");
        }
        if result == "build" {
            handed = Some(at);
        }
    }
    let handed = handed.filter(|at| *at != of && built.contains(at));
    Ok(handed.into_iter().chain([of]).filter(|at| last.get(at) != Some(&true)).collect())
}
