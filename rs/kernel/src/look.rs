//! Absence is an answer. Failure to establish absence is a gate error.
use std::fs::{File, Metadata, OpenOptions};
use std::io::{self, Read};
use std::os::unix::fs::{MetadataExt, OpenOptionsExt};
use std::path::{Path, PathBuf};

use base::error::{Found, Trouble, wrong};
use rustix::fs::OFlags;
use rustix::io::Errno;

use crate::python::{named, os_error};

/// Follow links as Path.is_file does for .venv/bin/python. A missing target gives None.
/// A loop, denied access or another failed lookup is an error naming the path.
pub fn seen(place: &Path) -> Found<Option<Metadata>> {
    known(place.metadata(), place)
}

/// Inspect the last entry without following it. Even a dangling link exists. Only absence gives None.
pub fn entry(place: &Path) -> Found<Option<Metadata>> {
    // With a separator at its end the system would follow the link.
    let place: PathBuf = place.components().collect();
    known(place.symlink_metadata(), &place)
}

/// Follow links to regular inputs as open does. Only a missing target gives None. Refuse a loop,
/// non-regular, oversized, changed or incomplete input and name the path. Use safe_fs for link-free records.
pub fn read(place: &Path, limit: u64) -> Found<Option<Vec<u8>>> {
    read_as(place, true, limit, all)
}

pub(crate) fn all(file: &mut File, size: u64) -> io::Result<Vec<u8>> {
    let mut said = Vec::new();
    file.take(size).read_to_end(&mut said)?;
    Ok(said)
}

/// The same for one that has to be there: without it, the error of Python.
pub(crate) fn required(place: &Path, limit: u64) -> Found<Vec<u8>> {
    read(place, limit)?.ok_or_else(|| os_error(&Errno::NOENT.into(), place))
}

pub(crate) fn known(look: io::Result<Metadata>, place: &Path) -> Found<Option<Metadata>> {
    match look {
        Ok(found) => Ok(Some(found)),
        Err(error) if error.kind() == io::ErrorKind::NotFound => Ok(None),
        Err(error) if error.raw_os_error().is_none() => wrong(format!("{error}: {}", named(place))),
        Err(error) => Err(os_error(&error, place)),
    }
}

/// Whether nobody replaced nor wrote a file between two looks.
pub(crate) fn same(a: &Metadata, b: &Metadata) -> bool {
    a.dev() == b.dev() && a.ino() == b.ino() && a.len() == b.len() && a.mtime() == b.mtime() && a.mtime_nsec() == b.mtime_nsec()
}

/// Without `follow`, a link is no regular file.
pub(crate) fn read_as(
    place: &Path,
    follow: bool,
    limit: u64,
    take: impl FnOnce(&mut File, u64) -> io::Result<Vec<u8>>,
) -> Found<Option<Vec<u8>>> {
    let look = if follow { seen } else { entry };
    let Some(before) = look(place)? else { return Ok(None) };
    let refused = |why: &str| Err(Trouble::Refused(format!("{} is {why}", named(place))));
    if before.is_dir() {
        return Err(os_error(&Errno::ISDIR.into(), place));
    }
    if !before.is_file() {
        return refused("not a regular file");
    }
    if before.len() > limit {
        return refused(&format!("larger than {limit} bytes"));
    }
    let changed = || Trouble::Late(format!("{} changed while it was being read", named(place)));
    let failed = |error: io::Error| match os_error(&error, place) {
        Trouble::Missing(_) => changed(),
        other => other,
    };
    // What took its place meanwhile can be a pipe, which is opened without waiting for who writes in it.
    let link = if follow { OFlags::empty() } else { OFlags::NOFOLLOW };
    let flags = (link | OFlags::NONBLOCK | OFlags::NOCTTY).bits() as i32;
    let mut file = OpenOptions::new().read(true).custom_flags(flags).open(place).map_err(failed)?;
    let said = take(&mut file, before.len().saturating_add(1)).map_err(failed)?;
    let after = file.metadata().map_err(failed)?;
    let here = look(place)?;
    if said.len() as u64 != before.len() || !same(&before, &after) || !here.is_some_and(|here| same(&before, &here)) {
        return Err(changed());
    }
    Ok(Some(said))
}

#[cfg(test)]
#[path = "../tests/unit/look.rs"]
mod tests;
