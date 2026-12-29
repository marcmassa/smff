//! Reads the files of a project, and changes none.
//!
//! A project is not trusted: a file has a limit, neither a pipe nor a link that leaves the project is opened, and a text is
//! cut so that no line takes long to look at.
use std::collections::BTreeMap;
use std::fs::{self, File, Metadata, OpenOptions};
use std::io::Read;
use std::path::{Component, Path, PathBuf};

use crate::error::{Found, wrong};
use crate::json::{Value, parse_bytes};
use crate::text::{cut, decoded, from_os, lines, path, squeezed, word_of};

/// Bytes of a JSON file and of a text.
pub const LIST: u64 = 8_000_000;
pub const TEXT: u64 = 1_000_000;
/// What a list or a folder can hold; characters of a line of a text.
pub const ENTRIES: usize = 5000;
const LINE: usize = 600;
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

/// The last part of a path.
pub fn base_name(place: &str) -> &str {
    place.rsplit('/').next().unwrap_or(place)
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
    let (real, complete) = resolve(place);
    if !complete {
        return wrong("cannot resolve a link safely");
    }
    let within =
        |folder: &String| real.strip_prefix(folder.as_str()).is_some_and(|rest| rest.is_empty() || rest.starts_with('/'));
    if folders.iter().any(within) { Ok(real) } else { wrong("it is a link that leaves the project") }
}

/// A regular file, to read it. Neither a pipe nor a device is waited for.
pub fn open(place: &str, folders: &[String]) -> Found<File> {
    let mut how = OpenOptions::new();
    how.read(true);
    #[cfg(unix)]
    {
        use rustix::fs::OFlags;
        std::os::unix::fs::OpenOptionsExt::custom_flags(&mut how, (OFlags::NOFOLLOW | OFlags::NONBLOCK).bits() as i32);
    }
    let opened = how.open(path(&inside(place, folders)?))?;
    if opened.metadata()?.is_file() { Ok(opened) } else { wrong("it is not a file") }
}

/// `{:g}` of so many bytes in MB.
fn megabytes(bytes: u64) -> String {
    format!("{:.6}", bytes as f64 / 1e6).trim_end_matches('0').trim_end_matches('.').into()
}

pub(crate) fn prefix(place: &str, length: u64, folders: &[String]) -> Found<Vec<u8>> {
    let mut said = Vec::new();
    open(place, folders)?.take(length).read_to_end(&mut said)?;
    Ok(said)
}

pub(crate) fn check_size(said: Vec<u8>, limit: u64) -> Found<Vec<u8>> {
    if said.len() as u64 > limit { wrong(format!("it is larger than {} MB", megabytes(limit))) } else { Ok(said) }
}

pub fn read_bytes(place: &str, limit: u64, folders: &[String]) -> Found<Vec<u8>> {
    check_size(prefix(place, limit + 1, folders)?, limit)
}

pub fn load(place: &str, folders: &[String]) -> Found<Value> {
    match parse_bytes(&read_bytes(place, LIST, folders)?) {
        Some(found) => Ok(found),
        None => wrong("it is not valid JSON"),
    }
}

/// A text with its lines cut and without repeated spaces, so that no line takes long to look at.
pub fn text_of(place: &str, folders: &[String]) -> Found<String> {
    let said = read_bytes(place, TEXT, folders)?;
    let kept: Vec<String> = lines(&decoded(&said)).map(|line| squeezed(cut(line, LINE))).collect();
    Ok(kept.join("\n"))
}

/// The names in a folder of a worktree, each one with its path.
pub fn entries(folder: &str, name: &str, folders: &[String]) -> Found<BTreeMap<String, String>> {
    let (home, mut found) = (inside(&join(folder, name), folders)?, BTreeMap::new());
    for entry in fs::read_dir(path(&home))? {
        if found.len() == ENTRIES {
            return wrong(format!("it has more than {ENTRIES} entries"));
        }
        let name = from_os(&entry?.file_name());
        let there = join(&home, &name);
        found.insert(name, there);
    }
    Ok(found)
}

/// What tells that a file is another: its number, size and times.
pub type Mark = Option<[i64; 4]>;

#[cfg(unix)]
pub fn mark_of(said: &Metadata) -> [i64; 4] {
    use std::os::unix::fs::MetadataExt;
    let time = |seconds: i64, more: i64| seconds.wrapping_mul(1_000_000_000).wrapping_add(more);
    [said.ino() as i64, said.size() as i64, time(said.mtime(), said.mtime_nsec()), time(said.ctime(), said.ctime_nsec())]
}

#[cfg(not(unix))]
pub fn mark_of(said: &Metadata) -> [i64; 4] {
    let time = |at: std::io::Result<std::time::SystemTime>| {
        at.ok().and_then(|at| at.duration_since(std::time::UNIX_EPOCH).ok()).map_or(0, |since| since.as_nanos() as i64)
    };
    [0, said.len() as i64, time(said.modified()), time(said.created())]
}

/// The mark of what a path leads to.
pub fn mark(place: &str) -> Mark {
    fs::metadata(path(place)).ok().map(|said| mark_of(&said))
}

pub fn is_file(place: &str) -> bool {
    path(place).is_file()
}

pub fn is_folder(place: &str) -> bool {
    path(place).is_dir()
}

pub fn is_link(place: &str) -> bool {
    path(place).is_symlink()
}

/// Whether there is anything, also a link that leads nowhere.
pub fn is_there(place: &str) -> bool {
    fs::symlink_metadata(path(place)).is_ok()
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
mod tests {
    use super::*;
    use crate::error::Trouble;

    #[cfg(unix)]
    #[test]
    fn a_link_is_followed_only_inside_the_project() {
        use std::os::unix::fs::symlink;
        let home = std::env::temp_dir().join(format!("panel-files-{}", std::process::id()));
        fs::create_dir_all(home.join("in/deep")).unwrap();
        fs::write(home.join("out"), "x").unwrap();
        fs::write(home.join("in/there"), "{\"a\": 1}").unwrap();
        symlink("../out", home.join("in/leaves")).unwrap();
        symlink("deep/../there", home.join("in/stays")).unwrap();
        symlink("round", home.join("in/round")).unwrap();
        for i in 0..LINKS {
            symlink(format!("link{}", i + 1), home.join(format!("in/link{i}"))).unwrap();
        }
        symlink("..", home.join(format!("in/link{LINKS}"))).unwrap();
        let folder = real(&from_os(home.join("in").as_os_str()));
        let folders = [folder.clone()];
        let read = |name: &str| read_bytes(&join(&folder, name), 100, &folders);
        assert_eq!(read("stays"), Ok(b"{\"a\": 1}".to_vec()));
        assert_eq!(read("leaves"), wrong("it is a link that leaves the project"));
        assert!(read("link0/out").is_err());
        assert!(blocked(&folder, "stays"));
        assert!(!blocked(&folder, "there"));
        assert_eq!(read("deep"), wrong("it is not a file"));
        assert!(matches!(read("gone"), Err(Trouble::Missing(_))));
        assert!(matches!(read("round"), Err(Trouble::Other(_))));
        assert_eq!(read_bytes(&join(&folder, "there"), 7, &folders), wrong("it is larger than 0.000007 MB"));
        assert!(load(&join(&folder, "there"), &folders).unwrap().get("a").is_some());
        fs::remove_dir_all(home).unwrap();
    }

    #[test]
    fn a_word_can_be_a_number() {
        assert_eq!(word(Some(&Value::Int(7)), 200).as_deref(), Some("7"));
        assert_eq!(word(Some(&Value::Int(1_000_000_000_000_000)), 200), None);
        assert_eq!(word(Some(&Value::Bool(true)), 200), None);
        assert_eq!(megabytes(LIST), "8");
        assert_eq!(megabytes(524_288), "0.524288");
    }
}
