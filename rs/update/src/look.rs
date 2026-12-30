//! How a file of a project is, by its content. No link is followed, and what cannot be looked at is an error: never "not there".
use crate::data::*;
use std::fs;
use std::os::unix::fs::PermissionsExt;

use kernel::safe_fs::{self, Name};

// The panel reads these words.
pub const LINK: &str = "symlink in path";
const PARENT: &str = "parent is not a directory";
const NO_FILE: &str = "not a regular file";

#[derive(Clone, Debug, PartialEq)]
pub enum State {
    Absent,
    File(String),
    /// Why it is neither read nor written.
    Blocked(&'static str),
}

#[derive(Clone, Debug, PartialEq)]
pub struct Piece {
    pub bytes: Vec<u8>,
    pub mode: u32,
}

pub fn state(root: &Path, name: &str) -> Found<State> {
    for end in name.match_indices('/').map(|(place, _)| place).chain([name.len()]) {
        let Some(found) = there(root, &name[..end])? else { return Ok(State::Absent) };
        let last = end == name.len();
        let why = if found.is_symlink() {
            LINK
        } else if !last && !found.is_dir() {
            PARENT
        } else if last && !found.is_file() {
            NO_FILE
        } else {
            continue;
        };
        return Ok(State::Blocked(why));
    }
    Ok(bytes(root, name)?.map_or(State::Absent, |said| State::File(sha256(&said))))
}

/// Before the target of a link, in the state of a file in a journal.
pub const LINKS: &str = "link:";

/// The state of a file as a journal has it: its digest, or None when it is not there. The other is why it is not touched. With `links`,
/// as for what a render wrote, one that is a link itself has as its state where it goes.
pub fn mark(root: &Path, name: &str, links: bool) -> Found<Result<Option<String>, &'static str>> {
    Ok(match state(root, name)? {
        State::Absent => Ok(None),
        State::File(digest) => Ok(Some(digest)),
        State::Blocked(LINK) if links => {
            let below = match name.rsplit_once('/') {
                Some((folder, _)) => state(root, folder)? != State::Blocked(NO_FILE),
                None => false,
            };
            match fs::read_link(root.join(path(name))) {
                Ok(target) if !below => Ok(Some(format!("{LINKS}{}", from_os(target.as_os_str())))),
                _ => Err(LINK),
            }
        }
        State::Blocked(why) => Err(why),
    })
}

/// The whole file, with no limit of size; an error for a link.
pub fn bytes(root: &Path, name: &str) -> Found<Option<Vec<u8>>> {
    safe_fs::read(root, &Name::new(name)?, None).map_err(|error| match error {
        Trouble::Late(why) => Trouble::Late(why),
        error => Trouble::Other(format!("{name} cannot be read: {error}")),
    })
}

pub fn piece(root: &Path, name: &str) -> Found<Option<Piece>> {
    let Some(bytes) = bytes(root, name)? else { return Ok(None) };
    let found = there(root, name)?;
    Ok(found.map(|found| Piece { bytes, mode: found.permissions().mode() & 0o777 }))
}
