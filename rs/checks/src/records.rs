//! The one writer of the records of the checks.
use base::{
    error::{Found, wrong},
    files::LIST,
    json::{Json, Value},
    text::{cut, utf8},
};
use kernel::safe_fs::{self, Name};
use std::path::Path;

// Python sorts by code point, and half a character has one below U+E000. base::text spells it with a much higher one.
fn order(mut name: &str) -> Vec<(u8, char)> {
    let mut found = Vec::with_capacity(name.len());
    while let Some(first) = name.chars().next() {
        let one = cut(name, 1);
        name = &name[one.len()..];
        found.push(match utf8(one).and_then(|s| s.chars().next()) {
            Some(c) => (if c < '\u{e000}' { 0 } else { 2 }, c),
            None => (1, one.chars().next_back().unwrap_or(first)),
        });
    }
    found
}

// json.dumps(indent=1, sort_keys=True) uses ASCII escapes even for filenames.
fn render(value: &Value, depth: usize, out: &mut String, label: &str) -> Found<()> {
    if depth > 1000 || out.len() as u64 > LIST {
        return wrong(format!("{label} exceeds {LIST} bytes"));
    }
    let (open, close, entries): (_, _, Vec<_>) = match value {
        Value::Dict(fields) if !fields.is_empty() => {
            let mut fields = fields.iter().collect::<Vec<_>>();
            fields.sort_by_cached_key(|(name, _)| order(name));
            ('{', '}', fields.into_iter().map(|(name, v)| (Some(name), v)).collect())
        }
        Value::List(items) if !items.is_empty() => ('[', ']', items.iter().map(|v| (None, v)).collect()),
        _ => {
            value.write(out);
            return Ok(());
        }
    };
    out.push(open);
    for (index, (key, child)) in entries.into_iter().enumerate() {
        if index != 0 {
            out.push(',');
        }
        out.push('\n');
        out.push_str(&" ".repeat(depth + 1));
        if let Some(key) = key {
            key.write(out);
            out.push_str(": ");
        }
        render(child, depth + 1, out, label)?;
    }
    out.push('\n');
    out.push_str(&" ".repeat(depth));
    out.push(close);
    Ok(())
}

pub(super) fn encode(data: &Value, label: &str, newline: bool) -> Found<Vec<u8>> {
    let mut text = String::new();
    render(data, 0, &mut text, label)?;
    if newline {
        text.push('\n');
    }
    if text.len() as u64 > LIST {
        return wrong(format!("{label} exceeds {LIST} bytes"));
    }
    Ok(text.into_bytes())
}

pub(super) fn write(root: &Path, name: &Name, data: &Value, create_ignore: bool) -> Found<()> {
    let bytes = encode(data, name.as_str(), true)?;
    let ignore = Name::new(".harness/.gitignore")?;
    if create_ignore && !safe_fs::exists(root, &ignore)? {
        safe_fs::replace(root, &ignore, b"*\n!installed.json\n")?;
    }
    safe_fs::replace(root, name, &bytes)
}
