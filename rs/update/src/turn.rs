//! One update at a time in a project, also with the Python. The inventory is read in the turn of who will change it.
use crate::data::*;
use crate::plan::no_inventory;
use std::os::fd::OwnedFd;

use rustix::fs::{FlockOperation, Mode, OFlags, flock, open};
use rustix::io::{Errno, retry_on_intr};

pub struct Turn(OwnedFd);

impl Turn {
    /// It does not wait. A disk without locks goes on.
    pub fn take(root: &Path) -> Found<Self> {
        let flags = OFlags::RDONLY | OFlags::DIRECTORY | OFlags::NOFOLLOW | OFlags::CLOEXEC;
        let folder = match open(root.join(".harness"), flags, Mode::empty()) {
            Ok(folder) => folder,
            Err(Errno::NOENT) => return no_inventory(),
            Err(Errno::LOOP | Errno::NOTDIR | Errno::MLINK) => return wrong(".harness must be a folder, and not a link"),
            Err(error) => return refuse!(".harness cannot be opened: {}", base::error::words(&error.into())),
        };
        match retry_on_intr(|| flock(&folder, FlockOperation::NonBlockingLockExclusive)) {
            Err(Errno::WOULDBLOCK) => wrong("another update of this project is running; try again when it ends"),
            _ => Ok(Self(folder)),
        }
    }
}

impl Drop for Turn {
    fn drop(&mut self) {
        // For all that have it: closing ours would wait for what somebody left running.
        let _ = retry_on_intr(|| flock(&self.0, FlockOperation::Unlock));
    }
}
