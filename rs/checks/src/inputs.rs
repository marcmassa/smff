//! Project files, input fingerprints and the Git baseline of a package selector.
use rustix::{fs::OFlags, io::Errno};
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::fs::{File, Metadata, OpenOptions};
use std::os::unix::fs::{FileTypeExt, MetadataExt, OpenOptionsExt};
use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use base::digest::sha256;
use base::error::{Found, Trouble, wrong};
use base::files::mark_of;
use base::json::{Json, Value};
use base::text::{from_os, from_system, path, quoted, utf8};
use kernel::git_state::{Ended, Env, git_as, git_list, is_object_id};
use kernel::look;
use kernel::python::{os_error, str_of};

use crate::{Check, Name};

const EXCLUDED: &[&str] = &[
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".terraform",
    "build",
    "dist",
    "vendor",
    ".vendor",
    ".virtualenvs",
    ".harness",
];
const STAGES: &[&str] = &["edit", "phase", "delivery", "full"];
const LIMIT: Option<Duration> = Some(Duration::from_secs(60));

/// Files before sorted subfolders, as in os.walk.
pub fn source_files(root: &Path) -> Found<Vec<PathBuf>> {
    walk(root, None)
}

#[expect(clippy::disallowed_methods, reason = "os.walk needs entry types and directory errors")]
fn walk(root: &Path, patterns: Option<&[String]>) -> Found<Vec<PathBuf>> {
    let mut files = Vec::new();
    let mut pending = vec![root.to_owned()];
    while let Some(folder) = pending.pop() {
        let relative = folder.strip_prefix(root).unwrap();
        let failed = |e| os_error(&e, relative);
        let entries = match std::fs::read_dir(&folder) {
            Ok(dir) => dir,
            Err(e) => {
                let name = from_os(relative.as_os_str());
                if e.kind() == std::io::ErrorKind::PermissionDenied
                    && patterns.is_none()
                    && git_as(Env::Keep, root, &["check-ignore", "-q", "--", &name], None, LIMIT).is_ok_and(|r| r.well())
                {
                    use std::io::{self, Write};
                    writeln!(io::stderr(), "[NOTE] skipping unreadable directory ignored by Git: {}", quoted(&name))?;
                    continue;
                }
                return Err(failed(e));
            }
        };
        let mut entries = entries.collect::<std::io::Result<Vec<_>>>().map_err(failed)?;
        entries.sort_by_cached_key(|e| from_os(&e.file_name()));
        let mut dirs = Vec::new();
        for entry in entries {
            let place = entry.path();
            let kind = entry.file_type().map_err(|e| os_error(&e, place.strip_prefix(root).unwrap()))?;
            if kind.is_dir() {
                if !EXCLUDED.contains(&from_os(&entry.file_name()).as_str())
                    && patterns
                        .is_none_or(|p| possible(&format!("{}/", from_os(place.strip_prefix(root).unwrap().as_os_str())), p))
                {
                    dirs.push(place);
                }
            } else if !kind.is_symlink() {
                files.push(place);
            }
        }
        pending.extend(dirs.into_iter().rev());
    }
    Ok(files)
}

pub(crate) fn outside(root: &Path) -> Found<bool> {
    if std::env::var_os("GIT_DIR").is_some() {
        return Ok(false);
    }
    for dir in root.canonicalize().map_err(|e| os_error(&e, root))?.ancestors() {
        if look::entry(&dir.join(".git"))?.is_some() {
            return Ok(false);
        }
    }
    Ok(true)
}

fn names(ended: &Ended, what: &str) -> Found<Vec<Name>> {
    if !ended.out.is_empty() && !ended.out.ends_with(&[0]) {
        return wrong(format!("git {what}: incomplete list of paths"));
    }
    Ok(ended.text().split('\0').filter(|s| !s.is_empty()).map(String::from).collect())
}

/// A broken index cannot authorize a shorter list.
pub fn project_files(root: &Path) -> Found<Vec<Name>> {
    files_for(root, None)
}

// Retry Git warnings only for unreachable folders. Check every retry.
fn listing(root: &Path, args: &[&str], timeout: Option<Duration>, scope: Option<&[String]>) -> Found<Ended> {
    let mut excluded = BTreeSet::new();
    loop {
        let options: Vec<_> = args.iter().copied().chain(excluded.iter().map(String::as_str)).collect();
        let error = match git_list(Env::Keep, root, &options, timeout) {
            Ok(answer) => return Ok(answer),
            Err(error) => crate::relative_error(root, error),
        };
        let Some((_, warning)) = error.said().split_once("warning: could not open directory '") else { return Err(error) };
        let Some((folder, _)) = warning.rsplit_once("':") else { return Err(error) };
        if !folder.ends_with('/') || scope.is_none_or(|p| possible(folder, p)) {
            return wrong(format!("git: could not open directory {folder}"));
        }
        let literal = folder.replace('\\', "\\\\").replace('*', "\\*").replace('?', "\\?").replace('[', "\\[");
        if !excluded.insert(format!("--exclude=/{literal}")) {
            return Err(error);
        }
    }
}

fn files_for(root: &Path, scope: Option<&[String]>) -> Found<Vec<Name>> {
    let listed = listing(root, &["ls-files", "-co", "--exclude-standard", "-z"], None, scope);
    let mut files = match listed {
        Ok(ref answer) if answer.well() => {
            let mut relative = names(answer, "ls-files")?;
            relative.retain(|name| !name.starts_with(".harness/"));
            relative
        }
        Ok(_) | Err(Trouble::Missing(_)) if outside(root)? => {
            walk(root, scope)?.iter().map(|file| from_os(file.strip_prefix(root).unwrap().as_os_str())).collect()
        }
        Ok(answer) => return wrong(format!("git ls-files: {}", from_system(&answer.errors).trim_end())),
        Err(error) => return Err(error),
    };
    files.sort();
    Ok(files)
}

// mmap writes can keep marks. Never reuse hashes after a command or in another check.
type Stamp = (u64, [i64; 4]);
pub(crate) type Hashes = HashMap<Stamp, String>;
pub(crate) struct Inputs<'a> {
    root: &'a Path,
    hashes: Mutex<Hashes>,
}

fn stamp(meta: &Metadata) -> Stamp {
    (meta.dev(), mark_of(meta))
}

#[expect(clippy::disallowed_methods, reason = "look::seen erases ENOTDIR and ELOOP, both known non-files in check_inputs")]
pub(crate) fn inspect(place: &Path, relative: &Path) -> Found<Option<Metadata>> {
    match place.metadata() {
        Ok(meta) => Ok(Some(meta)),
        Err(error)
            if [Errno::NOTDIR, Errno::LOOP, Errno::NOENT].iter().any(|e| Some(e.raw_os_error()) == error.raw_os_error()) =>
        {
            Ok(None)
        }
        Err(error) => Err(os_error(&error, relative)),
    }
}

impl<'a> Inputs<'a> {
    pub(crate) fn new(root: &'a Path) -> Self {
        Self::after(root, Hashes::new())
    }

    /// With what the same check read: only a file with other marks is read again.
    pub(crate) fn after(root: &'a Path, hashes: Hashes) -> Self {
        Self { root, hashes: hashes.into() }
    }

    /// The hashes of what was read since `began`. A clock with coarse steps can give a file written just before
    /// the marks of a later write, so those of the last two seconds do not count.
    pub(crate) fn hashes(self, began: SystemTime) -> Hashes {
        let old = began.duration_since(UNIX_EPOCH).map_or(0, |t| t.as_nanos() as i64) - 2_000_000_000;
        let mut hashes = self.hashes.into_inner().unwrap();
        hashes.retain(|(_, [_, _, written, changed]), _| old > *written.max(changed));
        hashes
    }

    fn read_file(
        &self,
        place: &Path,
        relative: &Path,
        meta: &Metadata,
        read: impl FnOnce(&mut File, u64) -> std::io::Result<String>,
    ) -> Found<String> {
        let before = stamp(meta);
        if let Some(hash) = self.hashes.lock().unwrap().get(&before) {
            return Ok(hash.clone());
        }
        let failure = |e| os_error(&e, relative);
        let flags = (OFlags::NONBLOCK | OFlags::NOCTTY).bits() as i32;
        let mut file = OpenOptions::new().read(true).custom_flags(flags).open(place).map_err(failure)?;
        let changed = || Trouble::Late(format!("{} changed while it was being read", relative.display()));
        if stamp(&file.metadata().map_err(failure)?) != before {
            return Err(changed());
        }
        let result = read(&mut file, meta.len());
        if stamp(&file.metadata().map_err(failure)?) != before || inspect(place, relative)?.as_ref().map(stamp) != Some(before) {
            return Err(changed());
        }
        let hash = result.map_err(failure)?;
        self.hashes.lock().unwrap().insert(before, hash.clone());
        Ok(hash)
    }

    fn content(&self, name: &str) -> Found<String> {
        if utf8(name).is_none() {
            return wrong(format!("input name is not UTF-8: {}", quoted(name)));
        }
        let relative = path(name);
        let place = self.root.join(&relative);
        if !name.ends_with('/')
            && let Some(meta) = inspect(&place, &relative)?
        {
            if meta.is_file() {
                return self.read_file(&place, &relative, &meta, |file, n| crate::stream::digest(file, n));
            }
            if meta.file_type().is_fifo() {
                return wrong(format!("{name} is a pipe"));
            }
        }
        // Gitlinks, nested checkouts, devices and other known non-files have Python's absent token.
        Ok("absent".into())
    }
}

pub fn file_digest(place: &Path) -> Found<String> {
    let Some(meta) = inspect(place, place)?.filter(Metadata::is_file) else {
        return wrong(format!("{} is missing or not a regular file", place.display()));
    };
    Inputs::new(place).read_file(place, place, &meta, |file, n| crate::stream::digest(file, n))
}

fn strings(value: &Value) -> Option<Vec<String>> {
    let items = value.list().filter(|v| !v.is_empty())?;
    items.iter().map(|v| v.text().filter(|s| !s.is_empty()).map(String::from)).collect()
}

fn label(check: &Check) -> String {
    str_of(check.get("id").unwrap_or(&Value::Null))
}

pub fn paths_of(check: &Check) -> Found<Option<Vec<String>>> {
    match check.get("paths") {
        None | Some(Value::Null) => Ok(None),
        Some(value) => strings(value)
            .map(Some)
            .ok_or_else(|| Trouble::Other(format!("{}: paths must be a nonempty array of glob strings", label(check)))),
    }
}

pub fn stages_of(check: &Check) -> Found<Vec<String>> {
    let Some(when) = check.get("when") else { return Ok(vec!["delivery".into()]) };
    strings(when)
        .filter(|items| items.iter().all(|s| STAGES.contains(&s.as_str())))
        .ok_or_else(|| Trouble::Other(format!("{}: when must be a nonempty array of {}", label(check), STAGES.join(", "))))
}

// fnmatchcase: a leading ] is a member, ! negates, and an unclosed [ is literal.
fn atom(pattern: &[char], letter: char) -> Option<usize> {
    let first = *pattern.first()?;
    if first == '[' {
        let negated = pattern.get(1) == Some(&'!');
        let start = 1 + usize::from(negated);
        let search = start + usize::from(pattern.get(start) == Some(&']'));
        if let Some(end) = pattern[search..].iter().position(|&c| c == ']').map(|n| n + search) {
            let mut members = &pattern[start..end];
            let mut found = false;
            while let Some((&c, rest)) = members.split_first() {
                if let ['-', last, more @ ..] = rest {
                    found |= (c..=*last).contains(&letter);
                    members = more;
                } else {
                    found |= c == letter;
                    members = rest;
                }
            }
            return (found != negated).then_some(end + 1);
        }
    }
    (first == '?' || first == letter).then_some(1)
}

// Only the most recent star needs backtracking. Both * and ? consume separators too.
fn glob(name: &str, pattern: &str, prefix: bool) -> bool {
    let pattern: Vec<_> = pattern.chars().collect();
    let mut rest = pattern.as_slice();
    let mut text = name.chars();
    let mut star = None;
    while !text.as_str().is_empty() {
        if let ['*', more @ ..] = rest {
            rest = more;
            star = Some((rest, text.clone()));
        } else if let Some(length) = atom(rest, text.next().unwrap()) {
            rest = &rest[length..];
        } else if let Some((again, start)) = &mut star {
            start.next();
            text = start.clone();
            rest = again;
        } else {
            return false;
        }
    }
    prefix || rest.iter().all(|&c| c == '*')
}

pub fn matches(relative: &str, patterns: &[String]) -> bool {
    patterns.iter().any(|p| glob(relative, p, false) || p.strip_prefix("**/").is_some_and(|short| glob(relative, short, false)))
}

fn possible(folder: &str, patterns: &[String]) -> bool {
    patterns.iter().any(|p| glob(folder, p, true) || p.strip_prefix("**/").is_some_and(|s| glob(folder, s, true)))
}

pub(crate) type Snapshot = Vec<(Name, String)>;

impl Inputs<'_> {
    fn contents(&self, patterns: &[String], files: &[Name]) -> Found<Snapshot> {
        crate::collect_inputs(files, |part| {
            part.iter().filter(|name| matches(name, patterns)).map(|name| Ok((name.clone(), self.content(name)?))).collect()
        })
    }
}

fn key(check: &Check, entries: &Snapshot) -> Found<String> {
    let Some(command) = check.get("command") else { return wrong("missing command") };
    let mut bytes = command.to_json().into_bytes();
    for (name, digest) in entries {
        let Some(name) = utf8(name) else { return wrong(format!("input name is not UTF-8: {name:?}")) };
        bytes.push(0);
        bytes.extend(name.as_bytes());
        bytes.push(0);
        bytes.extend(digest.as_bytes());
    }
    Ok(sha256(&bytes))
}

pub fn input_digest(root: &Path, check: &Check, files: &[Name]) -> Found<Option<String>> {
    Inputs::new(root).digest(check, Some(files))
}

impl Inputs<'_> {
    /// Re-list to include new untracked files.
    pub(crate) fn snapshot(&self, check: &Check) -> Found<Snapshot> {
        let Some(patterns) = paths_of(check)? else { return Ok(Vec::new()) };
        self.contents(&patterns, &files_for(self.root, Some(&patterns))?)
    }
}

pub(crate) fn changed(before: &Snapshot, after: &Snapshot) -> Option<String> {
    for index in 0..before.len().max(after.len()) {
        if before.get(index) != after.get(index) {
            let name = before.get(index).into_iter().chain(after.get(index)).map(|file| file.0.as_str()).min().unwrap();
            return Some(name.to_string());
        }
    }
    None
}

fn differing(root: &Path, commit: &str, patterns: &[String]) -> Found<Option<BTreeSet<String>>> {
    let tracked = git_list(Env::Keep, root, &["diff", "--name-only", "-z", "--no-renames", commit, "--"], LIMIT)?;
    let others = listing(root, &["ls-files", "--others", "--exclude-standard", "-z"], LIMIT, Some(patterns))?;
    if !tracked.well() || !others.well() {
        return Ok(None); // No baseline can be used or saved. The selector must cover the whole workspace.
    }
    Ok(Some(names(&tracked, "diff")?.into_iter().chain(names(&others, "ls-files")?).collect()))
}

pub fn base_of(root: &Path, check: &Check) -> Found<Option<Value>> {
    Inputs::new(root).base_of(check)
}

pub fn changed_since(root: &Path, check: &Check, base: Option<&Value>) -> Found<Option<Vec<Name>>> {
    Inputs::new(root).changed_since(check, base)
}

pub(crate) fn hash(text: &str) -> bool {
    text.len() == 64 && is_object_id(text)
}

impl Inputs<'_> {
    pub(crate) fn base_of(&self, check: &Check) -> Found<Option<Value>> {
        let head = git_as(Env::Keep, self.root, &["rev-parse", "--verify", "-q", "HEAD^{commit}"], None, LIMIT)?;
        if !head.well() {
            return Ok(None);
        }
        let text = head.text();
        let commit = text.trim();
        if !is_object_id(commit) || !text.ends_with('\n') {
            return wrong("git rev-parse: incomplete commit of HEAD");
        }
        let patterns = paths_of(check)?.unwrap_or_else(|| vec!["*".into()]);
        let Some(dirty) = differing(self.root, "HEAD", &patterns)? else { return Ok(None) };
        let mut changes = Vec::new();
        for name in dirty.into_iter().filter(|name| matches(name, &patterns)) {
            let hash = self.content(&name)?;
            changes.push((name, Value::Text(hash)));
        }
        let Some(command) = check.get("command") else { return wrong("missing command") };
        Ok(Some(Value::Dict(vec![
            ("commit".into(), Value::Text(commit.into())),
            ("command".into(), command.clone()),
            ("dirty".into(), Value::Dict(changes)),
        ])))
    }

    /// A selection made from one tree must not grant a pass to another, even for an unscoped check.
    pub(crate) fn confirm_base(&self, check: &Check, before: Option<&Value>) -> Found<Option<String>> {
        let after = self.base_of(check)?;
        if before == after.as_ref() {
            return Ok(None);
        }
        fn entries(base: Option<&Value>) -> &[(String, Value)] {
            base.and_then(|b| b.get("dirty")).and_then(Value::dict).unwrap_or_default()
        }
        let old = entries(before);
        let new = entries(after.as_ref());
        let index = old.iter().zip(new).take_while(|(a, b)| a == b).count();
        let name = old.get(index).into_iter().chain(new.get(index)).map(|(name, _)| name.as_str()).min().unwrap_or("HEAD");
        Ok(Some(name.to_string()))
    }

    pub(crate) fn changed_since(&self, check: &Check, base: Option<&Value>) -> Found<Option<Vec<Name>>> {
        let Some(base) = base.filter(|b| crate::cache::valid_base(b) && b.get("command") == check.get("command")) else {
            return Ok(None);
        };
        let commit = base.get("commit").and_then(Value::text).unwrap();
        if !git_as(Env::Keep, self.root, &["cat-file", "-e", &format!("{commit}^{{commit}}")], None, LIMIT)?.well() {
            return Ok(None);
        }
        let patterns = paths_of(check)?.unwrap_or_else(|| vec!["*".into()]);
        let Some(current) = differing(self.root, commit, &patterns)? else { return Ok(None) };
        let mut dirty: BTreeMap<_, _> =
            base.get("dirty").and_then(Value::dict).unwrap().iter().map(|(k, v)| (k, v.text())).collect();
        let mut changed = Vec::new();
        for name in current {
            if matches(&name, &patterns) && dirty.remove(&name).flatten() != Some(&self.content(&name)?) {
                changed.push(name);
            }
        }
        changed.extend(dirty.into_keys().filter(|name| matches(name, &patterns)).cloned());
        changed.sort();
        Ok(Some(changed))
    }

    pub(crate) fn verified(&self, check: &Check, expected: &str) -> Found<Snapshot> {
        let now = self.snapshot(check)?;
        if paths_of(check)?.is_none() || key(check, &now)? != expected {
            let paths = check.get("paths").unwrap_or(&Value::Null).to_json();
            return wrong(format!("{}: inputs matching {paths} changed before the check", label(check)));
        }
        Ok(now)
    }

    pub(crate) fn digest(&self, check: &Check, files: Option<&[Name]>) -> Found<Option<String>> {
        let Some(patterns) = paths_of(check)? else { return Ok(None) };
        if check.get("cache") == Some(&Value::Bool(false)) {
            return Ok(None);
        }
        let listed;
        let files = match files {
            Some(files) => files,
            None => {
                listed = files_for(self.root, Some(&patterns))?;
                &listed
            }
        };
        key(check, &self.contents(&patterns, files)?).map(Some)
    }
}

#[cfg(test)]
#[path = "../tests/unit/inputs.rs"]
mod tests;
