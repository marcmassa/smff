//! How a render writes. Each folder is opened below the one before without following a link, so a link that somebody puts there
//! meanwhile takes nothing out of the project.
use std::fs::File;
use std::hash::{BuildHasher, RandomState};
use std::io::Write;
use std::os::fd::OwnedFd;
use std::path::Path;

use base::error::{Found, Trouble, words, wrong};
use base::text::path;
use kernel::python::os_error;
use kernel::safe_fs::{self, Name, folder_of};
use rustix::fs::{
    Access, AtFlags, FileType, FlockOperation, Mode, OFlags, accessat, fchmod, flock, fsync, open, openat, renameat, statat,
    unlinkat,
};
use rustix::io::{Errno, retry_on_intr};

use crate::project::folder;

const ASIDE: &str = ".harness/cleaned";
const OPEN: OFlags = OFlags::NOFOLLOW.union(OFlags::CLOEXEC).union(OFlags::WRONLY);

/// The turn to write in a project. What writes asks for one, so who has it passes it on and never waits for itself.
pub struct Lock {
    /// The folder of the project, without links.
    pub place: String,
    /// Who has it keeps a copy of all that a render changes, so nothing is moved aside.
    pub copied: bool,
    _folder: OwnedFd,
}

/// One render or `clean` at a time in a project, also with the Python: the lock is on its folder, and ends with what this gives. It
/// waits with no limit; a disk without locks goes on.
pub fn lock(place: &str) -> Found<Lock> {
    let place = folder(place)?;
    let root = path(&place);
    let folder = open(&root, OFlags::RDONLY | OFlags::DIRECTORY | OFlags::CLOEXEC, Mode::empty())
        .map_err(|error| os_error(&error.into(), &root))?;
    let _ = retry_on_intr(|| flock(&folder, FlockOperation::LockExclusive));
    Ok(Lock { place, copied: false, _folder: folder })
}

/// The file whole, or the one of before. Its mode stays. Its temporary name is the one that update cleans after a cut.
pub fn publish(root: &Path, name: &str, content: &[u8]) -> Found<()> {
    let failed = |why: String| Trouble::Other(format!("cannot write {name}: {why}"));
    let error = |error: Errno| failed(words(&error.into()));
    let (folder, last) = folder_of(root, &Name::new(name)?, true).map_err(|error| failed(error.to_string()))?;
    let now = match statat(&folder, &last, AtFlags::SYMLINK_NOFOLLOW) {
        Ok(now) => Some(now),
        Err(Errno::NOENT) => None,
        Err(why) => return Err(error(why)),
    };
    if let Some(now) = &now {
        if FileType::from_raw_mode(now.st_mode) != FileType::RegularFile {
            return Err(failed("it is not a regular file".into()));
        }
        accessat(&folder, &last, Access::WRITE_OK, AtFlags::empty()).map_err(error)?;
        if now.st_nlink > 1 {
            // A new file would leave the other names of this one with the content of before.
            let file = openat(&folder, &last, OPEN | OFlags::TRUNC, Mode::empty()).map_err(error)?;
            return File::from(file).write_all(content).map_err(|why| failed(words(&why)));
        }
    }
    let temporary = format!(".render-{:016x}.tmp", RandomState::new().hash_one(name));
    let mode = Mode::from_raw_mode(if now.is_some() { 0o600 } else { 0o666 });
    let file = openat(&folder, temporary.as_str(), OPEN | OFlags::CREATE | OFlags::EXCL, mode).map_err(error)?;
    let finish = || {
        let mut file = File::from(file);
        file.write_all(content).map_err(|why| failed(words(&why)))?;
        if let Some(now) = &now {
            fchmod(&file, Mode::from_raw_mode(now.st_mode)).map_err(error)?;
        }
        fsync(&file).map_err(error)?;
        renameat(&folder, temporary.as_str(), &folder, &last).map_err(error)
    };
    finish().inspect_err(|_| {
        let _ = unlinkat(&folder, temporary.as_str(), AtFlags::empty());
    })
}

/// Move a file to a name of its own below `.harness/cleaned/`, and say which.
pub fn set_aside(root: &Path, name: &str) -> Found<String> {
    let mut to = format!("{ASIDE}/{name}");
    let mut number = 1;
    while safe_fs::exists(root, &Name::new(&to)?)? {
        number += 1;
        to = format!("{ASIDE}/{name}.{number}");
    }
    let (from, old) = folder_of(root, &Name::new(name)?, false)?;
    let (folder, new) = folder_of(root, &Name::new(&to)?, true)?;
    match renameat(&from, &old, &folder, &new) {
        Ok(()) => Ok(to),
        Err(error) => wrong(format!("{name} cannot be moved to {to}: {}", words(&error.into()))),
    }
}
