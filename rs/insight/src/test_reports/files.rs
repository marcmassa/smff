//! Walk all the patterns together. A directory is entered once even when several ** match it.
//! Check the report again by handle when reading it, including every folder on the way.
use std::collections::BTreeMap;
use std::ffi::OsStr;
use std::fs::{File, Metadata};
use std::io::Read;
use std::os::fd::{AsFd, BorrowedFd};
use std::os::unix::ffi::OsStrExt;
use std::path::Path;
use std::time::{Duration, Instant, SystemTime};

use base::error::{Found, wrong};
use base::files::mark_of;
use base::json::Value;
use base::text::from_os;
use kernel::safe_fs::{self, Name};
use rustix::fs::{self, AtFlags, Dir, FileType, Mode, OFlags};

use super::{BUDGET, Left};

const MAX_FILES: usize = 5000;
const SIZE: u64 = 20_000_000;
const BIG: &str = "over 20 MB";
const OTHER: &str = "not a plain file";
const CHANGED: &str = "unreadable or changed while reading";
const OPEN: OFlags = OFlags::RDONLY.union(OFlags::CLOEXEC).union(OFlags::NOFOLLOW).union(OFlags::NONBLOCK);

pub(super) fn declared(manifest: &Value) -> Found<Vec<Name>> {
    let bad = "checks.test_reports must be a list of paths inside the project";
    let Some(checks) = manifest.get("checks") else { return Ok(Vec::new()) };
    if checks.dict().is_none() {
        return wrong(bad);
    }
    let Some(setting) = checks.get("test_reports") else { return Ok(Vec::new()) };
    let Some(list) = setting.list() else { return wrong(bad) };
    list.iter()
        .map(|one| {
            let Some(s) = one.text().filter(|s| !s.contains('\0')) else { return wrong(bad) };
            Name::new(s).or_else(|_| wrong(bad))
        })
        .collect()
}

// Only * spans characters, never a slash. Match the fixed ends first so a repeated suffix cannot cause backtracking.
fn matches(pattern: &str, name: &str) -> bool {
    let mut parts = pattern.split('*');
    let first = parts.next().unwrap_or_default();
    let Some(last) = parts.next_back() else { return name == first };
    let Some(mut middle) = name.strip_prefix(first).and_then(|tail| tail.strip_suffix(last)) else { return false };
    for part in parts {
        let Some((_, rest)) = middle.split_once(part) else { return false };
        middle = rest;
    }
    true
}

type Pattern<'a> = &'a [&'a str];

struct Folder<'a> {
    dir: Dir,
    prefix: String,
    patterns: Vec<Pattern<'a>>,
}

impl<'a> Folder<'a> {
    // At **, try both staying on this component for a deeper folder and moving on without consuming a component.
    fn child(&self, name: &str) -> (bool, bool, Vec<Pattern<'a>>) {
        let mut file = false;
        let mut folder = false;
        let mut next = Vec::new();
        for mut pattern in self.patterns.iter().copied() {
            while let Some((&word, rest)) = pattern.split_first() {
                if word == "**" {
                    next.push(pattern);
                    file |= rest.is_empty();
                    pattern = rest;
                } else {
                    if matches(word, name) {
                        if rest.is_empty() {
                            file = true;
                        } else {
                            folder = true;
                            next.push(rest);
                        }
                    }
                    break;
                }
            }
        }
        next.sort_unstable();
        next.dedup();
        (file, folder, next)
    }
}

pub(super) struct Candidate {
    mark: [i64; 4],
}

fn open(parent: BorrowedFd<'_>, name: &OsStr) -> Result<(File, Metadata), &'static str> {
    let file = File::from(fs::openat(parent, name, OPEN, Mode::empty()).map_err(|_| CHANGED)?);
    let meta = file.metadata().map_err(|_| CHANGED)?;
    if !meta.is_file() {
        return Err(OTHER);
    }
    if meta.len() > SIZE {
        return Err(BIG);
    }
    Ok((file, meta))
}

impl Candidate {
    fn new(parent: BorrowedFd<'_>, name: &OsStr, since: SystemTime) -> Result<Self, &'static str> {
        let (_, meta) = open(parent, name)?;
        let modified = meta.modified().map_err(|_| CHANGED)?;
        if modified <= since || modified > SystemTime::now() + Duration::from_secs(2) {
            return Err("not of this run");
        }
        Ok(Self { mark: mark_of(&meta) })
    }

    pub fn read(&self, root: &Path, path: &Name) -> Result<Vec<u8>, &'static str> {
        let (parent, name) = safe_fs::folder_of(root, path, false).map_err(|_| CHANGED)?;
        let (file, before) = open(parent.as_fd(), &name)?;
        if mark_of(&before) != self.mark {
            return Err(CHANGED);
        }
        let mut data = Vec::new();
        (&file).take(SIZE + 1).read_to_end(&mut data).map_err(|_| CHANGED)?;
        if data.len() as u64 > SIZE {
            return Err(BIG);
        }
        if data.len() as u64 != before.len() || mark_of(&file.metadata().map_err(|_| CHANGED)?) != self.mark {
            return Err(CHANGED);
        }
        Ok(data)
    }
}

pub(super) fn find(root: &Path, globs: &[Name], since: SystemTime, left: &mut Left) -> Found<BTreeMap<Name, Candidate>> {
    let until = Instant::now() + BUDGET;
    let patterns: Vec<_> = globs
        .iter()
        .map(|glob| {
            let mut words: Vec<_> = glob.parts().collect();
            words.dedup_by(|a, b| *a == "**" && *b == "**");
            words
        })
        .collect();
    let mut files = BTreeMap::new();
    let folder = fs::open(root, OPEN | OFlags::DIRECTORY, Mode::empty()).map_err(std::io::Error::from)?;
    let dir = Dir::new(folder).map_err(std::io::Error::from)?;
    let mut stack = vec![Folder { dir, prefix: String::new(), patterns: patterns.iter().map(Vec::as_slice).collect() }];
    while let Some(folder) = stack.last_mut() {
        if Instant::now() >= until {
            left.add("not searched to the end in 5 s", 1);
            break;
        }
        let Some(Ok(entry)) = folder.dir.next() else {
            stack.pop();
            continue;
        };
        let raw = OsStr::from_bytes(entry.file_name().to_bytes());
        if raw.as_bytes().starts_with(b".") || raw == "node_modules" {
            continue;
        }
        let name = from_os(raw);
        let (file, named_folder, next) = folder.child(&name);
        if !file && next.is_empty() {
            continue;
        }
        let Ok(parent) = folder.dir.fd() else { continue };
        let Ok(stat) = fs::statat(parent, raw, AtFlags::SYMLINK_NOFOLLOW) else {
            left.add(CHANGED, 1);
            continue;
        };
        match FileType::from_raw_mode(stat.st_mode) {
            FileType::Directory if !next.is_empty() => {
                let Ok(dir) = fs::openat(parent, raw, OPEN | OFlags::DIRECTORY, Mode::empty()).and_then(Dir::new) else {
                    continue;
                };
                let prefix = format!("{}{name}/", folder.prefix);
                stack.push(Folder { dir, prefix, patterns: next });
            }
            FileType::RegularFile if file => match Candidate::new(parent, raw, since) {
                Ok(candidate) => {
                    files.insert(Name::new(&format!("{}{name}", folder.prefix))?, candidate);
                    if files.len() > MAX_FILES {
                        files.pop_last();
                        left.add("past the first 5000 files", 1);
                    }
                }
                Err(why) => left.add(why, 1),
            },
            FileType::Directory | FileType::RegularFile => {}
            FileType::Symlink if named_folder => left.add(OTHER, 1),
            _ if file => left.add(OTHER, 1),
            _ => {}
        }
    }
    Ok(files)
}
