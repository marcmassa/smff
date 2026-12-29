//! Reads the files of a project, and changes none.
//!
//! A project is not trusted: a file has a limit, neither a pipe nor a link that leaves the project is opened, and a text is
//! cut so that no line takes long to look at.
use std::collections::BTreeMap;
use std::fs::{self, File, Metadata};
use std::io::Read;
use std::path::{Component, Path, PathBuf};

use crate::error::{Found, words, wrong};
use crate::json::{Value, parse_bytes};
use crate::text::{from_os, path, word_of};

/// Bytes of a JSON file.
pub const LIST: u64 = 8_000_000;
/// What a list or a folder can hold.
pub const ENTRIES: usize = 5000;
const LINKS: usize = 40;
pub const MANIFEST: &str = ".agents/agentic.json";

/// `os.path.join`.
pub fn join(folder: &str, name: &str) -> String {
    if Path::new(name).is_absolute() {
        return name.into();
    }
    if folder.is_empty() || folder.ends_with('/') { format!("{folder}{name}") } else { format!("{folder}/{name}") }
}

/// A relative name without ambiguous components, separators or a NUL.
pub fn plain_path(relative: &str) -> bool {
    !relative.contains(['\\', '\0']) && relative.split('/').all(|part| !matches!(part, "" | "." | ".."))
}

/// Reject links, non-files and unreadable components. An absent path can be
/// created. This is a preflight check, not a lock against parent replacement.
pub fn blocked(root: &str, relative: &str) -> bool {
    if !plain_path(relative) {
        return true;
    }
    let mut here = path(root);
    let mut parts = relative.split('/').peekable();
    while let Some(part) = parts.next() {
        here.push(path(part));
        match here.symlink_metadata() {
            Ok(meta) if parts.peek().is_some() && meta.is_dir() => (),
            Ok(meta) => return parts.peek().is_some() || !meta.is_file(),
            Err(e) => return e.kind() != std::io::ErrorKind::NotFound,
        }
    }
    false
}

/// Where a path leads, through each of its links; what is not there stays as it is named.
pub fn real(place: &str) -> String {
    resolve(place).0
}

// Best effort for display. Containment checks require complete resolution.
fn resolve(place: &str) -> (String, bool) {
    let mut found = PathBuf::new();
    let named = path(place);
    let named = if named.is_absolute() { named } else { std::env::current_dir().unwrap_or_default().join(named) };
    let mut left: Vec<PathBuf> = parts(&named);
    let mut links = 0;
    let mut complete = true;
    while let Some(part) = left.pop() {
        match part.components().next() {
            Some(Component::ParentDir) => {
                found.pop();
            }
            Some(Component::Normal(name)) => {
                let next = found.join(name);
                match fs::read_link(&next) {
                    Ok(to) if links < LINKS => {
                        links += 1;
                        left.extend(parts(&to));
                    }
                    Ok(_) => {
                        complete = false;
                        found = next;
                    }
                    Err(error) => {
                        if !matches!(
                            error.kind(),
                            std::io::ErrorKind::InvalidInput | std::io::ErrorKind::NotFound | std::io::ErrorKind::NotADirectory
                        ) {
                            complete = false;
                        }
                        found = next;
                    }
                }
            }
            Some(Component::CurDir) | None => {}
            Some(_) => found.push(part),
        }
    }
    (from_os(found.as_os_str()), complete)
}

/// The parts of a path, the last one first.
fn parts(of: &Path) -> Vec<PathBuf> {
    of.components().rev().map(|part| PathBuf::from(part.as_os_str())).collect()
}

/// Where a path leads, in one of the folders of the project; an error when a link takes it out of them.
pub fn inside(place: &str, folders: &[String]) -> Found<String> {
    if folders.iter().any(|root| !Path::new(root).is_absolute()) {
        return wrong("expected absolute project folders");
    }
    let (real, complete) = resolve(place);
    if !complete {
        return wrong("cannot resolve a link safely");
    }
    let within =
        |folder: &String| real.strip_prefix(folder.as_str()).is_some_and(|rest| rest.is_empty() || rest.starts_with('/'));
    if folders.iter().any(within) { Ok(real) } else { wrong("it is a link that leaves the project") }
}

// inside returns an absolute, resolved name. Pin each directory while opening
// its successor so replacing a parent with a link cannot redirect this read.
fn walk(name: &Path) -> std::io::Result<File> {
    use rustix::fs::{Mode, OFlags, open, openat};
    let flags = OFlags::NOFOLLOW | OFlags::CLOEXEC;
    let read = flags | OFlags::RDONLY | OFlags::NONBLOCK;
    let parent = flags | OFlags::DIRECTORY;
    #[cfg(target_os = "linux")]
    let parent = parent | OFlags::PATH;
    // Darwin sys/fcntl.h defines O_SEARCH as O_EXEC | O_DIRECTORY.
    // rustix 1.1.7 passes these bits through but has no named O_SEARCH.
    #[cfg(target_os = "macos")]
    let parent = parent | OFlags::from_bits_retain(0x4000_0000);
    let mut parts = name.strip_prefix("/").map_err(std::io::Error::other)?.iter().peekable();
    let mut fd = open("/", if parts.peek().is_some() { parent } else { read }, Mode::empty())?;
    while let Some(part) = parts.next() {
        let how = if parts.peek().is_some() { parent } else { read };
        fd = openat(&fd, part, how, Mode::empty())?;
    }
    Ok(fd.into())
}

/// A regular file, to read it. Neither a pipe nor a device is waited for.
pub fn open(place: &str, folders: &[String]) -> Found<File> {
    let name = path(&inside(place, folders)?);
    let opened = walk(&name)?;
    if opened.metadata()?.is_file() { Ok(opened) } else { wrong("it is not a file") }
}

/// `{:g}` of so many bytes in MB.
fn megabytes(bytes: u64) -> String {
    format!("{:.6}", bytes as f64 / 1e6).trim_end_matches('0').trim_end_matches('.').into()
}

pub fn read_bytes(place: &str, limit: u64, folders: &[String]) -> Found<Vec<u8>> {
    let mut said = Vec::new();
    open(place, folders)?.take(limit + 1).read_to_end(&mut said)?;
    if said.len() as u64 > limit { wrong(format!("it is larger than {} MB", megabytes(limit))) } else { Ok(said) }
}

pub fn load(place: &str, folders: &[String]) -> Found<Value> {
    match parse_bytes(&read_bytes(place, LIST, folders)?) {
        Some(found) => Ok(found),
        None => wrong("it is not valid JSON"),
    }
}

/// The names in a folder of a worktree, each one with its path.
pub fn entries(folder: &str, name: &str, folders: &[String]) -> Found<BTreeMap<String, String>> {
    let (home, mut found) = (inside(&join(folder, name), folders)?, BTreeMap::new());
    for name in listing(&path(&home))? {
        let name = from_os(&name);
        let there = join(&home, &name);
        found.insert(name, there);
    }
    Ok(found)
}

pub(crate) fn listing(dir: &Path) -> Found<Vec<std::ffi::OsString>> {
    use std::{ffi::OsStr, os::unix::ffi::OsStrExt};
    let mut found = Vec::new();
    for entry in rustix::fs::Dir::read_from(walk(dir)?).map_err(std::io::Error::from)? {
        let entry = entry.map_err(std::io::Error::from)?;
        let name = OsStr::from_bytes(entry.file_name().to_bytes()).to_owned();
        if name == "." || name == ".." {
            continue;
        }
        if found.len() == ENTRIES {
            return wrong(format!("it has more than {ENTRIES} entries"));
        }
        found.push(name);
    }
    Ok(found)
}

/// What tells that a file is another: its number, size and times.
pub type Mark = Option<[i64; 4]>;

pub fn mark_of(said: &Metadata) -> [i64; 4] {
    use std::os::unix::fs::MetadataExt;
    let time = |seconds: i64, more: i64| seconds.wrapping_mul(1_000_000_000).wrapping_add(more);
    [said.ino() as i64, said.size() as i64, time(said.mtime(), said.mtime_nsec()), time(said.ctime(), said.ctime_nsec())]
}

// Only what does not exist is not there.
fn there(place: &str, look: fn(PathBuf) -> std::io::Result<Metadata>) -> Found<Option<Metadata>> {
    match look(path(place)) {
        Ok(found) => Ok(Some(found)),
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => Ok(None),
        Err(error) => wrong(format!("{place}: {}", words(&error))),
    }
}

/// The mark of what a path leads to.
pub fn mark(place: &str) -> Found<Mark> {
    Ok(there(place, fs::metadata)?.map(|said| mark_of(&said)))
}

pub fn is_file(place: &str) -> Found<bool> {
    Ok(there(place, fs::metadata)?.is_some_and(|said| said.is_file()))
}

pub fn is_folder(place: &str) -> Found<bool> {
    Ok(there(place, fs::metadata)?.is_some_and(|said| said.is_dir()))
}

pub fn is_link(place: &str) -> Found<bool> {
    Ok(there(place, fs::symlink_metadata)?.is_some_and(|said| said.is_symlink()))
}

/// Whether there is anything, also a link that leads nowhere.
pub fn is_there(place: &str) -> Found<bool> {
    Ok(there(place, fs::symlink_metadata)?.is_some())
}

/// A short text of a list, which can be a number; None for anything else.
pub fn word(value: Option<&Value>, limit: usize) -> Option<String> {
    match value? {
        Value::Int(number) if number.unsigned_abs() < 1_000_000_000_000_000 => Some(number.to_string()),
        Value::Text(said) => word_of(said, limit),
        _ => None,
    }
}

#[cfg(test)]
#[path = "../tests/unit/files.rs"]
mod tests;
