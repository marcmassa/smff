//! The files of a project that is being created, and its record. No link is followed. A name is relative to the project.
use std::collections::BTreeMap;
use std::fs::{File, Permissions};
use std::io::Write;
use std::os::unix::ffi::OsStrExt;
use std::os::unix::fs::{MetadataExt, PermissionsExt};
use std::path::Path;

use base::error::{Found, Trouble, wrong};
use base::json::{Json, Value, parse_bytes};
use base::text::{from_os, path};
use kernel::python::os_error;
use kernel::safe_fs::{Name, folder_of};
use rustix::fs::{AtFlags, Dir, Mode, OFlags, fsync, mkdirat, openat, renameat, statat, unlinkat};
use rustix::io::Errno;

pub use ::look::files::{Content, get, mark};

use crate::look::Seen;

pub const RECORD: &str = ".git/smff/create.json";
/// What a check keeps for itself.
const CACHE: &str = ".harness/check-cache.json";
const OPEN: OFlags = OFlags::NOFOLLOW.union(OFlags::CLOEXEC);

/// Each name with its mode, but for folders and the folder of Git. What cannot be looked at has no mode, and is of no kind.
pub fn walk(root: &str) -> BTreeMap<String, u32> {
    let (mut found, mut left) = (BTreeMap::new(), vec![String::new()]);
    while let Some(here) = left.pop() {
        let at = |name: &str| if here.is_empty() { name.to_string() } else { format!("{here}/{name}") };
        let mut look = || -> std::io::Result<()> {
            for one in path(root).join(path(&here)).read_dir()? {
                let one = one?;
                let name = at(&from_os(&one.file_name()));
                if !one.file_type()?.is_dir() {
                    found.insert(name, one.metadata()?.mode());
                } else if name != ".git" {
                    left.push(name);
                }
            }
            Ok(())
        };
        if look().is_err() {
            found.insert(here, 0);
        }
    }
    found
}

/// The record of a creation. The error says whether there is none, or it cannot be used.
pub fn load(root: &str) -> Found<Value> {
    if kernel::look::entry(&path(root).join(RECORD))?.is_none() {
        return Err(Trouble::Missing(format!("{root} was not begun with `create`")));
    }
    let said = get(root, RECORD).and_then(|(said, _)| parse_bytes(&said));
    let is_record = |said: &Value| {
        let kind = |name: &str, needed: bool, is: fn(&Value) -> bool| said.get(name).map_or(!needed, is);
        let is_dict = |one: &Value| one.dict().is_some();
        let is_list = |one: &Value| one.list().is_some();
        said.get("version") == Some(&Value::Int(1))
            && kind("words", true, |one| one.text().is_some())
            && kind("files", true, is_dict)
            && kind("git", true, is_list)
            && kind("lines", false, is_list)
            && ["will", "checked", "written"].iter().all(|name| kind(name, false, is_dict))
    };
    said.filter(is_record).ok_or_else(|| Trouble::Other(format!("the record of {root}, {RECORD}, is damaged or cannot be read")))
}

/// The mark of each file of a folder. One that is no regular file of at most 8 MB has none.
pub fn marks(folder: &str) -> Seen {
    let of = |name: String| {
        let found = get(folder, &name).map(|found| mark(&found));
        (name, found)
    };
    walk(folder).into_keys().filter(|name| name != CACHE).map(of).collect()
}

/// Writes a file whole, or leaves it as it was. A cut leaves only what the next one takes away.
pub fn put(root: &str, name: &str, (said, mode): &Content) -> Found<()> {
    let (own, making) = folder_of(&path(root), &Name::new(".git/smff/put")?, false)?;
    let (folder, last) = folder_of(&path(root), &Name::new(name)?, true)?;
    let failed = |error: Errno| os_error(&error.into(), Path::new(name));
    match unlinkat(&own, &making, AtFlags::empty()) {
        Ok(()) | Err(Errno::NOENT) => (),
        Err(error) => return Err(failed(error)),
    }
    let flags = OPEN | OFlags::WRONLY | OFlags::CREATE | OFlags::EXCL;
    let mut file = File::from(openat(&own, &making, flags, Mode::from_raw_mode(0o600)).map_err(failed)?);
    let done = file
        .write_all(said)
        .and_then(|()| file.set_permissions(Permissions::from_mode(mode & 0o777)))
        .and_then(|()| file.sync_all())
        .and_then(|()| renameat(&own, &making, &folder, &last).map_err(Into::into));
    if let Err(error) = done {
        let _ = unlinkat(&own, &making, AtFlags::empty());
        return wrong(format!("{name} cannot be written: {}", base::error::words(&error)));
    }
    fsync(&folder).map_err(failed)
}

/// Writes the record, only for its owner.
pub fn save(root: &str, record: &Value) -> Found<()> {
    let (git, holder) = folder_of(&path(root), &Name::new(".git/smff")?, false)?;
    match mkdirat(&git, &holder, Mode::from_raw_mode(0o700)) {
        Ok(()) | Err(Errno::EXIST) => put(root, RECORD, &(record.to_json().into_bytes(), 0o600)),
        Err(error) => Err(os_error(&error.into(), Path::new(RECORD))),
    }
}

/// On a disk that ignores capitals, gives a file its own name back, and those of its folders.
pub fn named(root: &str, name: &str) -> Found<()> {
    let ends = name.match_indices('/').map(|(at, _)| at).chain([name.len()]);
    for end in ends {
        let Ok((folder, last)) = folder_of(&path(root), &Name::new(&name[..end])?, false) else { return Ok(()) };
        let failed = |error: Errno| os_error(&error.into(), Path::new(name));
        let Ok(same) = statat(&folder, &last, AtFlags::SYMLINK_NOFOLLOW) else { return Ok(()) };
        let mut other = None;
        for one in Dir::read_from(&folder).map_err(failed)? {
            let one = one.map_err(failed)?;
            if one.file_name().to_bytes() == last.as_bytes() {
                other = None;
                break;
            }
            let is = statat(&folder, one.file_name(), AtFlags::SYMLINK_NOFOLLOW);
            if is.is_ok_and(|is| (is.st_dev, is.st_ino) == (same.st_dev, same.st_ino)) {
                other = Some(one.file_name().to_owned());
            }
        }
        if let Some(other) = other {
            renameat(&folder, other, &folder, &last).map_err(failed)?;
        }
    }
    Ok(())
}
