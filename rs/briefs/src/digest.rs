//! Whether the digest of a log can be read in its place.
use base::error::{Found, wrong};
use base::json::Value;
use insight::DigestState;
use kernel::optional;

use crate::project::Project;

/// Below it a log is read as it is.
const WORTH: i64 = 40_000;

/// From what size a digest is made; None when the project asks for none.
fn worth(manifest: &Value) -> Found<Option<i64>> {
    let Some(asked) = manifest.get("context_digest").filter(|asked| **asked != Value::Null) else { return Ok(None) };
    match (asked.dict(), asked.get("enabled"), asked.get("min_source_bytes")) {
        (Some(_), None | Some(Value::Bool(true)), None) => Ok(Some(WORTH)),
        (Some(_), None | Some(Value::Bool(true)), Some(Value::Int(least))) if *least >= 0 => Ok(Some(*least)),
        (Some(_), Some(Value::Bool(false)), _) => Ok(None),
        _ => wrong("context_digest of .agents/agentic.json is not valid, and no digest is looked for"),
    }
}

/// The digest of a log, there or not.
struct Digest {
    place: String,
    /// Bytes of the log.
    size: usize,
    is: DigestState,
}

/// None without the log, or without the module that makes digests.
fn state(project: &Project, log: &str) -> Found<Option<Digest>> {
    let Some(bytes) = project.bytes(log)? else { return Ok(None) };
    if !optional::installed(project.root(), "insight").unwrap_or(false) {
        return Ok(None);
    }
    let (is, place) = insight::digest_state(project.root(), log)?;
    Ok(Some(Digest { place, size: bytes.len(), is }))
}

/// Where the digest of a log is, if it is of the log as it is now.
pub fn fresh(project: &Project, log: &str) -> Found<Option<String>> {
    Ok(state(project, log)?.filter(|digest| digest.is == DigestState::Fresh).map(|digest| digest.place))
}

/// The line about the log of a feature, once it is long enough for a digest.
pub fn line(project: &Project, manifest: &Value, name: &str) -> Found<Option<String>> {
    let log = format!("progress/impl_{name}.md");
    let Some(Digest { place, size: bytes, is }) = state(project, &log)? else { return Ok(None) };
    let size = format!("  log: {log} ({:.0} KB)", bytes as f64 / 1000.0);
    if is == DigestState::Fresh {
        return Ok(Some(format!("{size} · read its digest first, then only the sections it points to: {place}")));
    }
    let long = worth(manifest)?.is_some_and(|least| bytes as i64 >= least);
    let state = if is == DigestState::Stale { "stale" } else { "missing" };
    Ok(long.then(|| format!("{size} · digest {state}: ./.agents/bootstrap.sh digest --file {log}")))
}
