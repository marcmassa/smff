//! A file of a project that nobody has to trust, and its mark. No link is followed. A name is relative to the project.
use std::fs::File;
use std::io::Read;
use std::os::unix::fs::PermissionsExt;

use base::digest::sha256;
use base::files::LIST;
use base::text::path;
use kernel::safe_fs::{Name, folder_of};
use rustix::fs::{Mode, OFlags, openat};

const OPEN: OFlags = OFlags::NOFOLLOW.union(OFlags::CLOEXEC);

/// What is read of a file: its bytes and its mode.
pub type Content = (Vec<u8>, u32);

/// A regular file of at most 8 MB, with no link in its path; None of anything else. No pipe is waited for.
pub fn get(root: &str, name: &str) -> Option<Content> {
    let (folder, last) = folder_of(&path(root), &Name::new(name).ok()?, false).ok()?;
    let file = File::from(openat(&folder, &last, OPEN | OFlags::RDONLY | OFlags::NONBLOCK, Mode::empty()).ok()?);
    let info = file.metadata().ok().filter(|info| info.is_file())?;
    let mut said = Vec::new();
    file.take(LIST + 1).read_to_end(&mut said).ok()?;
    (said.len() as u64 <= LIST).then(|| (said, info.permissions().mode()))
}

/// The digest of its bytes, and ` x` when it can be run.
pub fn mark((said, mode): &Content) -> String {
    sha256(said) + if mode & 0o111 == 0 { "" } else { " x" }
}
