//! Shared with check_resources.py. A different temporary directory or uid would admit two deliveries at once.
use std::collections::hash_map::RandomState;
use std::env;
use std::fs::{self, DirBuilder, OpenOptions};
use std::hash::BuildHasher;
use std::io::{self, Write};
use std::os::unix::fs::{DirBuilderExt, MetadataExt, OpenOptionsExt};
use std::path::{Component, PathBuf};
use std::time::Duration;

use base::error::{Found, wrong};
use kernel::python::os_error;

pub const SESSION: &str = "HARNESS_CHECK_SESSION";
pub const WAITED: &str = "HARNESS_CHECK_WAITED";

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Pool {
    Checks,
    /// A turn of `Checks` for the hook of an edit, which waits only a moment.
    Now,
    Verify,
}

impl Pool {
    /// Only the outer delivery reads this setting. A phase takes a checks slot.
    pub fn configured() -> Found<Self> {
        match env::var("HARNESS_CHECK_POOL").as_deref() {
            Ok("checks") | Err(env::VarError::NotPresent) => Ok(Self::Checks),
            Ok("verify") => Ok(Self::Verify),
            _ => wrong("HARNESS_CHECK_POOL must be one of checks, verify"),
        }
    }

    pub fn name(self) -> &'static str {
        match self {
            Self::Checks | Self::Now => "checks",
            Self::Verify => "verify",
        }
    }

    /// verify.py sets the child's default to this maximum only when the caller supplied no wait.
    pub fn wait_limit(self) -> u64 {
        match self {
            Self::Checks | Self::Now => 120,
            Self::Verify => 6 * 3600,
        }
    }

    /// Admission itself defaults to 120 seconds in both pools. Invalid overrides fail before taking a slot.
    pub fn wait(self) -> Found<Duration> {
        let wait = setting("CHECK_WAIT_SECONDS", 120, self.wait_limit())?;
        Ok(Duration::from_secs(if self == Self::Now { wait.min(2) } else { wait }))
    }
}

/// Also used by turns for RSS and CPU, with the machine's budget as both default and ceiling.
pub fn setting(name: &str, default: u64, maximum: u64) -> Found<u64> {
    let key = format!("HARNESS_{name}");
    let Some(value) = env::var_os(&key) else { return Ok(default) };
    if let Some(n) = value.to_str().filter(|s| s.bytes().all(|b| b.is_ascii_digit())).and_then(|s| s.parse().ok())
        && (1..=maximum).contains(&n)
    {
        return Ok(n);
    }
    wrong(format!("{key} must be an integer in 1..{maximum}"))
}

// tempfile.gettempdir tests a write, even if an old lock folder is already usable. Fall back only at this step.
fn temporary() -> Found<PathBuf> {
    let configured = ["TMPDIR", "TEMP", "TMP"].into_iter().filter_map(env::var_os).filter(|s| !s.is_empty()).map(PathBuf::from);
    let usual = ["/tmp", "/var/tmp", "/usr/tmp", "."].map(PathBuf::from);
    for place in configured.chain(usual) {
        let Ok(absolute) = std::path::absolute(place) else { continue };
        // Python uses abspath before testing a candidate. Resolving symlinks first can select a different pool.
        let mut place = PathBuf::new();
        for component in absolute.components() {
            if component == Component::ParentDir {
                place.pop();
            } else {
                place.push(component);
            }
        }
        for _ in 0..100 {
            let path = place.join(format!(".smff-{:016x}", RandomState::new().hash_one(())));
            let mut file = match OpenOptions::new().write(true).create_new(true).mode(0o600).open(&path) {
                Ok(file) => file,
                Err(error) if error.kind() == io::ErrorKind::AlreadyExists => continue,
                Err(_) => break,
            };
            let wrote = file.write_all(b"blat");
            drop(file);
            if fs::remove_file(&path).is_ok() && wrote.is_ok() {
                return Ok(place);
            }
            break;
        }
    }
    wrong("No usable temporary directory found for check locks")
}

/// A link, another owner or any access for group or others refuses the run. Never repair or switch pools on error.
pub fn lock_folder() -> Found<PathBuf> {
    let uid = rustix::process::getuid().as_raw();
    let folder = temporary()?.join(format!("harness-checks-{uid}"));
    private_folder(folder, uid)
}

#[expect(clippy::disallowed_methods, reason = "any error of these looks refuses the folder, with the words of Python")]
fn private_folder(folder: PathBuf, uid: u32) -> Found<PathBuf> {
    if let Err(error) = DirBuilder::new().mode(0o700).create(&folder) {
        // pathlib's exist_ok accepts a directory (including a link to one). The lstat below rejects links.
        if error.kind() != io::ErrorKind::AlreadyExists || !fs::metadata(&folder).is_ok_and(|entry| entry.is_dir()) {
            return Err(os_error(&error, &folder));
        }
    }
    let metadata = fs::symlink_metadata(&folder).map_err(|error| os_error(&error, &folder))?;
    if !metadata.is_dir() || metadata.uid() != uid || metadata.mode() & 0o077 != 0 {
        return wrong(format!("unsafe check lock directory: {}", base::text::from_os(folder.as_os_str())));
    }
    Ok(folder)
}

#[test]
fn private_mode_does_not_authorize_another_owner() {
    let uid = rustix::process::getuid().as_raw();
    let folder = temporary().unwrap().join(format!("owner-{:016x}", RandomState::new().hash_one(())));
    let ours = private_folder(folder.clone(), uid).unwrap();
    let other = private_folder(ours.clone(), uid ^ 1);
    fs::remove_dir(&ours).unwrap();
    assert!(other.unwrap_err().said().contains("unsafe check lock directory"));
}
