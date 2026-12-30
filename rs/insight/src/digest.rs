//! Deterministic maps of the project's logs. The source bytes checked, indexed and hashed are one snapshot.
use std::collections::BTreeMap;
use std::io::{self, Write};
use std::path::{Path, PathBuf};

use base::digest::sha256;
use base::error::{Found, Trouble, wrong};
use base::json::Value;
use base::text::{path, visible};
use kernel::safe_fs::{self, Name};

mod config;
mod extract;
mod markers;
mod run_end;
mod sources;
mod trace;
mod values;

use config::Settings;
pub(super) use run_end::on_run_end;

const HELP: &str = "digest (--all | --file PATH [--file PATH ...]) [--check]";

#[derive(Default)]
struct Options {
    root: PathBuf,
    files: Vec<String>,
    check: bool,
}

fn options(args: &[String]) -> Found<Option<Options>> {
    let mut options = Options { root: ".".into(), ..Options::default() };
    let mut all = false;
    let mut args = args.iter().map(String::as_str);
    while let Some(word) = args.next() {
        let value = |v: Option<&str>| {
            v.filter(|s| !s.is_empty() && !s.starts_with("--")).map(str::to_owned).ok_or_else(|| Trouble::Other(HELP.into()))
        };
        match word {
            "--help" | "-h" => return Ok(None),
            "--check" => options.check = true,
            "--all" => all = true,
            "--root" => options.root = path(&value(args.next())?),
            "--file" => options.files.push(value(args.next())?),
            _ if word.starts_with("--root=") => options.root = path(&value(word.strip_prefix("--root="))?),
            _ if word.starts_with("--file=") => options.files.push(value(word.strip_prefix("--file="))?),
            _ if !word.starts_with('-') && !options.files.is_empty() => options.files.push(value(Some(word))?),
            _ => return wrong(HELP),
        }
    }
    if all != options.files.is_empty() {
        return wrong(HELP);
    }
    Ok(Some(options))
}

fn source_bytes(root: &Path, source: &Name) -> Found<Vec<u8>> {
    safe_fs::read(root, source, Some(base::process::LARGEST))?
        .ok_or_else(|| Trouble::Missing(format!("{} is not a file inside the project", source.as_str())))
}

fn label(source: &Name) -> String {
    source.as_str().replace(' ', "%20")
}

fn header(root: &Path, target: &Name) -> Found<Option<String>> {
    let Some(bytes) = safe_fs::read_start(root, target, Some(16_384))? else { return Ok(None) };
    let Some(end) = bytes.iter().position(|&b| b == b'\n') else { return Ok(None) };
    Ok(std::str::from_utf8(&bytes[..end])
        .ok()
        .filter(|line| line.starts_with("<!-- harness-digest v2 source=") && line.ends_with(" -->"))
        .map(str::to_owned))
}

fn signature(source: &Name, hash: &str, stamp: &str) -> String {
    format!("<!-- harness-digest v2 source={} sha256={hash} generator=deterministic config={stamp} -->", label(source))
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum DigestState {
    Missing,
    Stale,
    Fresh,
}

/// For briefs. Never use a map whose header names another source or whose source can no longer be verified.
/// The configuration stamp controls regeneration. Readers care about the version, generator and actual source.
pub fn digest_state(root: &Path, source: &str) -> Found<(DigestState, String)> {
    let source = sources::named(root, source)?;
    let target = sources::target(&source)?;
    let state = match header(root, &target)? {
        None => DigestState::Missing,
        Some(line) => {
            let stamp = line.split_once(" config=").and_then(|(_, s)| s.strip_suffix(" -->"));
            if let Some(stamp) = stamp.filter(|s| s.len() == 12 && s.bytes().all(|c| c.is_ascii_hexdigit()))
                && line == signature(&source, &sha256(&source_bytes(root, &source)?), stamp)
            {
                DigestState::Fresh
            } else {
                DigestState::Stale
            }
        }
    };
    Ok((state, target.as_str().to_string()))
}

fn count(number: usize) -> String {
    let mut s = number.to_string();
    let mut at = s.len();
    while at > 3 {
        at -= 3;
        s.insert(at, ',');
    }
    s
}

fn render(top: &str, source: &Name, bytes: &[u8], budget: usize) -> Found<String> {
    let source = label(source);
    let intro = format!(
        "{top}\n# Digest of `{source}`\n\n\
        > A map of `{source}`. Answer from it first. When it does not cover what you need, read only\n\
        > the matching section of the log: `[L<start>-<end>]` after each heading is that section's line range\n\
        > in `{source}`. Read the whole log only if no section matches. Kept: decisions, deviations,\n\
        > open items, next steps, R<n> → test names and review outcomes, with their values verbatim.\n"
    );
    let text = std::str::from_utf8(bytes).map_err(|_| Trouble::Other(format!("{source} is not UTF-8")))?;
    let map = extract::Map::read(text.trim_start_matches('\u{feff}'));
    let mut doc = String::new();
    for cap in [520, 460, 400, 340, 280, 220, 160] {
        let body = map.body(cap);
        let mut size = intro.len() + body.len();
        // The size line counts its own digits and, if necessary, the warning too.
        loop {
            let over = if size > budget { " Over budget: every line left matches a keep rule." } else { "" };
            let percent = 100.0 * size as f64 / bytes.len().max(1) as f64;
            let info =
                format!("> {} → {} bytes ({percent:.1}%), budget {}.{over}\n\n", count(bytes.len()), count(size), count(budget));
            let total = intro.len() + info.len() + body.len();
            if total == size {
                doc = format!("{intro}{info}{body}");
                break;
            }
            size = total;
        }
        if doc.len() <= budget {
            break;
        }
    }
    Ok(doc)
}

fn refresh(root: &Path, config: &Settings, options: Option<&Options>, notes: &mut Vec<String>) -> Found<bool> {
    let only = options.map(|o| o.files.as_slice()).unwrap_or_default();
    if only.is_empty() && !config.enabled {
        if options.is_some() {
            writeln!(io::stdout(), "context_digest is not enabled in .agents/agentic.json: nothing to do")?;
        }
        return Ok(false);
    }
    let files = if only.is_empty() {
        sources::find(root, &config.files)?
    } else {
        only.iter().map(|s| sources::named(root, s)).collect::<Found<Vec<_>>>()?
    };
    let mut targets = BTreeMap::new();
    let mut jobs = Vec::new();
    for source in &files {
        let target = sources::target(source)?;
        if let Some(other) = targets.insert(target.clone(), source)
            && source != other
        {
            return wrong(format!("{} and {} both map to {}", source.as_str(), other.as_str(), target.as_str()));
        }
        jobs.push((source, target));
    }

    let mut stale = false;
    for (source, target) in jobs {
        let bytes = source_bytes(root, source)?;
        let mut note = String::new();
        let status = if only.is_empty() && bytes.len() < config.minimum {
            "small"
        } else {
            let top = signature(source, &sha256(&bytes), &config.stamp);
            if header(root, &target)?.as_deref() == Some(&top) {
                "fresh"
            } else if options.is_some_and(|o| o.check) {
                stale = true;
                "stale"
            } else {
                let budget = config.budget(bytes.len());
                let doc = render(&top, source, &bytes, budget)?;
                if source_bytes(root, source)? != bytes {
                    return wrong(format!("{} changed during the refresh", source.as_str()));
                }
                safe_fs::replace(root, &target, doc.as_bytes())?;
                note = format!(
                    "; {} of {} bytes ({:.1}%)",
                    count(doc.len()),
                    count(bytes.len()),
                    100.0 * doc.len() as f64 / bytes.len().max(1) as f64
                );
                if doc.len() > budget {
                    let why = format!("over budget: {} > {} bytes", count(doc.len()), count(budget));
                    if options.is_none() {
                        notes.push(format!("{}: {why}", source.as_str()));
                    }
                    note.push_str(&format!("; {why}"));
                }
                "written"
            }
        };
        if options.is_some() {
            writeln!(io::stdout(), "{status} {} → {}{note}", source.as_str(), target.as_str())?;
        }
    }
    Ok(stale)
}

fn automatic(root: &Path, manifest: &Value, notes: &mut Vec<String>) -> Found<()> {
    let settings = Settings::load(manifest, notes)?;
    refresh(root, &settings, None, notes)?;
    Ok(())
}

/// For next-phase. No output, no project hooks. A digest never decides whether a phase can proceed.
pub fn refresh_digests(root: &Path) -> Found<()> {
    if let Some(manifest) = config::manifest(root)? {
        automatic(root, &manifest, &mut Vec::new())?;
    }
    Ok(())
}

pub(super) fn run(args: &[String]) -> Found<u8> {
    let Some(options) = options(args)? else {
        writeln!(io::stdout(), "{HELP}")?;
        return Ok(0);
    };
    let mut notes = Vec::new();
    let result = (|| {
        let manifest = config::manifest(&options.root)?;
        let settings = Settings::load(manifest.as_ref().unwrap_or(&Value::Null), &mut notes)?;
        refresh(&options.root, &settings, Some(&options), &mut notes)
    })();
    for note in notes {
        let _ = writeln!(io::stderr(), "digest: {note}");
    }
    match result {
        Ok(stale) => Ok(u8::from(stale)),
        Err(error) => {
            let _ = writeln!(io::stderr(), "[FAIL] digest: {}", visible(error.said(), false));
            Ok(1)
        }
    }
}
