//! What acts in an action, in one digest: the texts, the programs, the settings, the hooks and the folders. It is made when the
//! action is shown and again in its turn, and nothing runs when they are not the same.
use std::collections::HashMap;
use std::fs::{Metadata, OpenOptions};
use std::io::{ErrorKind, Read};
use std::os::unix::fs::{MetadataExt, OpenOptionsExt};
use std::path::{Component, Path, PathBuf};

use base::order_guard::pointer;

use crate::digest::sha256;
use crate::files::real;
use crate::json::{Json, Value};
use crate::text::{decoded, from_os, path};
use crate::turns::{no, which};
use crate::values::dict;

/// What is looked at in all: files, and their bytes.
const FILES: usize = 50_000;
const BYTES: u64 = 128 * 1024 * 1024;

type No<T> = Result<T, Value>;

fn changed<E>(_: E) -> Value {
    no("changed")
}

pub(crate) fn there(place: &Path) -> No<Option<Metadata>> {
    match place.symlink_metadata() {
        Err(error) if error.kind() == ErrorKind::NotFound => Ok(None),
        said => said.map(Some).map_err(changed),
    }
}

fn target(link: &Path) -> No<Option<PathBuf>> {
    match link.canonicalize() {
        // An optional tool that is not there has to stay so.
        Err(error) if error.kind() == ErrorKind::NotFound => Ok(None),
        said => said.map(Some).map_err(changed),
    }
}

fn named(place: &Path) -> Value {
    Value::Text(from_os(place.as_os_str()))
}

/// Without `.` and `..`, by its words alone.
fn plain(place: &Path) -> PathBuf {
    place.components().fold(PathBuf::new(), |mut so_far, part| {
        match part {
            Component::ParentDir => drop(so_far.pop()),
            Component::CurDir => {}
            part => so_far.push(part),
        }
        so_far
    })
}

pub(crate) struct Seal {
    parts: Vec<Value>,
    /// When each one was changed.
    marks: HashMap<PathBuf, Option<(i64, i64)>>,
    links: Vec<(PathBuf, Option<PathBuf>)>,
    left: u64,
}

impl Seal {
    pub fn new(shown: Value) -> Self {
        Self { parts: vec![shown], marks: HashMap::new(), links: Vec::new(), left: BYTES }
    }

    /// A folder that is where it says, with no link.
    pub fn folder(&mut self, folder: &str) -> No<()> {
        let (disk, number) = which(folder).ok_or_else(|| no("gone"))?;
        self.parts.push(dict!("folder" => folder, "disk" => disk, "number" => number));
        Ok(())
    }

    /// A file, a folder with all that it has, or that there is none. A link counts as it is written, and with what it leads to.
    pub fn include(&mut self, place: &Path) -> No<()> {
        let parent = place.parent().map(|parent| from_os(parent.as_os_str())).ok_or_else(|| no("changed"))?;
        if real(&parent) != parent {
            return Err(no("changed"));
        }
        self.walk(place)
    }

    pub fn add(&mut self, said: Value) {
        self.parts.push(said);
    }

    /// A file that has to stay as it is only while the rest is looked at: what counts of it was added apart.
    pub fn watch(&mut self, place: &Path) -> No<()> {
        self.marks.insert(place.into(), there(place)?.map(|info| (info.ctime(), info.ctime_nsec())));
        Ok(())
    }

    fn walk(&mut self, place: &Path) -> No<()> {
        if self.marks.contains_key(place) {
            return Ok(());
        }
        if self.marks.len() >= FILES {
            return Err(no("inputs"));
        }
        let info = there(place)?;
        self.marks.insert(place.into(), info.as_ref().map(|info| (info.ctime(), info.ctime_nsec())));
        let Some(info) = info else {
            self.parts.push(Value::List(vec![named(place), Value::Null]));
            return Ok(());
        };
        let what = if info.is_symlink() {
            let (words, target) = (place.read_link().map_err(changed)?, target(place)?);
            self.links.push((place.into(), target.clone()));
            if let Some(target) = &target {
                self.include(target)?;
            }
            Value::List(vec![named(&words), target.as_deref().map_or(Value::Null, named)])
        } else if info.is_dir() {
            let mut names = Vec::new();
            for entry in place.read_dir().map_err(changed)? {
                names.push(entry.map_err(changed)?.file_name());
                if names.len() > FILES {
                    return Err(no("inputs"));
                }
            }
            names.sort();
            for name in names {
                self.walk(&place.join(name))?;
            }
            Value::Null
        } else {
            Value::Text(sha256(&self.read(place, &info)?))
        };
        self.parts.push(dict!("path" => named(place), "disk" => info.dev(), "number" => info.ino(), "mode" => i64::from(info.mode()), "what" => what));
        Ok(())
    }

    /// The bytes of a regular file, the same one that was seen. No pipe is waited for.
    fn read(&mut self, place: &Path, seen: &Metadata) -> No<Vec<u8>> {
        if seen.is_file() && seen.len() > self.left {
            return Err(no("inputs"));
        }
        let how = (rustix::fs::OFlags::NOFOLLOW | rustix::fs::OFlags::NONBLOCK).bits() as i32;
        let file = OpenOptions::new().read(true).custom_flags(how).open(place).map_err(changed)?;
        let is_same = |info: Metadata| (info.dev(), info.ino(), info.ctime_nsec()) == (seen.dev(), seen.ino(), seen.ctime_nsec());
        let mut said = Vec::new();
        if !seen.is_file() || !file.metadata().is_ok_and(is_same) {
            return Err(no("changed"));
        }
        (&file).take(seen.len() + 1).read_to_end(&mut said).map_err(changed)?;
        if said.len() as u64 != seen.len() || !file.metadata().is_ok_and(is_same) {
            return Err(no("changed"));
        }
        self.left -= seen.len();
        Ok(said)
    }

    /// What Git would use in a project: its settings, its branches and its hooks. `nested`: it is known as a folder of a repository
    /// around it. It gives the folder that all its copies share.
    pub fn repository(&mut self, root: &Path, nested: bool) -> No<Option<PathBuf>> {
        let mut own = root.join(".git");
        // Its own folder has the log and all that Git keeps, which change with any work: what acts in it is named below.
        if !there(&own)?.is_some_and(|info| info.is_dir()) {
            self.include(&own.clone())?;
        }
        if nested && there(&own)?.is_none() {
            let mut around = root.ancestors().skip(1).map(|folder| folder.join(".git"));
            own = around.find(|git| there(git).is_ok_and(|info| info.is_some())).unwrap_or(own);
        }
        let Some(info) = there(&own)? else { return Ok(None) };
        let (common, admin) = if info.is_dir() { (own.clone(), None) } else { self.led(&own)? };
        self.folder(&from_os(common.as_os_str()))?;
        for name in ["config", "config.worktree", "smff", "objects", "refs", "HEAD", "worktrees"] {
            if there(&common.join(name))?.is_some_and(|info| info.is_symlink()) {
                return Err(no("changed"));
            }
        }
        if let Some(admin) = &admin {
            for name in ["HEAD", "gitdir", "commondir", "config.worktree"] {
                self.walk(&admin.join(name))?;
            }
        } else if common != own {
            // That of a module of another, or one that is apart: it does not say which folder is its own. Git does.
            let root = from_os(own.parent().unwrap_or(root).as_os_str());
            let known = crate::refs::repository(&root).ok().flatten();
            let top = crate::panel_git::run(&root, &["rev-parse", "--show-toplevel"]).map_err(|_| no("layout"))?;
            let is_own = known.is_some_and(|one| !one.nested && path(&one.common) == common);
            if !is_own || real(decoded(&top).trim_end_matches('\n')) != root {
                return Err(no("layout"));
            }
        }
        for name in ["config", "config.worktree", "HEAD", "refs", "packed-refs", "hooks", "smff/create.json", "info/attributes"] {
            self.walk(&common.join(name))?;
        }
        self.walk(&common.join("objects/info/alternates"))?;
        Ok(Some(common))
    }

    /// The folder that a file `.git` names, with that of its worktree. A worktree has to be written in both places.
    fn led(&mut self, own: &Path) -> No<(PathBuf, Option<PathBuf>)> {
        let led = |file: &Path, prefix: &str| pointer(file, prefix).map(|place| plain(&place)).map_err(|_| no("gone"));
        let admin = led(own, "gitdir: ")?;
        self.folder(&from_os(admin.as_os_str()))?;
        let is_listed = admin.parent().and_then(Path::file_name).is_some_and(|name| name == "worktrees");
        if !is_listed && there(&admin.join("commondir"))?.is_none() {
            return Ok((admin, None));
        }
        let common = admin.parent().and_then(Path::parent).filter(|_| is_listed).ok_or_else(|| no("layout"))?.to_path_buf();
        if led(&admin.join("commondir"), "")? != common || led(&admin.join("gitdir"), "")? != own {
            return Err(no("gone"));
        }
        Ok((common, Some(admin)))
    }

    /// The digest, if nothing changed while it was made.
    pub fn done(self) -> No<String> {
        for (place, before) in &self.marks {
            if there(place)?.map(|info| (info.ctime(), info.ctime_nsec())) != *before {
                return Err(no("changed"));
            }
        }
        for (link, before) in &self.links {
            if target(link)? != *before {
                return Err(no("changed"));
            }
        }
        Ok(sha256(Value::List(self.parts).to_json().as_bytes()))
    }
}

#[cfg(test)]
#[path = "../tests/unit/seal.rs"]
mod tests;
