//! The temporary folder: of this user only, and gone at the end, however that comes.
use std::fs::{self, File};
use std::io::ErrorKind;
use std::os::unix::fs::{DirBuilderExt, MetadataExt};
use std::path::{Path, PathBuf};
use std::process::id;
use std::sync::{Mutex, PoisonError};
use std::thread;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use base::error::Found;
use kernel::git_state::process_start;

const NAME: &str = "smff-changes-";
/// A file that the process holds locked: the system frees it when the process is gone, whatever ended it. It says whose folder it is.
const MARK: &str = "smff-changes";
const SAID: &str = "A temporary folder of `smff changes`. The next one deletes it.\n";
/// The mark, until it is locked.
const NEW: &str = "new";
/// The folders of this process, for `leave`.
static ALL: Mutex<Vec<PathBuf>> = Mutex::new(Vec::new());

/// The folder is deleted when this goes.
pub struct Place {
    pub folder: PathBuf,
    _mark: File,
}

impl Place {
    /// A folder that only this user can read. It fails if somebody has its name.
    pub fn new() -> Found<Self> {
        let now = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_nanos();
        let over = std::env::temp_dir().canonicalize()?;
        let folder = over.join(format!("{NAME}{}-{now}", id()));
        let mut all = ALL.lock().unwrap_or_else(PoisonError::into_inner);
        fs::DirBuilder::new().mode(0o700).create(&folder)?;
        all.push(folder.clone());
        let made = mark(&folder).and_then(|mark| Ok((mark, fs::symlink_metadata(&folder)?.uid())));
        let (_mark, user) = match made {
            Ok(made) => made,
            Err(why) => {
                gone(&folder);
                return Err(why);
            }
        };
        clean(&over, user);
        Ok(Self { folder, _mark })
    }
}

impl Drop for Place {
    fn drop(&mut self) {
        // Not at once with `leave`: each one would find that the other deletes, and the process would end between the two.
        let _all = ALL.lock().unwrap_or_else(PoisonError::into_inner);
        gone(&self.folder); // the next one empties what stays
    }
}

/// It has its name only when it is locked: before, another process would take this one for gone.
fn mark(folder: &Path) -> Found<File> {
    let new = folder.join(NEW);
    fs::write(&new, SAID)?;
    let mark = File::open(&new)?;
    mark.lock()?;
    fs::rename(new, folder.join(MARK))?;
    Ok(mark)
}

/// Deletes a folder, and says whether nothing of it is left. The mark goes last: while something is there, the next one can go on.
fn gone(folder: &Path) -> bool {
    let mut whole = true;
    for one in fs::read_dir(folder).into_iter().flatten().flatten().filter(|one| one.file_name() != MARK) {
        let real = one.file_type().is_ok_and(|kind| kind.is_dir());
        whole &= if real { fs::remove_dir_all(one.path()) } else { fs::remove_file(one.path()) }.is_ok();
    }
    if whole {
        let _ = fs::remove_file(folder.join(MARK));
        let _ = fs::remove_dir(folder);
    }
    !folder.exists()
}

/// Deletes what processes that are gone left, as after a `killall`. What cannot be deleted stays.
fn clean(over: &Path, user: u32) {
    for one in fs::read_dir(over).into_iter().flatten().flatten() {
        let name = one.file_name();
        let numbers = name.to_str().and_then(|name| name.strip_prefix(NAME)?.split_once('-'));
        let number = |said: &str| !said.is_empty() && said.bytes().all(|one| one.is_ascii_digit());
        if let Some((process, _)) = numbers.filter(|(process, at)| number(process) && number(at))
            && let Some(_mark) = left(&one.path(), process, user)
        {
            gone(&one.path()); // the lock is held until then
        }
    }
}

/// The mark of a folder of this user whose process is gone, locked; None for any other folder. One without its mark was cut at its
/// beginning or at its end, and has nothing else: then its number has to be of no process.
fn left(folder: &Path, process: &str, user: u32) -> Option<Option<File>> {
    let said = fs::symlink_metadata(folder).ok()?;
    if !said.is_dir() || said.uid() != user || said.mode() & 0o077 != 0 {
        return None;
    }
    let mark = folder.join(MARK);
    match fs::symlink_metadata(&mark) {
        Ok(said) if said.is_file() && said.len() == SAID.len() as u64 => {
            let whole = fs::read(&mark).ok()? == SAID.as_bytes();
            let mark = File::open(mark).ok()?;
            (whole && mark.try_lock().is_ok()).then_some(Some(mark))
        }
        Err(why) if why.kind() == ErrorKind::NotFound => {
            let bare = fs::read_dir(folder).ok()?.all(|one| one.is_ok_and(|one| one.file_name() == NEW));
            let alive = |number| Some(process_start(number).ok()?.is_some()); // not known is not ended
            (bare && alive(id().into())? && !alive(process.parse().ok()?)?).then_some(None)
        }
        _ => None,
    }
}

/// Deletes the folders of this process, which ends now: from here on nobody gets a new one. A thread can still be writing a file.
pub fn leave() {
    let all = ALL.lock().unwrap_or_else(PoisonError::into_inner);
    for _ in 0..20 {
        // Each one, also after one that stays.
        if all.iter().filter(|folder| !gone(folder)).count() == 0 {
            break;
        }
        thread::sleep(Duration::from_millis(20));
    }
    std::mem::forget(all);
}

#[cfg(test)]
#[path = "../tests/unit/place.rs"]
mod tests;
