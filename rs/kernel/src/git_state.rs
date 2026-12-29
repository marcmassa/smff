//! `git_state.py`: what the records ask Git, and what the worktrees of a repository share.
//!
//! `git` is that of the Python, for the project of the person: with its filters and its settings, and without a limit. Without
//! the filters, a repository with Git LFS would have changes that nobody made. `base::git` is for one that nobody has to trust.
use std::collections::HashSet;
use std::io::{BufRead, Write};
use std::os::unix::process::ExitStatusExt;
use std::path::{Component, Path, PathBuf};
use std::process::{Command, Stdio};
use std::thread;

use base::digest::sha256;
use base::error::{Found, wrong};
use base::files::real;
use base::text::{from_os, from_system, path};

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

/// How a command ended.
#[derive(Clone, Debug, PartialEq)]
pub struct Ended {
    /// As `returncode`: below zero, the signal that ended it.
    pub code: i32,
    pub out: Vec<u8>,
    pub errors: Vec<u8>,
}

impl Ended {
    pub fn well(&self) -> bool {
        self.code == 0
    }

    /// The output as a text, with the bytes that are none kept as `base::text` does.
    pub fn text(&self) -> String {
        from_system(&self.out)
    }
}

/// `_git`: an error only if Git cannot be run.
pub fn git(root: &Path, args: &[&str], input: Option<&[u8]>) -> Found<Ended> {
    if root.as_os_str().as_encoded_bytes().contains(&0) || args.iter().any(|arg| arg.contains('\0')) {
        return wrong("embedded null byte");
    }
    let mut command = Command::new("git");
    command.args(["--literal-pathspecs", "-C"]).arg(root).args(args.iter().map(|arg| path(arg)));
    for (name, _) in std::env::vars_os().filter(|(name, _)| name.as_encoded_bytes().starts_with(b"GIT_")) {
        command.env_remove(name);
    }
    command.stdin(if input.is_some() { Stdio::piped() } else { Stdio::inherit() });
    let broken = |error: std::io::Error| crate::python::os_error(&error, Path::new("git"));
    let mut child = command.stdout(Stdio::piped()).stderr(Stdio::piped()).spawn().map_err(broken)?;
    let ended = thread::scope(|scope| {
        if let (Some(mut pipe), Some(said)) = (child.stdin.take(), input) {
            // One that ends without reading it all has said why.
            scope.spawn(move || pipe.write_all(said));
        }
        child.wait_with_output()
    });
    let ended = ended.map_err(broken)?;
    let code = ended.status.code().unwrap_or_else(|| -ended.status.signal().unwrap_or(0));
    Ok(Ended { code, out: ended.stdout, errors: ended.stderr })
}

/// `OBJECT_ID`: the whole name of an object.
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

/// Refuses a folder that is only inside another repository.
pub fn require_repository(root: &Path) -> Found<()> {
    let said = git(root, &["rev-parse", "--show-toplevel"], None)?;
    if !said.well() {
        return wrong("workflow revision checks require a Git repository");
    }
    let top = said.text();
    if real(top.strip_suffix('\n').unwrap_or(&top)) != real(&from_os(root.as_os_str())) {
        return wrong("workflow root is not the top level of its Git repository");
    }
    Ok(())
}

pub fn is_ancestor(root: &Path, ancestor: &str, descendant: &str) -> Found<bool> {
    Ok(git(root, &["merge-base", "--is-ancestor", ancestor, descendant], None)?.well())
}

/// The settings of some repositories that run a program or bring other settings, each as `name\nvalue`.
pub fn runs(roots: &[&Path]) -> Found<Vec<String>> {
    let mut seen = HashSet::new();
    let mut settings = Vec::new();
    for &root in roots {
        if !seen.insert(root) {
            continue;
        }
        let list = git(root, &["config", "--list", "-z"], None)?.text();
        for record in list.split('\0') {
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

/// The Git folder that every worktree shares; None without Git.
pub fn common_folder(root: &Path) -> Found<Option<PathBuf>> {
    let said = git(root, &["rev-parse", "--git-common-dir"], None)?.text();
    let folder = said.strip_suffix('\n').unwrap_or(&said);
    Ok((!folder.is_empty()).then(|| resolve(&root.join(path(folder)))))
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
    let cache = std::env::var_os("XDG_CACHE_HOME")
        .filter(|s| !s.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| std::env::home_dir().unwrap_or_default().join(".cache"));
    let identity = repository(root, common)?;
    let digest = sha256(encoded(identity.as_os_str().as_encoded_bytes())?);
    let name = identity.file_name().unwrap_or_default().to_string_lossy();
    // As `Path` of Python writes it, for it is compared with what the Python kept.
    let cache: PathBuf = cache.components().filter(|part| *part != Component::CurDir).collect();
    Ok(cache.join("harness-verify").join(format!("{name}-{}", &digest[..10])))
}

pub fn in_verification_tree(root: &Path) -> bool {
    root.join(VERIFICATION_MARK).is_file()
}

/// When a process of this computer began, as a `moment`; None when there is none.
pub fn process_start(pid: i64) -> Option<String> {
    let said = Command::new("ps")
        .args(["-o", "lstart=", "-p", &pid.to_string()])
        .env("LC_ALL", "C")
        .env("TZ", "UTC0")
        .stderr(Stdio::null())
        .output()
        .ok()?;
    start_time(std::str::from_utf8(&said.stdout).ok()?)
}

fn start_time(text: &str) -> Option<String> {
    let parts: Vec<_> = text.split_whitespace().collect();
    let [weekday, month, day, time, year] = parts.as_slice() else { return None };
    if !["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].iter().any(|w| w.eq_ignore_ascii_case(weekday)) {
        return None;
    }
    let months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    let month = months.iter().position(|m| m.eq_ignore_ascii_case(month))? + 1;
    if year.len() != 4 {
        return None;
    }
    let year = year.parse::<u32>().ok()?;
    let leap = year.is_multiple_of(4) && (!year.is_multiple_of(100) || year.is_multiple_of(400));
    let last = [31, 28 + u32::from(leap), 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1];
    let day = day.parse::<u32>().ok()?;
    let clock = time.split(':').map(str::parse::<u32>).collect::<Result<Vec<_>, _>>().ok()?;
    let [h, m, s] = clock.as_slice() else { return None };
    if year == 0 || !(1..=last).contains(&day) || *h > 23 || *m > 59 || *s > 59 {
        return None;
    }
    Some(format!("{year:04}-{month:02}-{day:02}T{h:02}:{m:02}:{s:02}Z"))
}

pub fn head(root: &Path) -> Found<String> {
    require_repository(root)?;
    let result = git(root, &["rev-parse", "--verify", "HEAD^{commit}"], None)?;
    if !result.well() {
        return wrong("candidate revision unavailable: repository has no commits");
    }
    Ok(result.text().trim().to_owned())
}

/// The commits of HEAD that touched a path, the newest first; none without a commit.
pub fn path_history(root: &Path, relative: &str) -> Found<Vec<String>> {
    require_repository(root)?;
    if !git(root, &["rev-parse", "--verify", "-q", "HEAD^{commit}"], None)?.well() {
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
    let mut data = result.out.as_slice();
    let mut versions = Vec::new();
    for commit in commits {
        let mut header = Vec::new();
        data.read_until(b'\n', &mut header)?;
        let fields: Vec<_> = header.split(u8::is_ascii_whitespace).filter(|s| !s.is_empty()).collect();
        if let [_, b"blob", size] = fields.as_slice() {
            // A missing "a blob" is also three fields. Python tries int(b'missing').
            let Some(n) = std::str::from_utf8(size).ok().and_then(|s| s.parse::<usize>().ok()) else {
                return wrong(format!("invalid literal for int() with base 10: b{}", base::text::quoted(&from_system(size))));
            };
            let (blob, rest) = data.split_at(n.min(data.len()));
            versions.push((commit, blob.to_vec()));
            data = rest.strip_prefix(b"\n").unwrap_or(rest);
        }
    }
    Ok(versions)
}

#[cfg(test)]
#[path = "../tests/unit/git_state.rs"]
mod tests;
