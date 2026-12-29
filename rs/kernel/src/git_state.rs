//! `git_state.py`: what the records ask Git, and what the worktrees of a repository share.
//!
//! Its Git is that of the Python, for the project of the person: with its filters and its settings. Without them, a repository with
//! Git LFS would have changes that nobody made. `base::git` is for one that nobody has to trust.
use std::collections::HashSet;
use std::io::BufRead;
use std::os::unix::process::ExitStatusExt;
use std::path::{Component, Path, PathBuf};
use std::process::Command;

use base::digest::sha256;
use base::error::{Found, Trouble, wrong};
use base::files::real;
use base::json::Value;
use base::text::{from_os, from_system, path, quoted};

use crate::candidate::tree_entry;
use crate::events::Kind;
pub use crate::git_run::{Ended, Env, git, git_as, git_list};

use crate::git_run::failed;
use crate::look;
use crate::python::{named, os_error};

/// `verify` leaves it in the tree where it checks a commit.
pub const VERIFICATION_MARK: &str = ".harness/verification-tree";
/// What Git gives a hook, which would take a command to another repository.
pub const GIT_LOCATION: [&str; 9] = [
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_COMMON_DIR",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_PREFIX",
    "GIT_NAMESPACE",
    "GIT_QUARANTINE_PATH",
];

pub fn is_object_id(said: &str) -> bool {
    matches!(said.len(), 40 | 64) && said.bytes().all(|byte| matches!(byte, b'0'..=b'9' | b'a'..=b'f'))
}

/// `MOMENT`: seconds since 1970, in UTC, as `2026-12-28T09:30:00Z`.
pub fn moment(at: i64) -> String {
    let (day, second) = (at.div_euclid(86_400) + 719_468, at.rem_euclid(86_400));
    // The days of a date, by the algorithm of Howard Hinnant: its year begins in March.
    let (age, of_age) = (day.div_euclid(146_097), day.rem_euclid(146_097));
    let year = (of_age - of_age / 1460 + of_age / 36_524 - of_age / 146_096) / 365;
    let of_year = of_age - (365 * year + year / 4 - year / 100);
    let month = (5 * of_year + 2) / 153;
    let date = of_year - (153 * month + 2) / 5 + 1;
    let month = if month < 10 { month + 3 } else { month - 9 };
    let year = year + age * 400 + i64::from(month <= 2);
    format!("{year:04}-{month:02}-{date:02}T{:02}:{:02}:{:02}Z", second / 3600, second / 60 % 60, second % 60)
}

pub(crate) fn top(root: &Path) -> Found<PathBuf> {
    let said = git(root, &["rev-parse", "--show-toplevel"], None)?;
    if !said.well() {
        return wrong("workflow revision checks require a Git repository");
    }
    let top = said.text();
    Ok(resolve(&path(top.strip_suffix('\n').unwrap_or(&top))))
}

pub fn require_repository(root: &Path) -> Found<()> {
    if top(root)? != resolve(root) {
        return wrong("workflow root is not the top level of its Git repository");
    }
    Ok(())
}

/// A clone with `--depth` lacks commits, and Git does not say it.
fn whole_history(root: &Path) -> Found<()> {
    let said = git(root, &["rev-parse", "--is-shallow-repository"], None)?;
    if said.out != b"false\n" {
        return wrong(format!("{} has only a part of its history: git fetch --unshallow", named(root)));
    }
    Ok(())
}

/// Before a command: the history as it was made. In Git 2.39 this setting of a project wins over `--no-replace-objects`.
pub const MADE: [&str; 2] = ["-c", "core.useReplaceRefs=false"];

/// A commit that is not here is an error and no answer. The Python says that it is none.
pub fn is_ancestor(root: &Path, ancestor: &str, descendant: &str) -> Found<bool> {
    let ask = |args: &[&str]| git(root, &[&MADE[..], args, &[ancestor, descendant]].concat(), None);
    let mut ended = ask(&["merge-base", "--is-ancestor"])?;
    if ended.code == 1 && !ended.errors.is_empty() {
        // An older Git says no too if it cannot read a parent.
        ended.code = ask(&["rev-list", "--quiet"])?.code.max(1);
    }
    match ended.code {
        0 => Ok(true),
        1 => whole_history(root).map(|()| false),
        _ => failed(&format!("cannot know if {ancestor} is an ancestor of {descendant}"), &ended),
    }
}

/// Whether HEAD has a commit, and an error if its history is cut. For a new repository Git ends as for an object or a reference that it cannot read.
pub(crate) fn has_commit(root: &Path) -> Found<bool> {
    if git(root, &["rev-parse", "--verify", "-q", "HEAD^{commit}"], None)?.well() {
        return whole_history(root).map(|()| true);
    }
    let branch = git(root, &["symbolic-ref", "-q", "HEAD"], None)?;
    if branch.well() {
        let there = git(root, &["for-each-ref", "--format=%(refname)", branch.text().trim_end_matches('\n')], None)?;
        if there.well() && there.out.is_empty() && there.errors.is_empty() {
            return Ok(false);
        }
    }
    wrong(format!("cannot read the commit of HEAD in {}", named(root)))
}

/// Whether nothing above is a repository. Git ends alike for one that it may not use.
pub(crate) fn outside(root: &Path) -> Found<bool> {
    for folder in resolve(root).ancestors() {
        if look::entry(&folder.join(".git"))?.is_some() {
            return Ok(false);
        }
    }
    Ok(true)
}

/// The settings of some repositories that run a program or bring other settings, each as `name\nvalue`.
pub fn runs(roots: &[&Path]) -> Found<Vec<String>> {
    let mut seen = HashSet::new();
    let mut settings = Vec::new();
    for &root in roots {
        if !seen.insert(root) {
            continue;
        }
        let list = git(root, &["config", "--list", "-z"], None)?;
        // Git can leave out a file that it may not read, and end well.
        if !list.well() || !list.errors.is_empty() {
            return failed("cannot read the settings of Git", &list);
        }
        for record in list.text().split('\0') {
            let (key, value) = record.split_once('\n').unwrap_or((record, ""));
            if base::git::runs_program(key, value) {
                settings.push(record.to_owned());
            }
        }
    }
    Ok(settings)
}

fn resolve(folder: &Path) -> PathBuf {
    path(&real(&from_os(folder.as_os_str())))
}

/// The Git folder that every worktree shares; None without a repository. One that Git cannot use is an error.
pub fn common_folder(root: &Path) -> Found<Option<PathBuf>> {
    let ended = git(root, &["rev-parse", "--git-common-dir"], None)?;
    let said = ended.text();
    let folder = said.strip_suffix('\n').unwrap_or(&said);
    if ended.well() && !folder.is_empty() {
        return Ok(Some(resolve(&root.join(path(folder)))));
    }
    if outside(root)? { Ok(None) } else { failed("cannot know the repository", &ended) }
}

/// The top of a worktree, the folder that all of them share and its own one, each as `resolve` gives it.
pub(crate) fn places(root: &Path) -> Found<[PathBuf; 3]> {
    let ended = git(root, &["rev-parse", "--show-toplevel", "--git-common-dir", "--absolute-git-dir"], None)?;
    let said = ended.text();
    // With another line, one of the names has it, and nobody knows which. One by one, each is whole.
    if let ([top, common, own, ""], true) = (said.split('\n').collect::<Vec<_>>().as_slice(), ended.well())
        && !common.is_empty()
    {
        return Ok([resolve(&path(top)), resolve(&root.join(path(common))), resolve(&path(own))]);
    }
    let (top, common) = (top(root)?, common_folder(root)?.unwrap_or_default());
    let ended = git(root, &["rev-parse", "--absolute-git-dir"], None)?;
    let said = ended.text();
    match said.strip_suffix('\n').filter(|_| ended.well()) {
        Some(own) => Ok([top, common, resolve(&path(own))]),
        None => failed("cannot know the repository", &ended),
    }
}

/// Whether `top` is a worktree of the repository of `common`, by what the repository says and not only by the `.git` that is there.
/// `folder`: the Git folder of its own.
pub(crate) fn kept(top: &Path, common: &Path, folder: &Path) -> Found<bool> {
    if folder == common {
        return Ok(repository(top, Some(common))? == top);
    }
    let Some(back) = look::read(&folder.join("gitdir"), 1 << 16)? else { return Ok(false) };
    let back = from_system(&back);
    let back = folder.join(path(back.strip_suffix('\n').unwrap_or(&back)));
    Ok(folder.parent() == Some(&common.join("worktrees")) && back.parent().is_some_and(|back| resolve(back) == top))
}

/// The main worktree of a repository. With `common`, `root` is not looked at.
pub fn repository(root: &Path, common: Option<&Path>) -> Found<PathBuf> {
    let folder = match common {
        Some(common) => common.to_owned(),
        None => common_folder(root)?.unwrap_or_else(|| resolve(root).join(".git")),
    };
    if folder.file_name().is_some_and(|s| s == ".git") {
        let parent = folder.parent().unwrap_or(root);
        Ok(if parent.as_os_str().is_empty() { PathBuf::from(".") } else { parent.to_owned() })
    } else {
        Ok(folder)
    }
}

// Unlike passing a name to Git, Python's str.encode() rejects surrogateescaped bytes.
fn encoded(bytes: &[u8]) -> Found<&[u8]> {
    if let Err(error) = std::str::from_utf8(bytes) {
        let at = error.valid_up_to();
        let position = String::from_utf8_lossy(&bytes[..at]).chars().count();
        let count =
            bytes[at..].utf8_chunks().take_while(|part| part.valid().is_empty()).map(|part| part.invalid().len()).sum::<usize>();
        let which = if count == 1 {
            format!("character '\\udc{:02x}' in position {position}", bytes[at])
        } else {
            format!("characters in position {position}-{}", position + count - 1)
        };
        return wrong(format!("'utf-8' codec can't encode {which}: surrogates not allowed"));
    }
    Ok(bytes)
}

/// Where its commits are verified, unless `HARNESS_VERIFY_DIR` says another place.
pub fn verification_place(root: &Path, common: Option<&Path>) -> Found<PathBuf> {
    let cache = std::env::var_os("XDG_CACHE_HOME").filter(|s| !s.is_empty()).map(PathBuf::from);
    let Some(cache) = cache.or_else(|| Some(std::env::home_dir().filter(|s| !s.as_os_str().is_empty())?.join(".cache"))) else {
        return wrong("Could not determine home directory.");
    };
    let identity = repository(root, common)?;
    let digest = sha256(encoded(identity.as_os_str().as_encoded_bytes())?);
    let name = identity.file_name().unwrap_or_default().to_string_lossy();
    // As `Path` of Python writes it, for it is compared with what the Python kept.
    let cache: PathBuf = cache.components().filter(|part| *part != Component::CurDir).collect();
    Ok(cache.join("harness-verify").join(format!("{name}-{}", &digest[..10])))
}

pub fn in_verification_tree(root: &Path) -> Found<bool> {
    Ok(look::seen(&root.join(VERIFICATION_MARK))?.is_some_and(|mark| mark.is_file()))
}

/// When a process of this computer began, as a `moment`; None when there is none. An error when `ps` does not answer.
pub fn process_start(pid: i64) -> Found<Option<String>> {
    let said = Command::new("ps")
        .args(["-o", "lstart=", "-p", &pid.to_string()])
        .env("LC_ALL", "C")
        .env("TZ", "UTC0")
        .output()
        .map_err(|error| os_error(&error, Path::new("ps")))?;
    if let Some(signal) = said.status.signal() {
        return wrong(format!("ps was killed by signal {signal}"));
    }
    let text = from_system(&said.stdout);
    if text.trim().is_empty() {
        let why = from_system(&said.stderr);
        return if why.is_empty() { Ok(None) } else { wrong(format!("ps cannot look at the process {pid}: {}", why.trim())) };
    }
    start_time(&text)
        .map_or_else(|| wrong(format!("ps gives no time for the process {pid}: {}", quoted(text.trim()))), |at| Ok(Some(at)))
}

fn start_time(text: &str) -> Option<String> {
    let parts: Vec<_> = text.split_whitespace().collect();
    let [_, month, day, time, year] = parts.as_slice() else { return None };
    let months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    let month = months.iter().position(|one| one == month)? + 1;
    let said = format!("{year}-{month:02}-{day:0>2}T{time}Z");
    Kind::Moment.holds(&Value::Text(said.clone())).then_some(said)
}

pub fn head(root: &Path) -> Found<String> {
    require_repository(root)?;
    let result = git(root, &["rev-parse", "--verify", "HEAD^{commit}"], None)?;
    if !result.well() {
        return wrong("candidate revision unavailable: repository has no commits");
    }
    Ok(result.text().trim().to_owned())
}

pub fn path_history(root: &Path, relative: &str) -> Found<Vec<String>> {
    require_repository(root)?;
    if !has_commit(root)? {
        return Ok(Vec::new());
    }
    let result = git(root, &["log", "--format=%H", "--no-renames", "HEAD", "--", relative], None)?;
    if !result.well() {
        return wrong(format!("cannot read history of {relative}"));
    }
    Ok(result.text().split_whitespace().map(str::to_owned).collect())
}

/// Each of them with the bytes of the path; one that deleted it is left out.
pub fn historical_versions(root: &Path, relative: &str) -> Found<Vec<(String, Vec<u8>)>> {
    let commits = path_history(root, relative)?;
    if commits.is_empty() {
        return Ok(Vec::new());
    }
    let mut input = Vec::new();
    let file = path(relative);
    for commit in &commits {
        input.extend(commit.as_bytes());
        input.push(b':');
        input.extend(file.as_os_str().as_encoded_bytes());
        input.push(b'\n');
    }
    let result = git(root, &["cat-file", "--batch"], Some(encoded(&input)?))?;
    if !result.well() {
        return wrong(format!("cannot read history of {relative}"));
    }
    let cut = || Trouble::Other(format!("cannot read history of {relative}: the answer of Git is cut"));
    let mut data = result.out.as_slice();
    let mut versions = Vec::new();
    for commit in commits {
        let mut header = Vec::new();
        data.read_until(b'\n', &mut header)?;
        let fields: Vec<_> = header.split(u8::is_ascii_whitespace).filter(|s| !s.is_empty()).collect();
        match fields.as_slice() {
            [_, kind, size] if *kind == b"blob" || !header.ends_with(b" missing\n") => {
                // A missing "a blob" is also three fields. Python tries int(b'missing').
                let Some(n) = std::str::from_utf8(size).ok().and_then(|s| s.parse::<usize>().ok()) else {
                    return wrong(format!("invalid literal for int() with base 10: b{}", quoted(&from_system(size))));
                };
                let (said, rest) = data.split_at_checked(n).ok_or_else(cut)?;
                data = rest.strip_prefix(b"\n").ok_or_else(cut)?;
                // The path can have been a folder.
                if *kind == b"blob" {
                    versions.push((commit, said.to_vec()));
                }
            }
            // So is one that the commit has, and this clone does not.
            _ if header.ends_with(b" missing\n") => {
                if tree_entry(root, &commit, relative)?.is_some_and(|entry| entry.kind != "commit") {
                    return wrong(format!("cannot read {relative} at {commit}: its object is not here"));
                }
            }
            _ => return Err(cut()),
        }
    }
    Ok(versions)
}

#[cfg(test)]
#[path = "../tests/unit/git_state.rs"]
mod tests;
