//! What a command said, and the line about it in the log of its project.
use std::fs::{File, OpenOptions};
use std::os::unix::fs::{FileExt, OpenOptionsExt};

use crate::json::Value;
use crate::text::path;
use crate::trouble::Found;
use crate::values::text;
use kernel::events::Listener;

/// Bytes of its end that are shown.
pub const SHOWN: u64 = 200_000;

/// A file with no name, to read and to cut, and one that only adds to it.
pub fn output() -> Found<(File, File)> {
    let place = std::env::temp_dir().join(format!("smff-panel-{}", crate::secret::token(12)?));
    let made = OpenOptions::new().read(true).write(true).create_new(true).mode(0o600).open(&place)?;
    let writer = OpenOptions::new().append(true).open(&place);
    std::fs::remove_file(&place)?;
    Ok((made, writer?))
}

pub fn tail(output: &File, most: u64) -> std::io::Result<(Vec<u8>, bool)> {
    let size = output.metadata()?.len();
    let mut said = vec![0; size.min(most) as usize];
    let read = output.read_at(&mut said, size.saturating_sub(most))?;
    said.truncate(read);
    Ok((said, size > most))
}

/// A line in the log of a project that keeps one. Without it, the action is done all the same.
pub fn record(running: &Value, result: &str, seconds: f64) {
    let field = |name: &str, value| (name.to_string(), value);
    let mut fields = vec![
        field("action", running.get("action").cloned().unwrap_or(Value::Null)),
        field("result", Value::Text(result.into())),
        field("seconds", Value::Float(seconds)),
    ];
    fields.extend(text(running, "feature").map(|feature| field("feature", Value::Text(feature.into()))));
    let root = path(text(running, "project").unwrap_or_default());
    // The writer is that of this copy: a project does not say who tells its events.
    let _ = activity::Activity.receive(&root, "action finished", None, Some(&fields));
}
