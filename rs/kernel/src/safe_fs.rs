//! State files below a root. Only the root is resolved by path. Each component after that is opened relative to its
//! already-open parent without following links, including when a link is substituted after a lookup.
use std::borrow::Cow;
use std::cell::RefCell;
use std::cmp::Ordering;
use std::collections::{BTreeMap, BTreeSet};
use std::ffi::{OsStr, OsString};
use std::fs::File;
use std::io::{self, Read, Seek, SeekFrom, Write};
use std::os::fd::{AsRawFd, OwnedFd};
use std::os::unix::ffi::OsStrExt;
use std::os::unix::fs::MetadataExt;
use std::path::{Component, Path, PathBuf};
use std::time::{Duration, Instant};

use base::error::{Found, Trouble, words, wrong};
use base::files::LIST;
use base::text::{from_os, path, quoted};
use rustix::fs::{self, AtFlags, Dir, FileType, FlockOperation, Mode, OFlags};
use rustix::io::Errno;

use crate::look::same;
use crate::python::{os_error, utf8};

pub const LOCK: &str = "progress/work/.workflow.lock";
pub const LOCK_WAIT: Duration = Duration::from_secs(30);

/// Identity and traversal use the cleaned PurePosixPath. Diagnostics about the whole path use the caller's spelling.
#[derive(Clone, Debug, Eq)]
pub struct Name {
    clean: String,
    original: Option<String>,
}

impl Name {
    pub fn new(relative: &str) -> Found<Self> {
        let parts: Vec<&str> = relative.split('/').filter(|part| !matches!(*part, "" | ".")).collect();
        if relative.starts_with('/') || parts.is_empty() || parts.contains(&"..") {
            return wrong(format!("workflow state path must be a plain relative path: {relative}"));
        }
        let clean = parts.join("/");
        let original = (clean != relative).then(|| relative.into());
        Ok(Self { clean, original })
    }

    pub fn as_str(&self) -> &str {
        &self.clean
    }

    pub fn parts(&self) -> impl DoubleEndedIterator<Item = &str> {
        self.clean.split('/')
    }

    pub(crate) fn label(&self) -> &str {
        self.original.as_deref().unwrap_or(&self.clean)
    }
}

impl PartialEq for Name {
    fn eq(&self, other: &Self) -> bool {
        self.clean == other.clean
    }
}

impl Ord for Name {
    fn cmp(&self, other: &Self) -> Ordering {
        self.clean.cmp(&other.clean)
    }
}

impl PartialOrd for Name {
    fn partial_cmp(&self, other: &Self) -> Option<Ordering> {
        Some(self.cmp(other))
    }
}

#[derive(Clone, Copy, Debug, Eq, Ord, PartialEq, PartialOrd)]
pub enum Kind {
    File,
    Other,
    Link,
}

const OPEN: OFlags = OFlags::NOFOLLOW.union(OFlags::CLOEXEC);
const FOLDER: OFlags = OPEN.union(OFlags::RDONLY).union(OFlags::DIRECTORY);

/// Path.resolve(strict=False), used only for the root and configured repository paths. Keep missing components, and
/// expand a link before interpreting a following "..". A link in progress breaks a cycle without a hop limit.
pub(crate) fn resolved(root: &Path) -> Found<PathBuf> {
    enum Step {
        Part(PathBuf),
        Remember(PathBuf),
    }
    let mut here = if root.is_absolute() { PathBuf::new() } else { std::env::current_dir().map_err(unnamed)? };
    let mut links = BTreeMap::<PathBuf, Option<PathBuf>>::new();
    let mut pending = Vec::new();
    let parts = |steps: &mut Vec<Step>, path: &Path| {
        steps.extend(path.components().rev().map(|c| Step::Part(c.as_os_str().into())));
    };
    parts(&mut pending, root);
    while let Some(step) = pending.pop() {
        match step {
            Step::Remember(link) => {
                links.insert(link, Some(here.clone()));
            }
            Step::Part(part) => match part.components().next() {
                Some(Component::ParentDir) => {
                    here.pop();
                }
                Some(Component::CurDir) | None => {}
                _ => {
                    check(part.as_os_str(), "lstat")?;
                    let next = here.join(part);
                    if let Some(known) = links.get(&next) {
                        here = known.clone().unwrap_or(next);
                    } else {
                        match std::fs::read_link(&next) {
                            Ok(target) => {
                                links.insert(next.clone(), None);
                                pending.push(Step::Remember(next));
                                parts(&mut pending, &target);
                            }
                            // One that may not be read can lead out of the repository.
                            Err(error) if error.kind() == io::ErrorKind::PermissionDenied => return Err(os_error(&error, &next)),
                            Err(_) => here = next,
                        }
                    }
                }
            },
        }
    }
    Ok(here)
}

fn named(error: Errno, name: &OsStr) -> Trouble {
    os_error(&error.into(), Path::new(name))
}

fn redirected(error: Errno, name: &OsStr, label: &str) -> Trouble {
    match error {
        Errno::LOOP | Errno::NOTDIR | Errno::MLINK => Trouble::Other(format!("{label} must not be a symlink or non-directory")),
        _ => named(error, name),
    }
}

fn unnamed(error: io::Error) -> Trouble {
    match error.raw_os_error() {
        Some(n) => Trouble::Other(format!("[Errno {n}] {}", words(&error))),
        None => error.into(),
    }
}

fn check(name: &OsStr, operation: &str) -> Found<()> {
    if name.as_bytes().contains(&0) {
        return wrong(format!("{operation}: embedded null character in path"));
    }
    Ok(())
}

fn directory<'a>(root: &Path, parts: impl Iterator<Item = &'a str>, create: bool) -> Found<OwnedFd> {
    let root = resolved(root)?;
    let mut parent = fs::open(&root, FOLDER, Mode::empty()).map_err(|e| named(e, root.as_os_str()))?;
    let mut walked = String::new();
    for part in parts {
        if !walked.is_empty() {
            walked.push('/');
        }
        walked.push_str(part);
        let name = path(part).into_os_string();
        check(&name, "open")?;
        let open = || fs::openat(&parent, &name, FOLDER, Mode::empty());
        let child = match open() {
            Err(Errno::NOENT) if create => {
                match fs::mkdirat(&parent, &name, Mode::from_raw_mode(0o755)) {
                    Ok(()) | Err(Errno::EXIST) => {}
                    Err(error) => return Err(named(error, &name)),
                }
                open()
            }
            result => result,
        };
        parent = child.map_err(|e| redirected(e, &name, &walked))?;
    }
    Ok(parent)
}

/// The open parent and the last part. Renames, links and unlinks use that same descriptor.
pub fn folder_of(root: &Path, relative: &Name, create: bool) -> Found<(OwnedFd, OsString)> {
    let mut parts = relative.parts();
    let name = parts.next_back().expect("a Name has a final part");
    Ok((directory(root, parts, create)?, path(name).into_os_string()))
}

fn present<T>(result: Found<T>) -> Found<Option<T>> {
    match result {
        Err(Trouble::Missing(_)) => Ok(None),
        other => other.map(Some),
    }
}

fn kind(parent: &OwnedFd, name: &OsStr) -> Found<Option<(Kind, Mode)>> {
    check(name, "stat")?;
    let status = match fs::statat(parent, name, AtFlags::SYMLINK_NOFOLLOW) {
        Ok(status) => status,
        Err(Errno::NOENT) => return Ok(None),
        Err(error) => return Err(named(error, name)),
    };
    let kind = match FileType::from_raw_mode(status.st_mode) {
        FileType::RegularFile => Kind::File,
        FileType::Symlink => Kind::Link,
        _ => Kind::Other,
    };
    Ok(Some((kind, Mode::from_raw_mode(status.st_mode))))
}

/// The bytes of a regular file. A missing file or parent is absent. One with more than limit bytes is an error, and never a part.
pub fn read(root: &Path, relative: &Name, limit: Option<u64>) -> Found<Option<Vec<u8>>> {
    let bytes = read_start(root, relative, limit)?;
    match limit.filter(|limit| bytes.as_ref().is_some_and(|bytes| bytes.len() as u64 > *limit)) {
        Some(limit) => wrong(format!("{} is larger than {limit} bytes", relative.label())),
        None => Ok(bytes),
    }
}

/// As `read`, but of a larger one its start, with one byte more than the limit: who asks has to look at it.
pub fn read_start(root: &Path, relative: &Name, limit: Option<u64>) -> Found<Option<Vec<u8>>> {
    let Some((parent, name)) = present(folder_of(root, relative, false))? else { return Ok(None) };
    check(&name, "open")?;
    let flags = OPEN | OFlags::RDONLY | OFlags::NONBLOCK;
    let file = match fs::openat(&parent, &name, flags, Mode::empty()) {
        Err(Errno::NOENT) => return Ok(None),
        Err(error) => return Err(redirected(error, &name, relative.label())),
        Ok(fd) => File::from(fd),
    };
    let meta = file.metadata().map_err(unnamed)?;
    if meta.is_dir() {
        // Python's fdopen reports the descriptor before the regular-file check.
        return wrong(format!("{}: {}", unnamed(Errno::ISDIR.into()), file.as_raw_fd()));
    }
    if !meta.is_file() {
        return wrong(format!("{} must be a regular file", relative.label()));
    }
    let mut bytes = Vec::new();
    (&file).take(limit.map_or(u64::MAX, |limit| limit.saturating_add(1))).read_to_end(&mut bytes).map_err(unnamed)?;
    let cut = limit.is_some_and(|limit| bytes.len() as u64 > limit);
    if !cut && bytes.len() as u64 != meta.len() || !same(&meta, &file.metadata().map_err(unnamed)?) {
        return Err(Trouble::Late(format!("{} changed while it was being read", relative.label())));
    }
    Ok(Some(bytes))
}

pub fn read_text(root: &Path, relative: &Name) -> Found<Option<String>> {
    read(root, relative, Some(LIST))?.map(utf8).transpose()
}

pub fn exists(root: &Path, relative: &Name) -> Found<bool> {
    let Some((parent, name)) = present(folder_of(root, relative, false))? else { return Ok(false) };
    Ok(kind(&parent, &name)?.is_some())
}

fn temporary(name: &OsStr) -> Found<OsString> {
    let mut random = [0; 8];
    File::open("/dev/urandom").and_then(|mut source| source.read_exact(&mut random[2..])).map_err(unnamed)?;
    let mut temp = OsString::from(".");
    temp.push(name);
    temp.push(format!(".{:012x}.tmp", u64::from_be_bytes(random)));
    Ok(temp)
}

fn sync(fd: &OwnedFd) -> Found<()> {
    fs::fsync(fd).map_err(|e| unnamed(e.into()))
}

/// Install a complete file in a single rename. Until then only a private, exclusive .tmp name is visible.
pub fn replace(root: &Path, relative: &Name, bytes: &[u8]) -> Found<()> {
    publish(root, relative, false, |file| file.write_all(bytes).map_err(unnamed))
}

/// The same only for its owner, in a folder that is there, and also in the place of a link.
pub fn replace_own(root: &Path, relative: &Name, bytes: &[u8]) -> Found<()> {
    publish(root, relative, true, |file| file.write_all(bytes).map_err(unnamed))
}

fn publish(root: &Path, relative: &Name, own: bool, write: impl FnOnce(&mut File) -> Found<()>) -> Found<()> {
    let (parent, name) = folder_of(root, relative, !own)?;
    let mode = match kind(&parent, &name)? {
        _ if own => Mode::from_raw_mode(0o600),
        None => Mode::from_raw_mode(0o644),
        Some((Kind::File, mode)) => mode,
        Some((other, _)) => {
            let what = if other == Kind::Link { "symlink" } else { "other" };
            return wrong(format!("{} must be a regular file, not a {what}", relative.label()));
        }
    };
    let temp = temporary(&name)?;
    let flags = OPEN | OFlags::WRONLY | OFlags::CREATE | OFlags::EXCL;
    let fd = fs::openat(&parent, &temp, flags, Mode::from_raw_mode(0o600)).map_err(|e| named(e, &temp))?;
    let finish = || {
        let mut file = File::from(fd);
        write(&mut file)?;
        fs::fchmod(&file, mode).map_err(|e| unnamed(e.into()))?;
        fs::fsync(&file).map_err(|e| unnamed(e.into()))?;
        drop(file);
        fs::renameat(&parent, &temp, &parent, &name)
            .map_err(|e| Trouble::Other(format!("{} -> {}", named(e, &temp), quoted(&from_os(&name)))))
    };
    if let Err(error) = finish() {
        let _ = fs::unlinkat(&parent, &temp, AtFlags::empty());
        return Err(error);
    }
    sync(&parent)
}

/// As in Python, the caller holds the workflow lock across validation and replacement.
pub fn replace_if_unchanged(root: &Path, relative: &Name, expected: Option<&str>, text: &str) -> Found<()> {
    if read_text(root, relative)?.as_deref() != expected {
        return Err(Trouble::Late(format!(
            "{} changed since it was read; nothing was written, rerun the command",
            relative.label()
        )));
    }
    publish(root, relative, false, |file| file.write_all(encoded(text)?.as_bytes()).map_err(unnamed))
}

// JSON can carry a lone surrogate. Never persist its internal spelling. The diagnostic counts Python characters.
fn encoded(text: &str) -> Found<Cow<'_, str>> {
    if let Some(bytes) = base::text::utf8(text) {
        return Ok(bytes);
    }
    let mut rest = text;
    let mut units = std::iter::from_fn(|| {
        if rest.is_empty() {
            return None;
        }
        let unit = base::text::cut(&rest[..rest.floor_char_boundary(8)], 1);
        rest = &rest[unit.len()..];
        Some(unit)
    })
    .enumerate();
    let (start, first) = units.find(|(_, s)| base::text::utf8(s).is_none()).expect("unpaired surrogate");
    let end = start + units.take_while(|(_, s)| base::text::utf8(s).is_none()).count();
    let what = if start == end {
        format!("character {} in position {start}", quoted(first))
    } else {
        format!("characters in position {start}-{end}")
    };
    wrong(format!("'utf-8' codec can't encode {what}: surrogates not allowed"))
}

/// Add a line at the end of a file, which nothing else of it changes; one that was cut in the middle ends before it. A file with
/// another name, as a hard link, is refused: what has that name would change too.
pub fn append(root: &Path, relative: &Name, line: &str) -> Found<()> {
    let (parent, name) = folder_of(root, relative, true)?;
    check(&name, "open")?;
    let flags = OPEN | OFlags::RDWR | OFlags::CREATE;
    let open = || fs::openat(&parent, &name, flags, Mode::from_raw_mode(0o644));
    let mut file = match open() {
        Err(Errno::NOENT) => open(), // as in `locked`
        result => result,
    }
    .map(File::from)
    .map_err(|e| redirected(e, &name, relative.label()))?;
    let meta = file.metadata().map_err(unnamed)?;
    if !meta.is_file() || meta.nlink() != 1 {
        return wrong(format!("{} must be a regular file, with one name", relative.label()));
    }
    let start = Instant::now();
    while fs::flock(&file, FlockOperation::NonBlockingLockExclusive).is_err() {
        if start.elapsed() >= Duration::from_secs(5) {
            return wrong(format!("another command holds {}; retry when it finishes", relative.label()));
        }
        std::thread::sleep(Duration::from_millis(20));
    }
    // It is written at the end, where this leaves it: who adds a line has the lock.
    let mut last = *b"\n";
    if file.seek(SeekFrom::End(-1)).is_ok() {
        file.read_exact(&mut last).map_err(unnamed)?;
    }
    let before = if last == *b"\n" { "" } else { "\n" };
    file.write_all(format!("{before}{line}\n").as_bytes()).and_then(|()| file.sync_all()).map_err(unnamed)?;
    sync(&parent)
}

/// Unlink the entry itself, never a link target. An absent entry is Trouble::Missing.
pub fn remove(root: &Path, relative: &Name) -> Found<()> {
    let (parent, name) = folder_of(root, relative, false)?;
    check(&name, "unlink")?;
    fs::unlinkat(&parent, &name, AtFlags::empty()).map_err(|e| named(e, &name))?;
    sync(&parent)
}

/// Stop at the first nonempty parent. Never remove the root.
pub fn remove_empty_parents(root: &Path, relative: &Name) -> Found<()> {
    let mut current = relative.as_str();
    while let Some((folder, _)) = current.rsplit_once('/') {
        let (parent, name) = folder_of(root, &Name::new(folder)?, false)?;
        check(&name, "rmdir")?;
        match fs::unlinkat(&parent, &name, AtFlags::REMOVEDIR) {
            Ok(()) => current = folder,
            Err(Errno::NOTEMPTY | Errno::EXIST) => break,
            Err(error) => return Err(named(error, &name)),
        }
    }
    Ok(())
}

/// Sorted entries, without following a link. A missing directory has no entries.
pub fn list(root: &Path, relative: &Name) -> Found<Vec<(String, Kind)>> {
    let Some(parent) = present(directory(root, relative.parts(), false))? else { return Ok(Vec::new()) };
    let mut entries = Vec::new();
    for entry in Dir::read_from(&parent).map_err(|e| unnamed(e.into()))? {
        let entry = entry.map_err(|e| unnamed(e.into()))?;
        let name = OsStr::from_bytes(entry.file_name().to_bytes());
        if name != "."
            && name != ".."
            && let Some((kind, _)) = kind(&parent, name)?
        {
            entries.push((from_os(name), kind));
        }
    }
    entries.sort_unstable();
    Ok(entries)
}

type Key = (PathBuf, String);
thread_local! {
    static HELD: RefCell<BTreeSet<Key>> = const { RefCell::new(BTreeSet::new()) };
}

struct Guard {
    key: Key,
    handle: OwnedFd,
}

impl Drop for Guard {
    fn drop(&mut self) {
        HELD.with_borrow_mut(|held| held.remove(&self.key));
        // A concurrent fork can hold a duplicate until exec. Closing only our copy would delay the unlock.
        let _ = rustix::io::retry_on_intr(|| fs::flock(&self.handle, FlockOperation::Unlock));
    }
}

/// A thread may enter its own lock again. Every other caller, including another language, contends on flock.
pub fn locked<T>(root: &Path, name: &Name, wait: Duration, work: impl FnOnce() -> Found<T>) -> Found<T> {
    let key = (resolved(root)?, name.label().into());
    if HELD.with_borrow(|held| held.contains(&key)) {
        return work();
    }
    let (parent, file) = folder_of(&key.0, name, true)?;
    check(&file, "open")?;
    let open = || fs::openat(&parent, &file, OPEN | OFlags::RDWR | OFlags::CREATE, Mode::from_raw_mode(0o644));
    // On macOS simultaneous creation can transiently give ENOENT.
    let handle = match open() {
        Err(Errno::NOENT) => open(),
        result => result,
    }
    .map_err(|e| named(e, &file))?;
    drop(parent);
    let start = Instant::now();
    loop {
        match fs::flock(&handle, FlockOperation::NonBlockingLockExclusive) {
            Ok(()) => break,
            Err(Errno::INTR) => continue,
            Err(Errno::AGAIN) => {
                if start.elapsed() >= wait {
                    return wrong(format!("another workflow command holds {}; retry when it finishes", name.label()));
                }
                std::thread::sleep(Duration::from_millis(50));
            }
            Err(error) => return Err(unnamed(error.into())),
        }
    }
    HELD.with_borrow_mut(|held| held.insert(key.clone()));
    let _guard = Guard { key, handle };
    work()
}

#[cfg(test)]
#[path = "../tests/unit/safe_fs.rs"]
mod tests;
