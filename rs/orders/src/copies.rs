//! The copies of a repository, by its files and not by Git: Git would run what one of them says.
use std::fs::Metadata;
use std::io::ErrorKind;
use std::os::unix::fs::MetadataExt;
use std::path::{Path, PathBuf};

use base::error::{Found, wrong};
use base::files::real;
use base::text::{from_os, from_system, path};
use kernel::{git_state, look};

const LINE: u64 = 1 << 16;

pub fn resolved(place: &Path) -> PathBuf {
    path(&real(&from_os(place.as_os_str())))
}

/// What is there, through links. Only what is missing is None.
pub(crate) fn there(place: &Path) -> Found<Option<Metadata>> {
    match place.metadata() {
        Ok(found) => Ok(Some(found)),
        Err(error) if matches!(error.kind(), ErrorKind::NotFound | ErrorKind::NotADirectory) => Ok(None),
        Err(error) => wrong(format!("{} cannot be looked at: {}", place.display(), base::error::words(&error))),
    }
}

/// The path that a file of Git has in it, from the folder of who names it.
fn named(file: &Path, holder: &Path) -> Found<Option<PathBuf>> {
    let Some(said) = look::read(file, LINE)? else { return Ok(None) };
    let said = from_system(&said);
    let said = said.trim();
    Ok(Some(holder.join(path(said.strip_prefix("gitdir: ").unwrap_or(said)))))
}

/// The top of the copy that has a folder, and the Git folder that all the copies share.
pub fn shared(folder: &Path) -> Found<(PathBuf, PathBuf)> {
    let mut root = folder.to_owned();
    for one in folder.ancestors() {
        if there(&one.join(".git"))?.is_some() {
            root = one.into();
            break;
        }
    }
    let mut common = root.join(".git");
    if there(&common)?.is_some_and(|said| said.is_file()) {
        common = named(&common, &root)?.unwrap_or(common);
    }
    if let Some(shared) = named(&common.join("commondir"), &common)? {
        common = shared;
    }
    Ok((root, resolved(&common)))
}

/// A folder, the top of its copy, the main copy and the worktrees.
pub fn copies(folder: &Path) -> Found<Vec<PathBuf>> {
    let folder = resolved(folder);
    let (root, common) = shared(&folder)?;
    let main = if common.file_name().is_some_and(|name| name == ".git") { common.parent().unwrap_or(&common) } else { &common };
    let mut found = vec![folder, root, main.into()];
    let trees = common.join("worktrees");
    if there(&trees)?.is_some() {
        for one in trees.read_dir()? {
            let one = one?.path();
            if let Some(git) = named(&one.join("gitdir"), &one)? {
                found.extend(git.parent().map(Path::to_owned));
            }
        }
    }
    Ok(found)
}

/// Whether a folder is of this repository.
pub(crate) fn ours(folder: &Path, common: &Path) -> Found<bool> {
    Ok(git_state::common_folder(folder)?.is_some_and(|theirs| resolved(&theirs) == resolved(common)))
}

/// Whether a path is this folder or in it, with any links and letter case.
pub fn inside(place: &Path, folder: &Path) -> Found<bool> {
    let Some(folder) = there(folder)? else { return Ok(false) };
    for one in resolved(place).ancestors() {
        if there(one)?.is_some_and(|one| (one.dev(), one.ino()) == (folder.dev(), folder.ino())) {
            return Ok(true);
        }
    }
    Ok(false)
}

/// A folder and the copies of its repository inside it: what an order there can write. The folder is the first.
pub fn within(root: &Path) -> Found<Vec<PathBuf>> {
    let root = resolved(root);
    let mut found = Vec::new();
    for one in copies(&root)? {
        let one = resolved(&one);
        if one != root && inside(&one, &root)? {
            found.push(one);
        }
    }
    found.sort();
    found.dedup();
    found.insert(0, root);
    Ok(found)
}
