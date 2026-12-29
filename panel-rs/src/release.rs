//! One private, sealed export per commit, shared with the Python panel.
//! Publish by rename while holding the same directory lock as Python.
use std::env;
use std::fs::{self, File, OpenOptions};
use std::hash::{DefaultHasher, Hash, Hasher};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant, SystemTime};

use crate::digest::sha256;
use crate::events::is_commit;
use crate::files::{join, mark_of, read_bytes, real};
use crate::inventory;
use crate::refs::Id;
use crate::secret::token;
use crate::text::{from_os, path, quoted};
use crate::trouble::{Found, wrong};

const UNUSED: Duration = Duration::from_secs(24 * 3600);
const RETRY: Duration = Duration::from_secs(60);
const LIMIT: u64 = 20_000_000;

fn base() -> Found<PathBuf> {
    let cache = env::var_os("XDG_CACHE_HOME")
        .map(PathBuf::from)
        .filter(|p| p.is_absolute())
        .or_else(|| env::home_dir().map(|p| p.join(".cache")))
        .ok_or_else(|| crate::error::Trouble::Other("cannot locate the cache".into()))?;
    Ok(cache.join("smff/releases"))
}

fn directory(folder: &Path) -> std::io::Result<File> {
    let mut how = OpenOptions::new();
    #[cfg(unix)]
    {
        use rustix::fs::OFlags;
        use std::os::unix::fs::OpenOptionsExt;
        how.custom_flags((OFlags::NOFOLLOW | OFlags::DIRECTORY).bits() as i32);
    }
    how.read(true).open(folder)
}

fn private(folder: &Path, parents: bool) -> Found<()> {
    let mut make = fs::DirBuilder::new();
    #[cfg(unix)]
    std::os::unix::fs::DirBuilderExt::mode(&mut make, 0o700);
    make.recursive(parents).create(folder)?;
    Ok(())
}

fn lock(base: &Path, stopped: &AtomicBool) -> Found<File> {
    let bad = || format!("{} is not a folder of yours", base.display());
    if base.is_symlink() || base.parent().is_some_and(Path::is_symlink) {
        return wrong(bad());
    }
    private(base, true)?;
    let file = directory(base)?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::{MetadataExt, PermissionsExt};
        if file.metadata()?.uid() != rustix::process::getuid().as_raw() {
            return wrong(bad());
        }
        file.set_permissions(fs::Permissions::from_mode(0o700))?;
    }
    let began = Instant::now();
    loop {
        if stopped.load(Ordering::Acquire) || began.elapsed() > Duration::from_secs(310) {
            return wrong("stopped waiting for a framework release");
        }
        match file.try_lock() {
            Ok(()) => return Ok(file),
            Err(fs::TryLockError::WouldBlock) => std::thread::sleep(Duration::from_millis(25)),
            Err(fs::TryLockError::Error(e)) => return Err(e.into()),
        }
    }
}

struct Entry {
    name: String,
    metadata: fs::Metadata,
}

/// os.walk visits a directory's files (including links to directories)
/// before its subdirectories. Both groups are sorted independently.
fn each(root: &Path, relative: &str, entries: &mut Vec<Entry>) -> Found<()> {
    let mut files = Vec::new();
    let mut folders = Vec::new();
    for child in fs::read_dir(root.join(path(relative)))? {
        let child = child?;
        let name = join(relative, &from_os(&child.file_name()));
        let metadata = fs::symlink_metadata(child.path())?;
        if metadata.is_dir() {
            folders.push(name);
        } else {
            if metadata.len() > LIMIT || !(metadata.is_file() || metadata.is_symlink()) {
                return wrong("the release has an unexpected file");
            }
            files.push(Entry { name, metadata });
        }
    }
    files.sort_unstable_by(|a, b| a.name.cmp(&b.name));
    entries.extend(files);
    folders.sort_unstable();
    for folder in folders {
        each(root, &folder, entries)?;
    }
    Ok(())
}

#[cfg(unix)]
fn mode(meta: &fs::Metadata) -> u32 {
    std::os::unix::fs::MetadataExt::mode(meta)
}

#[cfg(not(unix))]
fn mode(_: &fs::Metadata) -> u32 {
    0o100644
}

/// SHA-256 of Python's repr of [(relative name, st_mode, digest or link destination)].
fn seal(release: &Path, entries: &[Entry]) -> Found<String> {
    use std::fmt::Write;
    let root = real(&from_os(release.as_os_str()));
    let mut text = String::from("[");
    for entry in entries {
        let name = join(&root, &entry.name);
        let value = if entry.metadata.is_symlink() {
            from_os(fs::read_link(path(&name))?.as_os_str())
        } else {
            sha256(&read_bytes(&name, LIMIT, std::slice::from_ref(&root))?)
        };
        if text.len() > 1 {
            text.push_str(", ");
        }
        write!(text, "({}, {}, {})", quoted(&entry.name), mode(&entry.metadata), quoted(&value)).unwrap();
    }
    text.push(']');
    Ok(sha256(text.as_bytes()))
}

#[derive(Default)]
struct Seal {
    digest: String,
    look: Option<u64>,
}

impl Seal {
    fn whole(&mut self, folder: &Path) -> Found<bool> {
        let place = directory(folder)?;
        let release = folder.join("release");
        let _dir = directory(&release)?;
        let mut entries = Vec::new();
        each(&release, "", &mut entries)?;
        let mut hash = DefaultHasher::new();
        for entry in &entries {
            (&entry.name, mode(&entry.metadata), mark_of(&entry.metadata)).hash(&mut hash);
        }
        let look = hash.finish();
        let root = real(&from_os(folder.as_os_str()));
        let file = join(&root, "seal");
        if path(&file).is_symlink() {
            return Ok(false);
        }
        let bytes = read_bytes(&file, 100, &[root])?;
        if !self.digest.is_empty() && self.digest.as_bytes() != bytes {
            return Ok(false);
        }
        if self.look != Some(look) {
            let digest = seal(&release, &entries)?;
            if digest.as_bytes() != bytes {
                return Ok(false);
            }
            self.digest = digest;
            self.look = Some(look);
        }
        place.set_modified(SystemTime::now())?;
        Ok(true)
    }
}

fn discard(folder: &Path) -> Found<()> {
    if !folder.try_exists()? && !folder.is_symlink() {
        return Ok(());
    }
    let aside = folder.with_file_name(format!(".old.{}", token(12)?));
    fs::rename(folder, &aside)?;
    if aside.is_symlink() || !aside.is_dir() {
        let _ = fs::remove_file(aside);
    } else {
        let _ = fs::remove_dir_all(aside);
    }
    Ok(())
}

fn busy() -> bool {
    let turns = path(&crate::list::path()).with_file_name("turns");
    let Ok(items) = fs::read_dir(turns) else { return false };
    items.flatten().any(|item| crate::held::held(&from_os(item.path().as_os_str())))
}

fn clean(base: &Path, commit: &str) {
    if busy() {
        return;
    }
    let Ok(items) = fs::read_dir(base) else { return };
    for item in items.flatten() {
        let name = from_os(&item.file_name());
        if name != commit
            && (is_commit(&name) || name.starts_with(".new-") || name.starts_with(".old."))
            && let Ok(at) = fs::symlink_metadata(item.path()).and_then(|meta| meta.modified())
            && at.elapsed().is_ok_and(|age| age > UNUSED)
        {
            let _ = discard(&item.path());
        }
    }
}

struct Staging(PathBuf);

impl Drop for Staging {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

pub(super) struct Made {
    pub commit: Id,
    pub folder: String,
    pub paths: Result<Vec<String>, String>,
    at: Instant,
    seal: Seal,
}

impl Made {
    pub fn release(&self) -> String {
        join(&self.folder, "release")
    }

    pub fn stands(&mut self, commit: &Id) -> bool {
        &self.commit == commit
            && match &self.paths {
                Err(_) => self.at.elapsed() < RETRY,
                Ok(_) => self.seal.whole(&path(&self.folder)).unwrap_or(false),
            }
    }

    pub fn new(
        commit: Id,
        checkout: &str,
        stopped: &AtomicBool,
        previous: Option<&Self>,
        export: impl FnOnce(&str) -> Found<()>,
    ) -> Self {
        let mut seal = Seal::default();
        if let Some(last) = previous.filter(|last| last.commit == commit) {
            seal.digest.clone_from(&last.seal.digest);
        }
        let mut made = Self { commit, folder: String::new(), paths: Ok(vec![]), at: Instant::now(), seal };
        made.paths = made.obtain(checkout, stopped, export).map_err(|why| why.why());
        made.at = Instant::now();
        made
    }

    fn obtain(&mut self, checkout: &str, stopped: &AtomicBool, export: impl FnOnce(&str) -> Found<()>) -> Found<Vec<String>> {
        if !is_commit(&self.commit) {
            return wrong("the checkout has no main line");
        }
        let base = base()?;
        let _lock = lock(&base, stopped)?;
        let folder = base.join(&*self.commit);
        self.folder = from_os(folder.as_os_str());
        if !self.seal.whole(&folder).unwrap_or(false) {
            let place = base.join(format!(".new-{}", token(12)?));
            private(&place, false)?;
            let staging = Staging(place);
            export(&real(&from_os(staging.0.as_os_str())))?;
            fs::remove_dir_all(staging.0.join("source"))?;
            let release = staging.0.join("release");
            let _dir = directory(&release)?;
            let mut entries = Vec::new();
            each(&release, "", &mut entries)?;
            self.seal.digest = seal(&release, &entries)?;
            fs::write(staging.0.join("seal"), &self.seal.digest)?;
            discard(&folder)?;
            fs::rename(&staging.0, &folder)?;
            if !self.seal.whole(&folder)? {
                return wrong("its release changes while it is made");
            }
        }
        clean(&base, &self.commit);
        inventory::load(&self.release(), checkout)?
            .map(|record| record.files.into_keys().collect())
            .ok_or_else(|| crate::error::Trouble::Other("the release has no record of its files".into()))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn failed_exports_wait_one_minute_only_for_the_same_commit() {
        let commit: Id = "a".repeat(40).into();
        let mut failed = Made {
            commit: commit.clone(),
            folder: String::new(),
            paths: Err("broken".into()),
            at: Instant::now(),
            seal: Seal::default(),
        };
        assert!(failed.stands(&commit));
        assert!(!failed.stands(&"b".repeat(40).into()));
        failed.at -= RETRY;
        assert!(!failed.stands(&commit));
    }
}
