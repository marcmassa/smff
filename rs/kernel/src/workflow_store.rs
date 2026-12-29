//! Workflow state persistence. A mutation under the workflow lock still has to match the text read for validation.
use std::path::{Path, PathBuf};

use base::error::{Found, wrong};
use base::json::{Json, Value};
use base::text::{path, strip};

use crate::python::{self, Broken};
use crate::safe_fs::{self, Name};

/// Only the module team writes it; every project refuses to go on while it is there.
pub const JOURNAL: &str = "progress/work/.transition-journal.json";
pub const FEATURE_LIST: &str = "feature_list.json";

fn decode(text: &str, label: Option<&str>) -> Found<Value> {
    match python::loads(text) {
        Ok(value) => Ok(value),
        Err(Broken::Deep) => wrong("RecursionError"),
        Err(Broken::Said(why)) => match label {
            Some(label) => wrong(format!("{label} is not valid JSON: {why}")),
            None => wrong(why),
        },
    }
}

/// The JSON of a path that is not of the state: the manifest, a schema, a policy.
pub fn load_json(path: &Path) -> Found<Value> {
    decode(&python::read_text(path)?, None)
}

/// Resolve the configured name, including links in front of missing components, before checking containment.
pub fn repository_path(root: &Path, configured: &Value, field: &str) -> Found<PathBuf> {
    let Some(name) = configured.text().filter(|s| !strip(s).is_empty()) else {
        return wrong(format!("{field} must be a path"));
    };
    let base = safe_fs::resolved(root)?;
    let file = safe_fs::resolved(&base.join(path(name)))?;
    if !file.starts_with(&base) {
        return wrong(format!("{field} must stay inside the repository"));
    }
    Ok(file)
}

pub fn parse_json(text: &str, label: &str) -> Found<Value> {
    decode(text, Some(label))
}

// The panel's pretty printer has an 8 MB output budget. Workflow state has none. Keep non-ASCII characters literal
// and use the shared JSON spelling for numbers, control characters, quotes and backslashes.
fn string(out: &mut String, text: &str) {
    out.push('"');
    let mut start = 0;
    for (at, c) in text.match_indices(|c| matches!(c, '\0'..='\x1f' | '"' | '\\')) {
        out.push_str(&text[start..at]);
        let escaped = c.to_json();
        out.push_str(&escaped[1..escaped.len() - 1]);
        start = at + 1;
    }
    out.push_str(&text[start..]);
    out.push('"');
}

fn render(out: &mut String, value: &Value, depth: usize) -> Found<()> {
    if depth > 1000 {
        return wrong("RecursionError");
    }
    let line = |out: &mut String, i: usize| {
        out.push_str(if i == 0 { "\n" } else { ",\n" });
        out.extend(std::iter::repeat_n(' ', 2 * (depth + 1)));
    };
    let close = match value {
        Value::Dict(items) if !items.is_empty() => {
            out.push('{');
            for (i, (name, value)) in items.iter().enumerate() {
                line(out, i);
                string(out, name);
                out.push_str(": ");
                render(out, value, depth + 1)?;
            }
            '}'
        }
        Value::List(items) if !items.is_empty() => {
            out.push('[');
            for (i, value) in items.iter().enumerate() {
                line(out, i);
                render(out, value, depth + 1)?;
            }
            ']'
        }
        _ => {
            if let Value::Text(text) = value {
                string(out, text);
            } else {
                value.write(out);
            }
            return Ok(());
        }
    };
    out.push('\n');
    out.extend(std::iter::repeat_n(' ', 2 * depth));
    out.push(close);
    Ok(())
}

/// As json.dumps(value, indent=2, ensure_ascii=False), and the end of the line.
pub fn render_json(value: &Value) -> Found<String> {
    let mut rendered = String::new();
    render(&mut rendered, value, 0)?;
    rendered.push('\n');
    Ok(rendered)
}

/// The text of a state file and what it says; None when it is not there.
pub fn read_state_json(root: &Path, relative: &Name) -> Found<Option<(String, Value)>> {
    let Some(text) = safe_fs::read_text(root, relative)? else { return Ok(None) };
    let value = parse_json(&text, relative.label())?;
    Ok(Some((text, value)))
}

/// A stale snapshot never replaces the observed record.
pub fn write_state_json(root: &Path, relative: &Name, expected: Option<&str>, value: &Value) -> Found<()> {
    safe_fs::replace_if_unchanged(root, relative, expected, &render_json(value)?)
}

/// An error while there is a journal.
pub fn refuse_incomplete(root: &Path) -> Found<()> {
    if safe_fs::exists(root, &Name::new(JOURNAL)?)? {
        return wrong(format!(
            "incomplete workflow mutation detected ({JOURNAL}); inspect it, then run ./.agents/bootstrap.sh workflow-rollback"
        ));
    }
    Ok(())
}

pub fn locked<T>(root: &Path, work: impl FnOnce() -> Found<T>) -> Found<T> {
    safe_fs::locked(root, &Name::new(safe_fs::LOCK)?, safe_fs::LOCK_WAIT, work)
}

#[cfg(test)]
#[path = "../tests/unit/workflow_store.rs"]
mod tests;
