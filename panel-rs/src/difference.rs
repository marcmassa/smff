//! /difference has no arbitrary path input. Compare two stable reads of a
//! listed conflict, never pass either of the original paths to Git.
use std::fs::File;
use std::io::{self, Read};

use super::{Answers, Issued};
use crate::digest::sha256;
use crate::files::{mark_of, plain_path};
use crate::json::Json;
use crate::record::told;
use crate::refs::Id;
use crate::sync::locked;
use crate::text::{cut, path, visible};
use crate::trouble::{Found, wrong};

#[path = "no_index.rs"]
mod no_index;

const DISPLAY: usize = 200_000;
// Same upper bound as the inventory that supplied this name.
const HASH: u64 = 20_000_000;
const CHANGED: &str = "the file changed while it was read";

told! {
    Difference {
        path: String, shown: String, take: bool, project: String, commit: Id, kind: &'static str,
        text: Option<String>, cut: bool, ours: bool, smff: bool, current: Option<String>
    }
}

#[cfg(unix)]
fn open(root: &str, relative: &str) -> io::Result<File> {
    use rustix::fs::{Mode, OFlags, openat};
    let flags = OFlags::RDONLY | OFlags::CLOEXEC | OFlags::NOFOLLOW | OFlags::NONBLOCK;
    let mut at = rustix::fs::open(path(root), flags | OFlags::DIRECTORY, Mode::empty())?;
    let mut parts = relative.split('/').peekable();
    while let Some(part) = parts.next() {
        let how = if parts.peek().is_some() { flags | OFlags::DIRECTORY } else { flags };
        at = openat(&at, path(part), how, Mode::empty())?;
    }
    Ok(File::from(at))
}

#[cfg(not(unix))]
fn open(_: &str, _: &str) -> io::Result<File> {
    Err(io::ErrorKind::Unsupported.into())
}

#[derive(PartialEq)]
struct Stamp {
    mark: [i64; 4],
    #[cfg(unix)]
    device: u64,
}

fn stamp(file: &File) -> io::Result<Option<Stamp>> {
    let meta = file.metadata()?;
    if !meta.is_file() {
        return Ok(None);
    }
    Ok(Some(Stamp {
        mark: mark_of(&meta),
        #[cfg(unix)]
        device: std::os::unix::fs::MetadataExt::dev(&meta),
    }))
}

enum Entry {
    Absent,
    Blocked,
    Regular(File, Stamp),
}

fn inspect(root: &str, name: &str) -> io::Result<Entry> {
    let file = match open(root, name) {
        Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(Entry::Absent),
        #[cfg(unix)]
        Err(e) => {
            use rustix::io::Errno;
            return match Errno::from_io_error(&e) {
                Some(Errno::LOOP | Errno::MLINK | Errno::NOTDIR | Errno::ISDIR | Errno::NXIO) => Ok(Entry::Blocked),
                _ => Err(e),
            };
        }
        result => result?,
    };
    Ok(match stamp(&file)? {
        Some(before) => Entry::Regular(file, before),
        None => Entry::Blocked,
    })
}

struct Side {
    stamp: Option<Stamp>,
    bytes: Vec<u8>,
}

impl Side {
    // None is reserved for links and non-files. Absence is a valid side.
    fn read(root: &str, name: &str, limit: u64) -> Found<Option<Self>> {
        let (file, before) = match inspect(root, name)? {
            Entry::Absent => return Ok(Some(Self { stamp: None, bytes: vec![] })),
            Entry::Blocked => return Ok(None),
            Entry::Regular(file, before) => (file, before),
        };
        let size = before.mark[1] as u64;
        let mut bytes = Vec::new();
        if size <= limit {
            (&file).take(size + 1).read_to_end(&mut bytes)?;
            if bytes.len() as u64 != size {
                return wrong(CHANGED);
            }
        }
        if stamp(&file)?.as_ref() != Some(&before) {
            return wrong(CHANGED);
        }
        Ok(Some(Self { stamp: Some(before), bytes }))
    }

    fn stands(&self, root: &str, name: &str) -> Found<bool> {
        Ok(match inspect(root, name)? {
            Entry::Absent => self.stamp.is_none(),
            Entry::Blocked => false,
            Entry::Regular(_, now) => Some(now) == self.stamp,
        })
    }

    fn size(&self) -> u64 {
        self.stamp.as_ref().map_or(0, |s| s.mark[1] as u64)
    }
}

impl Difference {
    fn read(&mut self, release: &str) -> Found<()> {
        let Some(ours) = Side::read(&self.project, &self.path, HASH)? else { return Ok(()) };
        let Some(smff) = Side::read(release, &self.path, DISPLAY as u64)? else { return Ok(()) };
        let kind = if ours.size() > DISPLAY as u64 || smff.size() > DISPLAY as u64 {
            "large"
        } else if ours.bytes.contains(&0) || smff.bytes.contains(&0) {
            "binary"
        } else {
            "text"
        };
        let current = match &ours.stamp {
            None => Some("absent".into()),
            Some(_) if ours.size() <= HASH => Some(sha256(&ours.bytes)),
            _ => None,
        };
        let diff = if kind == "text" { Some(no_index::compare(&self.project, &ours.bytes, &smff.bytes)?) } else { None };
        if !ours.stands(&self.project, &self.path)? || !smff.stands(release, &self.path)? {
            return wrong(CHANGED);
        }
        self.kind = kind;
        self.ours = ours.stamp.is_some();
        self.smff = smff.stamp.is_some();
        self.current = current;
        if let Some(text) = diff {
            let shown = cut(&text, DISPLAY);
            self.cut = shown.len() < text.len();
            self.text = Some(shown.to_owned());
        }
        Ok(())
    }
}

impl Issued {
    fn conflict(&self, file: &str) -> Option<(&str, bool)> {
        let listed = |name| self.names.get(name).is_some_and(|paths| paths.iter().any(|p| p == file));
        if !listed("different") {
            return None;
        }
        Some((self.names.get("release")?.first()?, listed("take")))
    }
}

impl Answers {
    pub(in crate::answers) fn difference(&self, project: Option<&str>, file: Option<&str>) -> Found<Option<String>> {
        let Some((root, name)) = project.zip(file) else { return Ok(None) };
        let listed = locked(&self.updates.0).get(root).and_then(|r| r.conflict(name)).map(|(r, t)| (r.to_owned(), t));
        let Some((release, take)) = listed else { return Ok(None) };
        if !plain_path(name) || !self.projects.roots()?.iter().any(|p| p == root) {
            return Ok(None);
        }
        let Some(origin) = self.projects.origin() else { return wrong("moved") };
        let (commit, folder, _) = locked(origin).release()?;
        if folder != release {
            return wrong("moved");
        }
        let mut row = Difference {
            path: name.into(),
            shown: visible(name, false),
            project: root.into(),
            commit,
            take,
            ours: true,
            smff: true,
            kind: "blocked",
            text: None,
            current: None,
            cut: false,
        };
        let result = row.read(&release);
        if locked(origin).release()?.1 != release {
            return wrong("moved");
        }
        let mut held = locked(&self.updates.0);
        let Some(issued) = held.get_mut(root) else { return Ok(None) };
        if issued.conflict(name) != Some((&release, take)) {
            return wrong("moved");
        }
        issued.current.retain(|_, p| p != name);
        result?;
        if let Some(digest) = &row.current {
            issued.current.insert(digest.clone(), name.into());
        }
        drop(held);
        Ok(Some(row.to_json()))
    }
}

#[cfg(all(test, unix))]
mod tests {
    use super::*;
    use std::fs;
    use std::os::unix::fs::symlink;
    #[test]
    fn replacement_and_redirect_are_never_the_same_read() {
        let root = std::env::temp_dir().join(crate::secret::token(18).unwrap());
        fs::create_dir_all(root.join("dir")).unwrap();
        let name = root.join("dir/file");
        let folder = root.to_str().unwrap();
        fs::write(&name, "one").unwrap();
        let first = Side::read(folder, "dir/file", HASH).unwrap().unwrap();
        fs::rename(&name, root.join("saved")).unwrap();
        fs::write(&name, "two").unwrap();
        assert!(!first.stands(folder, "dir/file").unwrap());
        fs::rename(root.join("dir"), root.join("away")).unwrap();
        symlink("away", root.join("dir")).unwrap();
        assert!(Side::read(folder, "dir/file", HASH).unwrap().is_none());
        fs::remove_dir_all(root).unwrap();
    }
}
