//! Settings are data only. Even a well-formed legacy summariser or marker is never evaluated.
use std::path::Path;

use base::digest::sha256;
use base::error::{Found, Trouble, wrong};
use base::files::{LIST, MANIFEST};
use base::json::{self, Json, Value};
use kernel::safe_fs::{self, Name};

pub(super) fn manifest(root: &Path) -> Found<Option<Value>> {
    let Some(bytes) = safe_fs::read(root, &Name::new(MANIFEST)?, Some(LIST))? else {
        return Ok(None);
    };
    std::str::from_utf8(&bytes)
        .ok()
        .and_then(json::parse)
        .filter(|v| v.dict().is_some())
        .map(Some)
        .ok_or_else(|| Trouble::Other(format!("{MANIFEST} must be a JSON object in UTF-8")))
}

pub(super) struct Settings {
    pub enabled: bool,
    pub files: Vec<Name>,
    pub minimum: usize,
    pub stamp: String,
    ratio: f64,
    bytes: usize,
}

fn problem(why: &str) -> Trouble {
    Trouble::Other(format!("context_digest: {why}"))
}

fn number(value: &Value) -> Found<f64> {
    match value {
        Value::Int(n) if *n > 0 => Ok(*n as f64),
        Value::Float(n) if n.is_finite() && *n > 0.0 => Ok(*n),
        _ => Err(problem("budget needs positive numbers for ratio and bytes")),
    }
}

impl Settings {
    pub fn load(manifest: &Value, notes: &mut Vec<String>) -> Found<Self> {
        let config = manifest.get("context_digest");
        let empty = Value::Dict(Vec::new());
        let data = config.unwrap_or(&empty);
        for (key, _) in data.dict().ok_or_else(|| problem("expected an object"))? {
            match key.as_str() {
                "enabled" | "files" | "min_source_bytes" | "budget" => (),
                "summariser" | "markers" => notes.push(format!("context_digest.{key} is ignored")),
                _ => return Err(problem(&format!("unknown setting {key}"))),
            }
        }
        let enabled = match data.get("enabled") {
            None => config.is_some(),
            Some(Value::Bool(b)) => *b,
            _ => return Err(problem("enabled must be true or false")),
        };
        let invalid = || problem("files must be a non-empty list of globs inside the project");
        let files = match data.get("files") {
            None => vec![Name::new("progress/impl_*.md")?],
            Some(Value::List(list)) if !list.is_empty() => list
                .iter()
                .map(|value| {
                    let pattern = value.text().filter(|s| !s.contains('\0')).ok_or_else(invalid)?;
                    let name = Name::new(pattern).map_err(|_| invalid())?;
                    if name.parts().any(|part| part != "**" && part.contains("**")) {
                        return wrong("context_digest: ** must be a whole folder name");
                    }
                    Ok(name)
                })
                .collect::<Found<_>>()?,
            _ => return Err(invalid()),
        };
        let minimum = match data.get("min_source_bytes") {
            None => 40_000,
            Some(Value::Int(n)) if *n >= 0 => *n as usize,
            _ => return Err(problem("min_source_bytes must be a whole number at least zero")),
        };
        let budget = data.get("budget").unwrap_or(&empty);
        if !budget.dict().is_some_and(|kv| kv.iter().all(|(k, _)| matches!(k.as_str(), "ratio" | "bytes"))) {
            return Err(problem("budget must be an object with only ratio and bytes"));
        }
        let ratio = budget.get("ratio").unwrap_or(&Value::Float(0.3));
        let bytes = budget.get("bytes").unwrap_or(&Value::Int(12_000));
        // Preserve the v2 identity of the built-in generator with its built-in words.
        let identity = format!(
            r#"[2, {{"bytes": {}, "ratio": {}}}, {minimum}, {{"kind": "deterministic"}}, {{}}]"#,
            bytes.to_json(),
            ratio.to_json()
        );
        let stamp = sha256(identity.as_bytes())[..12].to_owned();
        let ratio = number(ratio)?;
        if ratio > 1.0 {
            return Err(problem("budget.ratio must be at most one"));
        }
        Ok(Self { enabled, files, minimum, stamp, ratio, bytes: number(bytes)? as usize })
    }

    pub fn budget(&self, length: usize) -> usize {
        self.bytes.max((length as f64 * self.ratio) as usize)
    }
}
