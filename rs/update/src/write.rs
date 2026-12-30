//! How an update writes in a project: each file whole or not at all, and never through a link. A process that is killed leaves at most
//! `<name>.harness-update` beside a file, as the Python does, and undoing takes it away.
use crate::data::*;
use std::ffi::{OsStr, OsString};
use std::fs::File;
use std::io::Write;
use std::os::fd::OwnedFd;

use kernel::safe_fs::{self, Kind, Name, folder_of};
use rustix::fs::{AtFlags, Mode, OFlags, fchmod, fsync, openat, renameat, symlinkat, unlinkat};
use rustix::io::Errno;

use crate::build::{made, written};
use crate::look::LINKS;

const CACHE: &str = "__pycache__";

pub enum Body<'a> {
    File(&'a Piece),
    /// Where it goes. Only what a render found so is put back so.
    Link(&'a str),
}

/// A test kills the process here: after each change of the disk.
#[cfg(not(test))]
fn step() {}
#[cfg(test)]
use tests::step;

fn failed(name: &str) -> impl Fn(Errno) -> Trouble {
    move |error| Trouble::Other(format!("{name} cannot be written: {}", os_error(&error.into(), &path(name))))
}

fn temporary(last: &OsStr) -> OsString {
    let mut name = last.to_os_string();
    name.push(".harness-update");
    name
}

/// Take away a name, never what a link points to. One that is not there is no error.
fn unlink(folder: &OwnedFd, name: &OsStr, whole: &str) -> Found<()> {
    match unlinkat(folder, name, AtFlags::empty()) {
        Ok(()) | Err(Errno::NOENT) => Ok(()),
        Err(error) => Err(failed(&format!("{whole} (by {})", from_os(name)))(error)),
    }
}

/// `sure` looks again at what is there, just before it is replaced.
pub fn put(root: &Path, name: &str, body: &Body, sure: impl FnOnce() -> Found<()>) -> Found<()> {
    let (folder, last) = folder_of(root, &Name::new(name)?, true)?;
    let cut = temporary(&last);
    unlink(&folder, &cut, name)?;
    let write = || {
        match body {
            Body::Link(target) => symlinkat(path(target), &folder, &cut).map_err(failed(name))?,
            Body::File(piece) => {
                let flags = OFlags::NOFOLLOW | OFlags::CLOEXEC | OFlags::WRONLY | OFlags::CREATE | OFlags::EXCL;
                let file = openat(&folder, &cut, flags, Mode::from_raw_mode(0o600)).map_err(failed(name))?;
                let mut file = File::from(file);
                file.write_all(&piece.bytes).map_err(|error| os_error(&error, &path(name)))?;
                fchmod(&file, Mode::from_raw_mode(piece.mode as _)).map_err(failed(name))?;
                fsync(&file).map_err(failed(name))?;
            }
        }
        step();
        sure()?;
        renameat(&folder, &cut, &folder, &last).map_err(failed(name))
    };
    write().inspect_err(|_| {
        let _ = unlink(&folder, &cut, name);
    })?;
    step();
    fsync(&folder).map_err(failed(name))
}

/// Copy a file inside a project, with its permissions. What is copied is what was `seen`.
pub fn copy(root: &Path, from: &str, to: &str, seen: &str, sure: impl FnOnce() -> Found<()>) -> Found<()> {
    let changed = || refuse!("{from} changed while it was being copied");
    if let Some(target) = seen.strip_prefix(LINKS) {
        return if mark(root, from, true)? == Ok(Some(seen.into())) {
            put(root, to, &Body::Link(target), sure)
        } else {
            changed()
        };
    }
    match piece(root, from)? {
        Some(found) if sha256(&found.bytes) == seen => put(root, to, &Body::File(&found), sure),
        _ => changed(),
    }
}

pub fn remove(root: &Path, name: &str) -> Found<()> {
    let (folder, last) = folder_of(root, &Name::new(name)?, false)?;
    unlinkat(&folder, &last, AtFlags::empty()).map_err(failed(name))?;
    step();
    fsync(&folder).map_err(failed(name))
}

/// What a killed process left beside a file. Below a link nothing is ours. One that stays harms nothing, and must not stop the end of an
/// undoing.
pub fn clean(root: &Path, name: &str) {
    if let Ok((folder, last)) = Name::new(name).and_then(|name| folder_of(root, &name, false)) {
        let _ = unlink(&folder, &temporary(&last), name);
    }
}

/// Take away a folder if nothing is in it. One that stays harms nothing.
pub fn remove_folder(root: &Path, name: &str) {
    if let Ok((folder, last)) = Name::new(name).and_then(|name| folder_of(root, &name, false))
        && unlinkat(&folder, &last, AtFlags::REMOVEDIR).is_ok()
    {
        step();
    }
}

/// Take away the folders above a file that has gone, if nothing is in them but what the Python left when it ran. Never `.harness`.
pub fn empty_parents(root: &Path, name: &str) -> Found<()> {
    let mut name = name;
    while let Some((folder, _)) = name.rsplit_once('/') {
        if folder.rsplit('/').next() == Some(".harness") {
            break;
        }
        // One that is a link, or cannot be read, stays.
        let inside = |folder: &str| safe_fs::list(root, &Name::new(folder)?);
        if let Ok([(only, Kind::Other)]) = inside(folder).as_deref()
            && only == CACHE
        {
            let cache = format!("{folder}/{CACHE}");
            let files = inside(&cache).unwrap_or_default();
            if files.iter().all(|(file, kind)| *kind == Kind::File && file.ends_with(".pyc")) {
                files.iter().try_for_each(|(file, _)| remove(root, &format!("{cache}/{file}")))?;
                remove_folder(root, &cache);
            }
        }
        remove_folder(root, folder);
        name = folder;
    }
    Ok(())
}

/// The new name must be free.
pub fn rename(root: &Path, from: &str, to: &str) -> Found<()> {
    let ((folder, last), (_, new)) = (folder_of(root, &Name::new(from)?, false)?, folder_of(root, &Name::new(to)?, false)?);
    renameat(&folder, &last, &folder, &new).map_err(failed(to))?;
    step();
    fsync(&folder).map_err(failed(to))
}

pub fn sorted(value: Value) -> Value {
    match value {
        Value::Dict(mut items) => {
            items.sort_by(|one, two| one.0.cmp(&two.0));
            Value::Dict(items.into_iter().map(|(name, value)| (name, sorted(value))).collect())
        }
        Value::List(items) => Value::List(items.into_iter().map(sorted).collect()),
        value => value,
    }
}

/// A document as the Python writes it. With it all that was written before is on the disk, whatever the disk keeps for later.
pub fn json(root: &Path, name: &str, value: Value) -> Found<()> {
    put(root, name, &Body::File(&made(written(&sorted(value))?)), || Ok(()))?;
    let (folder, last) = folder_of(root, &Name::new(name)?, false)?;
    let file =
        openat(&folder, &last, OFlags::NOFOLLOW | OFlags::CLOEXEC | OFlags::RDONLY, Mode::empty()).map_err(failed(name))?;
    File::from(file).sync_all().map_err(|error| os_error(&error, &path(name)))
}

#[cfg(test)]
#[path = "../tests/unit/write.rs"]
pub mod tests;
