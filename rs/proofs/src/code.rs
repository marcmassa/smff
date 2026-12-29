//! What Git says about reviewed code. Keep system names lossless until display.
use std::collections::{HashMap, HashSet};
use std::io::Read;
use std::os::unix::process::ExitStatusExt;
use std::path::Path;
use std::process::{Command, Stdio};
use std::time::Duration;

use base::chars::is_printable;
use base::digest::sha256;
use base::error::{Found, Trouble, wrong};
use base::files::LIST;
use base::json::Value;
use base::text::{cut, from_os, path, quoted, strip};
use kernel::git_state::{Ended, Env, MADE, git_as, git_list, is_object_id};
use kernel::{look, optional};

#[path = "receipt.rs"]
mod receipt;
pub use kernel::git_state::common_folder as shared;
pub use receipt::*;

pub const GATES: [&str; 4] = ["approval", "checks", "merged", "review"];
pub const SETTING: &str = "\"proofs\" in .agents/agentic.json";
const LINES: [&str; 4] = ["main", "master", "trunk", "develop"];

#[derive(Debug)]
pub struct Settings {
    pub approval: bool,
    pub checks: bool,
    pub merged: bool,
    pub review: bool,
    pub main_line: Option<String>,
}

pub fn settings(root: &Path) -> Found<Settings> {
    let manifest = optional::manifest(root)?;
    let mut result = Settings { approval: true, checks: true, merged: true, review: true, main_line: None };
    let Some(said) = manifest.get("proofs") else { return Ok(result) };
    let Some(entries) = said.dict() else { return wrong(format!("{SETTING} must be an object")) };
    for (name, value) in entries {
        let gate = match name.as_str() {
            "approval" => &mut result.approval,
            "checks" => &mut result.checks,
            "merged" => &mut result.merged,
            "review" => &mut result.review,
            "main_line" => {
                let Some(line) = value.text().filter(|s| !strip(s).is_empty()) else {
                    return wrong(format!("{SETTING}: main_line must be the name of a branch"));
                };
                result.main_line = Some(line.into());
                continue;
            }
            _ => return wrong(format!("{SETTING} has no {}: it takes {} and main_line", quoted(name), GATES.join(", "))),
        };
        let Value::Bool(on) = value else { return wrong(format!("{SETTING}: {name} must be true or false")) };
        *gate = *on;
    }
    if !result.checks && manifest.get("verification").and_then(|v| v.get("require_full_before_done")).is_some_and(Value::is_true)
    {
        return wrong(format!(
            "{SETTING} turns \"checks\" off, and verification.require_full_before_done asks for them: take one out"
        ));
    }
    Ok(result)
}

fn incomplete(what: &str) -> Trouble {
    Trouble::Other(format!("git {what}: incomplete or invalid answer"))
}

fn failure(what: &str, done: &Ended) -> Trouble {
    let errors = String::from_utf8_lossy(&done.errors);
    let first = strip(&errors).lines().next().map(str::to_owned).unwrap_or_else(|| format!("exit {}", done.code));
    Trouble::Other(format!("git {what}: {first}"))
}

// git_list checks directory warnings in C but returns only the original stderr.
// Repeat Env::All for diagnostics alone. A filter may give different content in C.
fn diagnostics(root: &Path, args: &[&str]) -> Found<Vec<u8>> {
    let mut git = Command::new("git");
    git.args(["--literal-pathspecs", "-C"]).arg(root).args(MADE).args(args.iter().map(|arg| path(arg))).env("LC_ALL", "C");
    for (name, _) in std::env::vars_os() {
        if name.as_encoded_bytes().starts_with(b"GIT_") {
            git.env_remove(name);
        }
    }
    let failed = |e| Trouble::Other(format!("git {}: {e}", args[0]));
    let mut child = git.stdout(Stdio::null()).stderr(Stdio::piped()).spawn().map_err(failed)?;
    let mut pipe = child.stderr.take().ok_or_else(|| incomplete(args[0]))?;
    // As in git_list, a filter cannot hold the pipe indefinitely after Git exits.
    let (send, receive) = std::sync::mpsc::channel();
    std::thread::spawn(move || {
        let mut bytes = Vec::new();
        let _ = send.send(pipe.read_to_end(&mut bytes).map(|_| bytes));
    });
    let status = child.wait().map_err(failed)?;
    if let Some(signal) = status.signal() {
        return wrong(format!("git {} was killed by signal {signal}", args[0]));
    }
    receive.recv_timeout(Duration::from_secs(5)).map_err(|_| incomplete(args[0]))?.map_err(failed)
}

// Git deliberately opens these two worktree files without following a final link.
// In particular, keep rejecting the same diagnostic for info/attributes or excludesFile.
fn ignored_link(root: &Path, line: &str) -> Found<bool> {
    let Some(name) =
        line.strip_prefix("warning: unable to access '").and_then(|s| s.strip_suffix("': Too many levels of symbolic links"))
    else {
        return Ok(false);
    };
    if name.starts_with('/')
        || name.split('/').any(|part| part == "..")
        || !matches!(name.rsplit('/').next(), Some(".gitignore" | ".gitattributes"))
    {
        return Ok(false);
    }
    // Git follows configured files, even when it prints a worktree-relative path.
    for key in ["core.excludesFile", "core.attributesFile"] {
        let setting = said(root, &["config", "-z", "--path", "--default", "", "--get", key])?;
        let file = setting.strip_suffix('\0').ok_or_else(|| incomplete("config"))?;
        if path(file) == path(name) {
            return Ok(false);
        }
    }
    Ok(true)
}

fn ask(root: &Path, args: &[&str]) -> Found<Ended> {
    let options = [&MADE[..], args].concat();
    let done = if args.contains(&"-z") {
        git_list(Env::All, root, &options, None)?
    } else {
        git_as(Env::All, root, &options, None, None)?
    };
    if done.well() && !done.errors.is_empty() {
        let warnings = diagnostics(root, args)?;
        // A failed optional clean filter prints errors but status still uses the original bytes.
        let status = args.starts_with(&["--no-optional-locks", "status"]) || args.first() == Some(&"status");
        for errors in [&done.errors, &warnings] {
            for line in String::from_utf8_lossy(errors).lines() {
                if (!status && (line.starts_with("error:") || line.starts_with("fatal:")))
                    || (line.starts_with("warning: unable to access") && (args[0] == "config" || !ignored_link(root, line)?))
                    || line.starts_with("warning: ignoring broken ref")
                    || line.starts_with("warning: could not open")
                {
                    return wrong(format!("git {}: {line}", args[0]));
                }
            }
        }
    }
    Ok(done)
}

pub fn said(root: &Path, args: &[&str]) -> Found<String> {
    let done = ask(root, args)?;
    if !done.well() {
        return Err(failure(args[0], &done));
    }
    let end = if args.contains(&"-z") { b'\0' } else { b'\n' };
    if done.out.last().is_some_and(|&last| last != end) {
        return Err(incomplete(args[0]));
    }
    Ok(done.text().trim_end_matches('\n').to_owned())
}

fn revisions(names: &[&str]) -> Found<()> {
    for name in names {
        if name.starts_with('-') || name.is_empty() {
            return wrong(format!("invalid Git revision: {}", quoted(name)));
        }
    }
    Ok(())
}

/// Git itself opens these even for cat-file -e. Check them before asking
/// about a commit: a FIFO can hold Git forever and an unreadable graft or
/// shallow boundary can silently change the parent graph.
struct History {
    grafts: Vec<u8>,
}

impl History {
    fn read(root: &Path) -> Found<Self> {
        let common = said(root, &["rev-parse", "--git-common-dir"])?;
        if common.is_empty() {
            return Err(incomplete("rev-parse --git-common-dir"));
        }
        let dir = root.join(path(&common));
        look::read(&dir.join("shallow"), LIST)?;
        Ok(Self { grafts: look::read(&dir.join("info/grafts"), LIST)?.unwrap_or_default() })
    }

    /// Replacements are disabled in Git. Grafts still affect the parent walk.
    fn check(&self, root: &Path, names: &[&str], history: bool) -> Found<()> {
        revisions(names)?;
        if !history {
            return Ok(());
        }
        if said(root, &["rev-parse", "--is-shallow-repository"])? != "false" {
            return wrong("this clone has only a part of the history: run git fetch --unshallow");
        }
        let text = String::from_utf8_lossy(&self.grafts);
        let mut grafts = HashSet::new();
        for line in text.lines() {
            if let Some(id) = line.split_whitespace().next().filter(|id| !id.starts_with('#')) {
                if !is_object_id(id) {
                    return wrong(format!("cannot read graft in info/grafts: {id}"));
                }
                grafts.insert(id);
            }
        }
        if !grafts.is_empty() {
            let args = [&["rev-list"][..], names, &["--"]].concat();
            for id in said(root, &args)?.lines() {
                if grafts.contains(id) {
                    return wrong(format!("cannot prove the original work: Git graft for {id}"));
                }
            }
        }
        Ok(())
    }
}

fn original(root: &Path, names: &[&str], history: bool) -> Found<()> {
    History::read(root)?.check(root, names, history)
}

pub fn is_code(name: &str) -> bool {
    if name == "feature_list.json" || name.starts_with("progress/") || name.starts_with(".harness/") {
        return false;
    }
    let spec = name.strip_prefix(".kiro/").unwrap_or(name);
    !matches!(spec.strip_prefix("specs/").and_then(|s| s.split_once('/')),
        Some((dir, "requirements.md" | "design.md" | "tasks.md")) if !dir.is_empty() && dir != "templates")
}

/// In Git hash the raw ls-tree records including their final NUL. The walk outside Git
/// instead puts NULs *between* name/digest pairs.
pub fn code(root: &Path, commit: Option<&str>) -> Found<String> {
    let mut bytes = Vec::new();
    if let Some(commit) = commit.filter(|s| !s.is_empty()) {
        original(root, &[commit], false)?;
        let tree = said(root, &["ls-tree", "-r", "-z", commit, "--"])?;
        for entry in tree.split_terminator('\0') {
            let Some((_, name)) = entry.split_once('\t') else { return Err(incomplete("ls-tree")) };
            if is_code(name) {
                bytes.extend(path(entry).as_os_str().as_encoded_bytes());
                bytes.push(0);
            }
        }
    } else {
        for file in checks::inputs::source_files(root)? {
            let name = file.strip_prefix(root).map_err(|_| Trouble::Other(format!("outside project: {}", file.display())))?;
            if is_code(&from_os(name.as_os_str())) {
                if !bytes.is_empty() {
                    bytes.push(0);
                }
                bytes.extend(name.as_os_str().as_encoded_bytes());
                bytes.push(0);
                bytes.extend(checks::inputs::file_digest(&file)?.bytes());
            }
        }
    }
    Ok(sha256(&bytes))
}

fn diff(root: &Path, before: &str, after: &str) -> Found<Vec<String>> {
    let args =
        ["diff-tree", "-r", "-z", "--name-only", "--no-renames", "--ignore-submodules=none", "--relative", before, after, "--"];
    Ok(said(root, &args)?.split_terminator('\0').filter(|s| is_code(s)).map(String::from).collect())
}

pub fn changed(root: &Path, before: &str, after: &str) -> Found<Vec<String>> {
    original(root, &[before, after], false)?;
    diff(root, before, after)
}

pub fn alike(root: &Path, first: &str, second: &str) -> Found<bool> {
    Ok(changed(root, first, second)?.is_empty())
}

pub fn inside(root: &Path) -> Found<String> {
    said(root, &["rev-parse", "--show-prefix"])
}

pub fn waiting(root: &Path) -> Found<Vec<String>> {
    original(root, &["HEAD"], false)?;
    let prefix = inside(root)?;
    let args = [
        "--no-optional-locks",
        "status",
        "--porcelain=v1",
        "-z",
        "--untracked-files=all",
        "--no-renames",
        "--ignore-submodules=untracked",
        "--",
        ".",
    ];
    let mut names = Vec::new();
    for row in said(root, &args)?.split_terminator('\0') {
        let Some(name) = row.get(3..).and_then(|s| s.strip_prefix(&prefix)) else { return Err(incomplete("status")) };
        if is_code(name) {
            names.push(name.into());
        }
    }
    Ok(names)
}

pub fn hidden(root: &Path) -> Found<Vec<String>> {
    let mut names = Vec::new();
    for row in said(root, &["ls-files", "-v", "-z", "--", "."])?.split_terminator('\0') {
        let Some((flag, name)) = row.split_once(' ') else { return Err(incomplete("ls-files")) };
        if (flag == "S" || flag.starts_with(char::is_lowercase)) && is_code(name) {
            names.push(name.into());
        }
    }
    Ok(names)
}

pub fn listed(names: &[String], most: usize) -> Found<String> {
    let mut shown = String::new();
    for (i, name) in names.iter().take(most).enumerate() {
        if i > 0 {
            shown.push_str(", ");
        }
        // cut counts a surrogateescaped byte as one character.
        let mut rest = name.as_str();
        while !rest.is_empty() {
            let unit = cut(rest, 1);
            if unit.starts_with(is_printable) {
                shown.push_str(unit);
            } else {
                shown.push('?');
            }
            rest = &rest[unit.len()..];
        }
    }
    if names.len() > most {
        shown.push_str(&format!(" and {} more", names.len() - most));
    }
    Ok(shown)
}

pub fn plain(name: &str) -> &str {
    name.strip_prefix("origin/").unwrap_or(name)
}

pub type Tips = Vec<(String, String)>;

/// Committer order for all branches. For a particular branch prefer local, then origin.
pub fn tips(root: &Path, branch: Option<&str>) -> Found<Tips> {
    History::read(root)?;
    branches(root, branch)
}

fn branches(root: &Path, branch: Option<&str>) -> Found<Tips> {
    let text = said(
        root,
        &["for-each-ref", "--sort=-committerdate", "--format=%(objectname) %(refname)", "refs/heads", "refs/remotes/origin"],
    )?;
    let mut positions = HashMap::new();
    let mut all = Tips::new();
    for row in text.lines() {
        let Some((id, full)) = row.split_once(' ') else { return Err(incomplete("for-each-ref")) };
        let Some(name) = full.splitn(3, '/').nth(2).filter(|_| is_object_id(id)) else { return Err(incomplete("for-each-ref")) };
        if name != "origin/HEAD" {
            let i = *positions.entry(name).or_insert_with(|| {
                all.push((name.into(), String::new()));
                all.len() - 1
            });
            all[i].1 = id.into();
        }
    }
    Ok(if let Some(line) = branch { named(&all, line) } else { all })
}

fn named(all: &Tips, line: &str) -> Tips {
    [line, &format!("origin/{line}")].into_iter().filter_map(|s| all.iter().find(|(k, _)| k == s).cloned()).collect()
}

fn main_tips(root: &Path) -> Found<(String, Tips)> {
    let setting =
        settings(root)?.main_line.or_else(|| std::env::var_os("HARNESS_MAIN_BRANCH").map(|s| from_os(&s))).unwrap_or_default();
    let line = plain(&setting);
    let all = branches(root, None)?;
    let choices = if line.is_empty() { &LINES[..] } else { std::slice::from_ref(&line) };
    let there: Vec<_> = choices.iter().copied().filter(|s| !named(&all, s).is_empty()).collect();
    if let [name] = there[..] {
        return Ok((name.into(), named(&all, name)));
    }
    if all.is_empty() {
        return wrong("this repository has no commit yet: make the first one");
    }
    let why = if !line.is_empty() {
        format!("there is no branch {line}")
    } else if there.is_empty() {
        format!("no branch is called {}", LINES.join(", "))
    } else {
        format!("more than one branch can be the main line: {}", there.join(", "))
    };
    wrong(format!("{why}: write \"main_line\", the branch that receives finished work, in {SETTING}"))
}

pub fn main_line(root: &Path) -> Found<String> {
    History::read(root)?;
    Ok(main_tips(root)?.0)
}

pub fn absent(commit: &str) -> String {
    format!(
        "this clone does not have the reviewed commit: run git fetch origin {commit}, or review the main line, if it has that work"
    )
}

pub fn exists(root: &Path, commit: &str) -> Found<bool> {
    if commit.is_empty() {
        return Ok(false);
    }
    History::read(root)?;
    present(root, commit)
}

fn present(root: &Path, commit: &str) -> Found<bool> {
    revisions(&[commit])?;
    let name = format!("{commit}^{{commit}}");
    let done = ask(root, &["cat-file", "-e", &name])?;
    if done.well() {
        return Ok(true);
    }
    // cat-file uses 128 both for an unknown name and when Git itself failed.
    // Ask for a quiet verification instead of recognizing a localized diagnostic.
    if done.code == 128 {
        let verify = ask(root, &["rev-parse", "--verify", "-q", &name])?;
        if verify.code == 1 && verify.out.is_empty() && verify.errors.is_empty() {
            return Ok(false);
        }
    }
    Err(failure("cat-file", &done))
}
