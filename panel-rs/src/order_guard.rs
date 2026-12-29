//! Compare Git's effective settings with each applicable pre-order snapshot.
//! A missing note proves nothing. Git disables drivers independently of this check.
use std::collections::{BTreeSet, HashSet};
use std::fs;
use std::io::ErrorKind;
use std::path::{Path, PathBuf};

use crate::error::{Found, Trouble, wrong};
use crate::files::{ENTRIES, LIST, read_bytes, real};
use crate::json::{Value, parse_bytes};
use crate::text::{from_os, from_system, path, visible};

/// Read a pointer file, relative to its containing directory. Do not follow
/// symlinks or wait for a pipe, even in a linked worktree's administration area.
fn pointer(file: &Path, prefix: &str) -> Found<PathBuf> {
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
    let entries = match dir.symlink_metadata() {
        Err(err) if err.kind() == ErrorKind::NotFound => return Ok(Vec::new()),
        Err(err) => return Err(err.into()),
        Ok(meta) if !meta.is_dir() => return wrong("expected a directory, without a link"),
        Ok(_) => fs::read_dir(dir)?,
    };
    let mut found = Vec::new();
    for entry in entries {
        if found.len() == ENTRIES {
            return wrong("too many entries");
        }
        found.push(entry?.path());
    }
    found.sort_unstable();
    Ok(found)
}

/// Discover copies from the filesystem alone. An order can create a new
/// worktree after recording the original list, or replace its own .git.
pub(crate) fn copies(root: &str) -> Found<HashSet<PathBuf>> {
    let folder = path(&real(root));
    let mut found = HashSet::from([folder.clone()]);
    for parent in folder.ancestors() {
        let git = parent.join(".git");
        if !git.try_exists()? {
            continue;
        }
        found.insert(parent.to_owned());
        let mut common = if git.is_dir() { git } else { pointer(&git, "gitdir: ")? };
        let pointer_file = common.join("commondir");
        if pointer_file.try_exists()? {
            common = pointer(&pointer_file, "")?;
        }
        common = canonical(&common);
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
    let Some((folders, runs)) = strings(note, "folders").zip(strings(note, "runs")) else {
        return wrong("unrecognized order note");
    };
    if folders.is_empty() || folders.iter().any(|name| !path(name).is_absolute()) {
        return wrong("invalid order folders");
    }
    if !folders.iter().any(|folder| copies.contains(&path(folder)) || copies.contains(&path(&real(folder)))) {
        return Ok(());
    }
    let old: HashSet<_> = runs.into_iter().collect();
    let new: BTreeSet<_> = records
        .iter()
        .filter(|record| !old.contains(record.as_str()))
        .map(|record| visible(record.split('\n').next().unwrap(), false))
        .collect();
    if !new.is_empty() {
        return wrong(format!(
            "since an order Git would run {}, so it is not asked",
            new.into_iter().collect::<Vec<_>>().join(", ")
        ));
    }
    Ok(())
}

fn refused(file: &Path, why: Trouble) -> Trouble {
    Trouble::Refused(format!("{}: {}", visible(&from_os(file.as_os_str()), false), why.said()))
}

fn notes(dir: &Path) -> Found<Vec<PathBuf>> {
    let mut entries = children(dir).map_err(|why| refused(dir, why))?;
    entries.retain(|file| file.file_name().is_some_and(|name| name.as_encoded_bytes().starts_with(b"o-")));
    Ok(entries)
}

/// A cached result cannot stand in for a new check while there are order notes.
pub fn pending(dir: &Path) -> Found<bool> {
    Ok(!notes(dir)?.is_empty())
}

pub fn check(dir: &Path, root: &str, records: &[String]) -> Found<()> {
    let notes = notes(dir)?;
    let Some(first) = notes.first() else { return Ok(()) };
    let copies = copies(root).map_err(|why| refused(first, why))?;
    let roots = [real(&from_os(dir.as_os_str()))];
    for file in notes {
        let read = || -> Found<()> {
            if !file.symlink_metadata()?.is_file() {
                return wrong("invalid order note");
            }
            let bytes = read_bytes(&from_os(file.as_os_str()), LIST, &roots)?;
            let Some(note) = parse_bytes(&bytes) else {
                return wrong("invalid JSON in order note");
            };
            compare(&note, &copies, records)
        };
        read().map_err(|why| refused(&file, why))?;
    }
    Ok(())
}
