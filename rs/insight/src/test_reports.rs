//! JUnit results for the local measures. A run can produce a note for the person, never a new gate result.
use std::collections::{BTreeMap, BTreeSet, HashSet};
use std::path::Path;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use base::digest::sha256;
use base::error::Found;
use base::json::Value;
use base::text::from_system;
use kernel::events::{self, Listener};
use kernel::git_state::{self, Env};
use kernel::optional;

mod files;
mod junit;
mod xml;

const BUDGET: Duration = Duration::from_secs(5);
const MOST: usize = 10_000;
const LATE: &str = "not read in 5 s";
const TOO_MANY: &str = "past the first 10000 suites";
const KEEP: usize = 100;
const EVENT: &str = "tests finished";

#[derive(Default)]
struct Left(BTreeMap<&'static str, usize>);

impl Left {
    fn add(&mut self, reason: &'static str, count: usize) {
        if count > 0 {
            *self.0.entry(reason).or_default() += count;
        }
    }

    fn summary(&self, written: usize) -> String {
        let mut out = format!("suites recorded: {written}");
        if !self.0.is_empty() {
            out.push_str("; left out: ");
            out.push_str(&self.0.iter().map(|(reason, count)| format!("{count} {reason}")).collect::<Vec<_>>().join(", "));
        }
        out
    }
}

/// A tree is an assertion about the code that was tested. Only a new report of this run is exempt from the clean check.
fn tree(root: &Path, since: SystemTime, reports: &BTreeSet<&str>) -> Option<String> {
    let limit = Some(Duration::from_secs(1));
    let log = ["--no-replace-objects", "log", "-1", "--no-show-signature", "--format=%H %T %ct"];
    let commit = git_state::git_as(Env::All, root, &log, None, limit).ok()?;
    if !commit.well() || !commit.errors.is_empty() {
        return None;
    }
    let text = std::str::from_utf8(&commit.out).ok()?;
    let (head, more) = text.trim().split_once(' ')?;
    let (tree, at) = more.split_once(' ')?;
    if !git_state::is_object_id(head)
        || !git_state::is_object_id(tree)
        || at.parse::<u64>().ok()? > since.duration_since(UNIX_EPOCH).ok()?.as_secs()
    {
        return None;
    }
    let args = [
        "--no-optional-locks",
        "--no-replace-objects",
        "status",
        "--porcelain=v2",
        "--branch",
        "--no-ahead-behind",
        "-z",
        "--untracked-files=all",
        "--no-renames",
        "--ignore-submodules=none",
    ];
    let status = git_state::git_as(Env::All, root, &args, None, limit).ok()?;
    if !status.well() || !status.errors.is_empty() {
        return None;
    }
    // HEAD might have moved between the two commands. Never attach a different commit's clean status to this tree.
    let mut matched = false;
    for entry in status.out.strip_suffix(&[0])?.split(|&byte| byte == 0) {
        if let Some(id) = entry.strip_prefix(b"# branch.oid ") {
            if matched || id != head.as_bytes() {
                return None;
            }
            matched = true;
        } else if !entry.starts_with(b"# ") && !reports.contains(from_system(entry.strip_prefix(b"? ")?).as_str()) {
            return None;
        }
    }
    matched.then(|| tree.into())
}

fn collect(root: &Path, since: SystemTime, listener: &dyn Listener) -> Found<Option<String>> {
    let given = std::path::absolute(root)?;
    let root = root.canonicalize()?;
    let root = root.as_path();
    let manifest = optional::manifest(root)?;
    let globs = files::declared(&manifest)?;
    if globs.is_empty() || !optional::installed(root, "insight")? {
        return Ok(None);
    }
    let enabled = match manifest.get("activity") {
        Some(setting @ Value::Dict(_)) => setting.get("enabled").is_none_or(Value::is_true),
        setting => setting.is_none_or(Value::is_true),
    };
    if !enabled {
        return Ok(None);
    }

    let names = junit::Names::new(&given, root);
    let mut left = Left::default();
    let files = files::find(root, &globs, since, &mut left)?;
    let until = Instant::now() + BUDGET;
    let mut suites = junit::Suites::new();
    let mut seen = HashSet::new();
    let mut reports = BTreeSet::new();
    for (index, (path, file)) in files.iter().enumerate() {
        if Instant::now() >= until {
            left.add(LATE, files.len() - index);
            break;
        }
        let bytes = match file.read(root, path) {
            Ok(bytes) => bytes,
            Err(why) => {
                left.add(why, 1);
                continue;
            }
        };
        let digest = sha256(&bytes);
        let path = path.as_str();
        if seen.contains(&digest) {
            reports.insert(path);
            left.add("the same as another", 1);
            continue;
        }
        let title = Path::new(path).file_stem().and_then(|s| s.to_str()).unwrap_or("unnamed");
        match junit::read(&bytes, title, &names, until) {
            Ok(found) => {
                seen.insert(digest);
                reports.insert(path);
                for (name, counts) in found {
                    if suites.len() == MOST && !suites.contains_key(&name) {
                        left.add(TOO_MANY, 1);
                    } else {
                        suites.entry(name).or_default().join(counts);
                    }
                }
            }
            Err(why) => left.add(why, 1),
        }
    }

    let mut kept: Vec<_> = suites.into_iter().collect();
    kept.sort_unstable_by(|(a, x), (b, y)| {
        (x.failed == 0).cmp(&(y.failed == 0)).then_with(|| y.seconds.total_cmp(&x.seconds)).then_with(|| a.cmp(b))
    });
    left.add("suites past the first 100", kept.len().saturating_sub(KEEP));
    kept.truncate(KEEP);
    let tree = if kept.is_empty() { None } else { tree(root, since, &reports) }.map_or(Value::Null, Value::Text);
    let total = kept.len();
    let mut written = 0;
    for (name, suite) in kept {
        // emit deliberately discards listener failures. Here we need the first write error to stop going back to a held lock.
        let Some(fields) = events::known(EVENT, &suite.fields(name, &tree)) else { break };
        if listener.receive(root, EVENT, None, Some(&fields)).is_err() {
            break;
        }
        written += 1;
    }
    left.add("suites not written: the log is held or cannot be written", total - written);
    Ok(Some(left.summary(written)))
}

/// Call once after checks, with the time they started. Omit for --group. Under --quiet discard the note, not the records.
pub fn record_tests(root: &Path, since: SystemTime) -> Option<String> {
    let note = match std::panic::catch_unwind(|| collect(root, since, &log::Activity)) {
        Ok(Ok(note)) => note?,
        Ok(Err(error)) => format!("nothing read: {}", error.why()),
        Err(_) => "nothing read: could not collect test results".into(),
    };
    Some(format!("test reports: {note}"))
}

#[cfg(test)]
#[path = "../tests/unit/results.rs"]
mod tests;
