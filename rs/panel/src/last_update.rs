//! A single undo can span several journals. An interruption takes precedence,
//! then the newest full update, then the earliest acceptance.
use crate::inventory::written;
use crate::json::Value;
use crate::open::journals::{Update, updates};
use crate::record::record;
use crate::text::visible;
use crate::trouble::{Found, Trouble};
use crate::values::dict;
use std::time::UNIX_EPOCH;

record! {
    File { path: String, shown: String }
}

record! {
    Last {
        id: String, through: String, shown: String, state: String, at: i64,
        from: String, to: String, files: Vec<File>, modules: Option<Value>,
        generated: Vec<File>, accepted: Vec<File>,
    }
}

pub(super) fn shown(value: &Value) -> Value {
    match value {
        Value::Text(text) => Value::Text(visible(text, false)),
        Value::List(items) => Value::List(items.iter().map(shown).collect()),
        Value::Dict(items) => Value::Dict(items.iter().map(|(key, value)| (visible(key, false), shown(value))).collect()),
        _ => value.clone(),
    }
}

fn files<'a>(update: &'a Update, key: &str) -> impl Iterator<Item = File> + 'a {
    update.record.get(key).and_then(Value::list).unwrap_or_default().iter().filter_map(|item| {
        let path = item.get("path")?.text()?;
        Some(File { path: path.into(), shown: visible(path, false) })
    })
}

pub(super) fn last(root: &str) -> Found<Option<Last>> {
    let journals = updates(root, true, false)?;
    let Some(through) = journals.last() else { return Ok(None) };
    let first = journals
        .iter()
        .position(|one| one.started)
        .or_else(|| journals.iter().rposition(|one| !one.name.starts_with("accept-")))
        .unwrap_or(0);
    let one = &journals[first];
    let version = |key| {
        let value = one.record.get(key);
        visible(&value.and_then(Value::text).map_or_else(|| written(value), str::to_owned), false)
    };
    let modules = if let Some(change) = one.record.get("modules").filter(|item| item.is_true()) {
        let get = |key: &str| change.get(key).map(shown).ok_or_else(|| Trouble::Other(format!("'{key}'")));
        Some(dict!("come" => get("come")?, "leave" => get("leave")?))
    } else {
        None
    };
    let at = one
        .when
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs() as i64)
        .unwrap_or_else(|e| -(e.duration().as_secs() as i64) - i64::from(e.duration().subsec_nanos() != 0));
    Ok(Some(Last {
        id: one.name.clone(),
        through: through.name.clone(),
        shown: visible(&one.name, false),
        state: if one.started { "started" } else { "complete" }.into(),
        at,
        from: version("from"),
        to: version("to"),
        files: files(one, "actions").collect(),
        modules,
        generated: files(one, "generated").collect(),
        accepted: journals[first + 1..].iter().flat_map(|later| files(later, "actions")).collect(),
    }))
}
