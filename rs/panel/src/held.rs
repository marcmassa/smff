//! A writer keeps the lock while waiting for an answer or verifying a tree.
use std::fs::{OpenOptions, TryLockError};

use crate::text::path;

pub(crate) fn held(place: &str) -> bool {
    let mut how = OpenOptions::new();
    how.read(true);
    #[cfg(unix)]
    {
        use rustix::fs::OFlags;
        std::os::unix::fs::OpenOptionsExt::custom_flags(&mut how, (OFlags::NOFOLLOW | OFlags::NONBLOCK).bits() as i32);
    }
    how.open(path(place)).is_ok_and(|file| matches!(file.try_lock_shared(), Err(TryLockError::WouldBlock)))
}
