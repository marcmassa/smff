//! Compare Git's effective settings with each applicable pre-order snapshot.
//! A missing note proves nothing. Git disables drivers independently of this check.
use std::collections::{BTreeSet, HashSet};
use std::io::ErrorKind;
use std::path::{Path, PathBuf};

use crate::error::{Found, Trouble, wrong};
use crate::files::{LIST, listing, read_bytes, real};
use crate::json::{Value, parse_bytes};
use crate::text::{from_os, from_system, path, visible};

/// Read a pointer file, relative to its containing directory. Do not follow
/// symlinks or wait for a pipe, even in a linked worktree's administration area.
pub fn pointer(file: &Path, prefix: &str) -> Found<PathBuf> {
    let dir = file.parent().ok_or_else(|| Trouble::Other("missing Git directory".into()))?;
    if !file.symlink_metadata()?.is_file() {
        return wrong("invalid Git pointer");
    }
    let bytes = read_bytes(&from_os(file.as_os_str()), 65536, &[real(&from_os(dir.as_os_str()))])?;
    let text = from_system(&bytes);
    let Some(value) = text.trim_end_matches(['\n', '\r']).strip_prefix(prefix).filter(|s| !s.is_empty() && !s.contains('\0'))
    else {
        return wrong("invalid Git pointer");
    };
    Ok(dir.join(path(value)))
}

fn canonical(file: &Path) -> PathBuf {
    path(&real(&from_os(file.as_os_str())))
}

fn children(dir: &Path) -> Found<Vec<PathBuf>> {
    match dir.symlink_metadata() {
        Err(err) if err.kind() == ErrorKind::NotFound => return Ok(Vec::new()),
        Err(err) => return Err(err.into()),
        Ok(meta) if !meta.is_dir() => return wrong("expected a directory, without a link"),
        Ok(_) => (),
    }
    let mut found: Vec<_> = listing(&canonical(dir))?.into_iter().map(|name| dir.join(name)).collect();
    found.sort_unstable();
    Ok(found)
}

/// The shared folder of a .git.
pub type Common = fn(&Path) -> Found<PathBuf>;

// Preflight Git's own pointers and local settings before even "git config".
pub(crate) fn common(git: &Path) -> Found<PathBuf> {
    let admin = if git.symlink_metadata()?.is_dir() { git.to_owned() } else { pointer(git, "gitdir: ")? };
    let file = admin.join("commondir");
    let common = match file.symlink_metadata() {
        Err(e) if e.kind() == ErrorKind::NotFound => admin.clone(),
        _ => pointer(&file, "")?,
    };
    for file in [common.join("config"), admin.join("config.worktree"), admin.join("HEAD")] {
        match file.symlink_metadata() {
            Err(e) if e.kind() == ErrorKind::NotFound => (),
            Ok(m) if m.is_file() => (),
            _ => return wrong("cannot read Git settings safely"),
        }
    }
    Ok(canonical(&common))
}

pub(crate) fn same(a: &Path, b: &Path) -> bool {
    #[cfg(unix)]
    if let (Ok(x), Ok(y)) = (a.metadata(), b.metadata()) {
        use std::os::unix::fs::MetadataExt;
        return (x.dev(), x.ino()) == (y.dev(), y.ino());
    }
    a == b || canonical(a) == canonical(b)
}

/// Discover copies from the filesystem alone. An order can create a new
/// worktree after recording the original list, or replace its own .git.
pub fn copies(root: &str, common: Common) -> Found<HashSet<PathBuf>> {
    let folder = path(&real(root));
    let mut found = HashSet::from([folder.clone()]);
    for parent in folder.ancestors() {
        let git = parent.join(".git");
        if !git.try_exists()? {
            continue;
        }
        found.insert(parent.to_owned());
        let common = common(&git)?;
        let main = if common.ends_with(".git") { common.parent().unwrap_or(&common) } else { &common };
        found.insert(main.to_owned());
        for entry in children(&common.join("worktrees"))? {
            if !entry.symlink_metadata()?.is_dir() {
                return wrong("invalid worktree directory");
            }
            let file = entry.join("gitdir");
            if file.try_exists()? {
                let git = pointer(&file, "")?;
                if let Some(tree) = git.parent() {
                    found.insert(canonical(tree));
                }
            }
        }
        break;
    }
    Ok(found)
}

fn strings<'a>(note: &'a Value, name: &str) -> Option<Vec<&'a str>> {
    note.get(name)?.list()?.iter().map(|one| one.text().filter(|s| !s.is_empty() && !s.contains('\0'))).collect()
}

fn compare(note: &Value, copies: &HashSet<PathBuf>, records: &[String]) -> Found<()> {
    let Some(folders) = strings(note, "folders") else {
        return wrong("unrecognized order note");
    };
    if folders.is_empty() || folders.iter().any(|name| !path(name).is_absolute()) {
        return wrong("invalid order folders");
    }
    if !folders.iter().any(|folder| copies.iter().any(|copy| same(copy, &path(folder)))) {
        return Ok(());
    }
    let Some(runs) = strings(note, "runs") else { return wrong("invalid order settings") };
    let old: HashSet<_> = runs.into_iter().collect();
    let new: BTreeSet<_> = records
        .iter()
        .filter(|record| !old.contains(record.as_str()))
        .map(|record| visible(record.split('\n').next().unwrap(), false))
        .collect();
    if !new.is_empty() {
        return wrong(format!(
            "Git would run {}, set since an order or a talk began, so it is not asked",
            new.into_iter().collect::<Vec<_>>().join(", ")
        ));
    }
    Ok(())
}

fn refused(file: &Path, why: Trouble) -> Trouble {
    let name = visible(&from_os(file.as_os_str()), false);
    Trouble::Refused(format!("{why}. If that was you, delete {name} once the order or talk is over"))
}

/// Location of the shared order snapshots.
pub fn notes() -> Found<PathBuf> {
    let Some(cache) = std::env::var_os("XDG_CACHE_HOME")
        .filter(|s| !s.is_empty())
        .map(PathBuf::from)
        .or_else(|| std::env::home_dir().map(|path| path.join(".cache")))
    else {
        return wrong("cannot locate order notes");
    };
    Ok(cache.join("harness-verify/runs"))
}

pub fn listed(dir: &Path) -> Found<Vec<PathBuf>> {
    let mut entries = children(dir).map_err(|why| refused(dir, why))?;
    entries.retain(|file| file.file_name().is_some_and(|name| matches!(name.as_encoded_bytes(), [b'o' | b't', b'-', ..])));
    Ok(entries)
}

/// A cached result cannot stand in for a check while there are notes.
pub fn pending(dir: &Path) -> Found<bool> {
    Ok(!listed(dir)?.is_empty())
}

pub fn check(dir: &Path, root: &str, records: &[String]) -> Found<()> {
    check_with(dir, root, records, Err)
}

pub(crate) fn check_with(dir: &Path, root: &str, records: &[String], decide: impl FnMut(Trouble) -> Found<()>) -> Found<()> {
    check_listed(dir, root, records, listed(dir)?, common, decide)
}

/// The same, with what `listed` gave.
pub fn check_listed(
    dir: &Path,
    root: &str,
    records: &[String],
    notes: Vec<PathBuf>,
    common: Common,
    mut decide: impl FnMut(Trouble) -> Found<()>,
) -> Found<()> {
    let Some(first) = notes.first() else { return Ok(()) };
    let copies = copies(root, common).map_err(|why| refused(first, why))?;
    let roots = [real(&from_os(dir.as_os_str()))];
    for file in notes {
        let read = || {
            if !file.symlink_metadata()?.is_file() {
                return wrong("invalid order note");
            }
            Ok(parse_bytes(&read_bytes(&from_os(file.as_os_str()), LIST, &roots)?))
        };
        match read() {
            Ok(Some(note)) => compare(&note, &copies, records),
            Ok(None) => {
                decide(refused(&file, Trouble::Other("incomplete order note".into())))?;
                continue;
            }
            Err(Trouble::Missing(_)) => continue, // the order ended
            Err(why) => Err(why),
        }
        .map_err(|why| refused(&file, why))?;
    }
    Ok(())
}

#[cfg(all(test, unix))]
#[path = "../tests/unit/order_guard.rs"]
mod tests;
