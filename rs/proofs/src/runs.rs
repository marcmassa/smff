//! Whole checks shared by every checkout. Python and Rust update the same ordered file under flock.
use std::collections::{BTreeMap, BTreeSet};
use std::fs::DirBuilder;
use std::io::ErrorKind;
use std::os::unix::fs::{DirBuilderExt, MetadataExt};
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use base::error::{Found, Trouble, wrong};
use base::files::LIST;
use base::json::{self, Json, Value};
use base::text::{lines, path};
use kernel::git_state::{Env, MADE, git_as, is_object_id, moment};
use kernel::judge::Kind;
use kernel::python::os_error;
use kernel::safe_fs::{self, Name};
use kernel::{judge, look};

use crate::Judge;
use crate::code::{code, exists, hidden, listed, said, waiting};

#[path = "places.rs"]
pub mod places;

const KEPT: usize = 50;
const WAIT: Duration = Duration::from_secs(10);

/// A whole check run. Without Git, there is no commit. Legacy records can lack timestamps or full flags.
#[derive(Debug)]
pub struct Run {
    pub commit: Option<String>,
    pub at: Option<String>,
    pub full: Option<bool>,
}

struct Store {
    folder: PathBuf,
    name: Name,
    git: bool,
}

type Records = Vec<(String, Value)>;

// End the answer with a boolean so even trailing newlines in a folder survive said().
fn directory(root: &Path, what: &str) -> Found<PathBuf> {
    let answer = said(root, &["rev-parse", what, "--is-bare-repository"])?;
    match answer.rsplit_once('\n') {
        Some((name, "true" | "false")) if !name.is_empty() => Ok(root.join(path(name))),
        _ => wrong("git rev-parse: incomplete or invalid answer"),
    }
}

fn common(root: &Path) -> Found<PathBuf> {
    directory(root, "--git-common-dir")
}

fn repository(root: &Path) -> Found<bool> {
    let here = root.canonicalize().map_err(|e| os_error(&e, root))?;
    for folder in here.ancestors() {
        if look::entry(&folder.join(".git"))?.is_some() {
            return Ok(true);
        }
    }
    // A bare repository may itself hold the shared record for its linked worktrees.
    Ok(look::entry(&here.join("HEAD"))?.is_some()
        && look::seen(&here.join("objects"))?.is_some_and(|m| m.is_dir())
        && look::seen(&here.join("refs"))?.is_some_and(|m| m.is_dir()))
}

impl Store {
    fn of(root: &Path) -> Found<Self> {
        let git = repository(root)?;
        let (folder, name) = if git { (common(root)?, "smff/checks.json") } else { (root.into(), ".harness/checks.json") };
        Ok(Self { folder, name: Name::new(name)?, git })
    }

    fn read(&self) -> Found<Records> {
        let file = self.folder.join(self.name.as_str());
        let mark = || Ok::<_, Trouble>(look::entry(&file)?.map(|m| (m.dev(), m.ino(), m.len(), m.mtime(), m.mtime_nsec())));
        let before = mark()?;
        let bytes = safe_fs::read(&self.folder, &self.name, Some(LIST))
            .map_err(|e| Trouble::Other(format!("{}: {e}", self.name.as_str())))?;
        if before != mark()? || before.is_some() != bytes.is_some() {
            return wrong(format!("{} changed while it was being read", self.name.as_str()));
        }
        // Like json.loads(read_text(...)): invalid UTF-8 and broken JSON lose all passes.
        let value = bytes.as_deref().and_then(|b| std::str::from_utf8(b).ok()).and_then(json::parse);
        let Some(Value::Dict(mut entries)) = value else { return Ok(vec![]) };
        entries.retain(|(_, run)| run.dict().is_some());
        Ok(entries)
    }

    fn keep(&self, judge: Option<&Judge>, digest: &str, commit: &str, full: bool) -> Found<()> {
        let lock = Name::new(&format!("{}.lock", self.name.as_str()))?;
        let file = self.folder.join(lock.as_str());
        let parent = self.folder.join(if self.git { "smff" } else { ".harness" });
        match DirBuilder::new().mode(0o700).create(&parent) {
            Ok(()) => (),
            Err(e) if e.kind() == ErrorKind::AlreadyExists => (),
            Err(e) => return Err(os_error(&e, &parent)),
        }
        if look::entry(&file)?.is_some_and(|m| !m.is_file()) {
            return wrong(format!("{} must be a regular file", lock.as_str()));
        }
        safe_fs::locked(&self.folder, &lock, WAIT, || {
            // An update can start while another language holds the lock.
            if let Some(evidence) = judge {
                current(evidence)?;
            }
            let mut found = self.read()?;
            let old = found.iter().position(|p| p.0 == digest).map(|pos| found.remove(pos).1);
            if let Some(evidence) = judge {
                let mut full = full;
                if !full
                    && let Some(previous) = old
                    && previous.get("full") == Some(&Value::Bool(true))
                {
                    let legacy = self.legacy(evidence.root(), [&previous])?;
                    full = matches_kind(evidence, self.git, &legacy, &previous);
                }
                let now = SystemTime::now().duration_since(UNIX_EPOCH).map_err(|e| Trouble::Other(e.to_string()))?;
                let record = Value::Dict(vec![
                    ("commit".into(), if self.git { Value::Text(commit.into()) } else { Value::Null }),
                    ("at".into(), Value::Text(moment(now.as_secs() as i64))),
                    ("full".into(), Value::Bool(full)),
                    ("judge".into(), Value::Text(kind(evidence.kind()).into())),
                    ("program".into(), Value::Text(evidence.program().into())),
                ]);
                found.push((digest.into(), record));
            }
            found.drain(..found.len().saturating_sub(KEPT));
            let mut text = String::new();
            render(&Value::Dict(found), &mut text, 0)?;
            text.push('\n');
            if let Some(evidence) = judge {
                current(evidence)?;
            }
            safe_fs::replace(&self.folder, &self.name, text.as_bytes())
        })
    }
}

fn current(evidence: &Judge) -> Found<()> {
    if judge::of(evidence.root(), evidence.program())?.kind() != evidence.kind() {
        return wrong("the installation that judges the check changed");
    }
    Ok(())
}

fn kind(kind: Kind) -> &'static str {
    match kind {
        Kind::Commit => "commit",
        Kind::Installation => "installation",
    }
}

const START: &[&str] = &[
    "check.sh",
    ".agents/bootstrap.sh",
    ".agents/program/run.sh",
    ".agents/program/source",
    ".harness/installed.json",
    "rs/smff/Cargo.toml",
    ".agents/lib",
];

impl Store {
    // A Python pass belongs to its own commit. Ask about all of them at once.
    // :./ is relative to the project even when the path to it contains newlines.
    fn legacy<'a>(&self, root: &Path, rows: impl IntoIterator<Item = &'a Value>) -> Found<BTreeMap<String, Kind>> {
        let mut found = BTreeMap::new();
        if !self.git {
            return Ok(found);
        }
        let ids: BTreeSet<_> = rows
            .into_iter()
            .filter(|v| v.get("judge").is_none())
            .filter_map(|v| v.get("commit")?.text())
            .filter(|id| is_object_id(id))
            .collect();
        if ids.is_empty() {
            return Ok(found);
        }
        // Like code::exists, check Git's inputs before cat-file. No parent walk.
        look::read(&self.folder.join("shallow"), LIST)?;
        look::read(&self.folder.join("info/grafts"), LIST)?;
        // The empty path names the root tree. Unlike ^{tree} it does
        // not issue a type error for an old record pointing to a blob.
        let mut input = String::new();
        for id in &ids {
            input.push_str(&format!("{id}\n{id}:\n"));
            for path in START {
                input.push_str(&format!("{id}:./{path}\n"));
            }
        }
        let args = [MADE[0], MADE[1], "cat-file", "--batch-check"];
        let done = git_as(Env::All, root, &args, Some(input.as_bytes()), None)?;
        if !done.well() || !done.errors.is_empty() {
            return wrong(format!("git cat-file (exit {}): {}", done.code, String::from_utf8_lossy(&done.errors)));
        }
        let invalid = || Trouble::Other("git cat-file: incomplete or invalid answer".into());
        let text = done.text();
        let mut lines = text.strip_suffix('\n').ok_or_else(invalid)?.split('\n');
        let mut queries = input.lines();
        let mut next = || {
            let query = queries.next().ok_or_else(invalid)?;
            let line = lines.next().ok_or_else(invalid)?;
            if line.strip_suffix(" missing") == Some(query) {
                return Ok(None);
            }
            let mut parts = line.split(' ');
            match (parts.next(), parts.next(), parts.next(), parts.next()) {
                (Some(id), Some(kind @ ("commit" | "blob" | "tree" | "tag")), Some(n), None)
                    if is_object_id(id) && n.parse::<u64>().is_ok() =>
                {
                    Ok(Some((id, kind)))
                }
                _ => Err(invalid()),
            }
        };
        let mut libraries = BTreeMap::new();
        for id in ids {
            let object = next()?;
            let tree = next()?;
            let mut tracked = false;
            for &name in START {
                if let Some((hash, kind)) = next()? {
                    if name == ".agents/lib" && kind == "tree" && !tracked {
                        // Only the ambiguous case of a library without another
                        // start file needs a recursive listing. Share identical trees.
                        if !libraries.contains_key(hash) {
                            let paths = said(root, &["ls-tree", "--full-tree", "-r", "--name-only", "-z", hash, "--"])?;
                            libraries.insert(hash, paths.split_terminator('\0').any(|p| p.ends_with(".sh")));
                        }
                        tracked = libraries[hash];
                    } else {
                        tracked = true;
                    }
                }
            }
            if object == Some((id, "commit")) {
                if !matches!(tree, Some((_, "tree"))) {
                    return Err(invalid());
                }
                found.insert(id.into(), if tracked { Kind::Commit } else { Kind::Installation });
            }
        }
        if lines.next().is_some() {
            return Err(invalid());
        }
        Ok(found)
    }
}

fn matches_kind(judge: &Judge, git: bool, legacy: &BTreeMap<String, Kind>, run: &Value) -> bool {
    match run.get("judge") {
        Some(value) => value.text() == Some(kind(judge.kind())),
        None if !git => judge.kind() == Kind::Commit,
        None => run.get("commit").and_then(Value::text).and_then(|id| legacy.get(id)) == Some(&judge.kind()),
    }
}

/// Read checks.json under judge.root(), keyed by code digest. Match the kind alone.
/// The program identifies who did the work. For a legacy record infer the kind from its commit.
pub fn runs(judge: &Judge) -> Found<BTreeMap<String, Run>> {
    let store = Store::of(judge.root())?;
    let mut kept = BTreeMap::new();
    let rows = store.read()?;
    let legacy = store.legacy(judge.root(), rows.iter().map(|(_, v)| v))?;
    for (digest, v) in rows {
        if matches_kind(judge, store.git, &legacy, &v) {
            let text = |name| v.get(name).and_then(Value::text).map(String::from);
            let full = if let Some(Value::Bool(b)) = v.get("full") { Some(*b) } else { None };
            kept.insert(digest, Run { commit: text("commit"), at: text("at"), full });
        }
    }
    Ok(kept)
}

// json.dumps(indent=1), in insertion order, with ASCII escapes and room for the final newline.
fn render(value: &Value, out: &mut String, level: usize) -> Found<()> {
    let line = |out: &mut String, n| {
        out.push('\n');
        out.extend(std::iter::repeat_n(' ', n));
    };
    match value {
        Value::Dict(items) if !items.is_empty() => {
            out.push('{');
            for (i, (name, value)) in items.iter().enumerate() {
                if i > 0 {
                    out.push(',');
                }
                line(out, level + 1);
                name.write(out);
                out.push_str(": ");
                render(value, out, level + 1)?;
            }
            line(out, level);
            out.push('}');
        }
        Value::List(items) if !items.is_empty() => {
            out.push('[');
            for (i, value) in items.iter().enumerate() {
                if i > 0 {
                    out.push(',');
                }
                line(out, level + 1);
                render(value, out, level + 1)?;
            }
            line(out, level);
            out.push(']');
        }
        _ => value.write(out),
    }
    if out.len() as u64 >= LIST {
        return wrong(format!("checks.json exceeds {LIST} bytes"));
    }
    Ok(())
}

fn begin(root: &Path, git: bool) -> Found<String> {
    if !git {
        return Ok(format!("began {}", code(root, None)?));
    }
    if !exists(root, "HEAD")? {
        let branch = said(root, &["symbolic-ref", "HEAD"])?;
        if branch.starts_with("refs/heads/") && said(root, &["for-each-ref", "--format=%(refname)", &branch])?.is_empty() {
            return Ok("the repository has no commit yet".into());
        }
        return wrong("cannot read the commit of HEAD");
    }
    let head = said(root, &["rev-parse", "--verify", "HEAD^{commit}"])?;
    if !is_object_id(&head) {
        return wrong("git rev-parse: incomplete commit of HEAD");
    }
    let left = waiting(root)?;
    let unseen = hidden(root)?;
    if !unseen.is_empty() {
        return Ok(format!(
            "Git does not look at {}: show it with git update-index --no-skip-worktree --no-assume-unchanged <file>, or with git sparse-checkout disable",
            listed(&unseen, 3)?
        ));
    }
    if !left.is_empty() {
        return Ok(format!("not committed when it began: {}", listed(&left, 3)?));
    }
    Ok(format!("began {head}"))
}

fn end(root: &Path, judge: Option<&Judge>, began: &str, full: bool) -> Found<String> {
    let passed = judge.is_some();
    let Some(commit) = began.strip_prefix("began ") else {
        return Ok(if passed { began.into() } else { String::new() });
    };
    let store = Store::of(root)?;
    if store.git && passed {
        let left = waiting(root)?;
        if !left.is_empty() {
            return Ok(format!("not committed when it ended: {}", listed(&left, 3)?));
        }
    }
    if passed && begin(root, store.git)? != began {
        return Ok(if store.git { "there was another commit when it ended" } else { "a file changed while it ran" }.into());
    }
    if !is_object_id(commit) {
        return wrong("invalid start of a whole run");
    }
    let digest = if store.git { code(root, Some(commit))? } else { commit.into() };
    store.keep(judge, &digest, commit, full)?;
    Ok(String::new())
}

/// What `check` keeps from the beginning of a whole run for its end: `began ...`, or why it can prove nothing.
pub fn began(root: &Path, running: &str) -> Found<String> {
    judge::of(root, running)?;
    begin(root, repository(root)?)
}

/// Keep the pass of a whole run that passed. It gives why it does not count, or nothing.
pub fn passed(root: &Path, running: &str, began: &str, full: bool) -> Found<String> {
    end(root, Some(&judge::of(root, running)?), began, full)
}

/// Take away the pass of the code of a run that failed. If it cannot be known which, or written, all of them go (E5).
pub fn failed(root: &Path, began: Option<&str>) -> Found<()> {
    if let Some(began) = began
        && end(root, None, began, false).is_ok()
    {
        return Ok(());
    }
    let store = Store::of(root)?;
    if safe_fs::exists(&store.folder, &store.name)? { safe_fs::remove(&store.folder, &store.name) } else { Ok(()) }
}

/// begin prints the opaque start line consumed by end. An ineligible run explains why, a failed run invalidates its pass.
pub(crate) fn main(args: &[String], running: Option<&str>) -> Found<u8> {
    let [action, root, rest @ ..] = args else { return wrong("proof-run needs begin or end and the project folder") };
    let root = path(root);
    let judge = || judge::of(&root, running.unwrap_or_default());
    let answer = match (action.as_str(), rest) {
        ("begin", []) => {
            judge()?;
            begin(&root, repository(&root)?)?
        }
        ("end", [began, status, flags @ ..]) if flags.is_empty() || flags == ["--full"] => {
            // A failure can only revoke. An intervening update cannot save a stale pass.
            let evidence = (status == "0").then(judge).transpose()?;
            end(&root, evidence.as_ref(), began, !flags.is_empty())?
        }
        _ => return wrong("proof-run begin ROOT or end ROOT BEGAN CODE [--full]"),
    };
    use std::io::{self, Write};
    writeln!(io::stdout(), "{}", lines(&answer).collect::<Vec<_>>().join(" "))?;
    Ok(0)
}
