//! What is in the folder of a worktree, looked at without asking Git: the repositories inside have settings of others.
use std::fs::{self, Metadata};
use std::io::ErrorKind;
use std::path::{Path, PathBuf};

use base::error::{Found, words, wrong};
use base::text::{from_system, path};
use kernel::git_state::is_object_id;
use kernel::safe_fs::{self, Name};

use crate::git::{LINK, seen};
use crate::tree::{Blob, Noted};

const LARGEST: u64 = 64 << 20;

pub fn above(name: &str) -> impl Iterator<Item = &str> {
    name.rmatch_indices('/').map(|(at, _)| &name[..at])
}

/// What is at a name, without following a link; None when nothing is.
pub fn at(folder: &Path, name: &str) -> Found<Option<Metadata>> {
    match fs::symlink_metadata(folder.join(path(name))) {
        Ok(said) => Ok(Some(said)),
        Err(error) if matches!(error.kind(), ErrorKind::NotFound | ErrorKind::NotADirectory) => Ok(None),
        Err(error) => wrong(format!("{} cannot be looked at: {}", seen(name), words(&error))),
    }
}

/// What Git would find at a name; None also when it is reached by a link.
pub fn there(folder: &Path, name: &str) -> Found<Option<Metadata>> {
    for above in above(name) {
        if at(folder, above)?.is_some_and(|said| said.is_symlink()) {
            return Ok(None);
        }
    }
    at(folder, name)
}

pub fn has(folder: &Path, name: &str) -> Found<bool> {
    Ok(there(folder, name)?.is_some_and(|said| !said.is_dir()))
}

/// What a file of Git says, which is no link, without the end of its last line: a folder can have one in its name.
fn first(folder: &Path, name: &str) -> Found<Option<String>> {
    let said = safe_fs::read(folder, &Name::new(name)?, Some(4096))?;
    Ok(said.map(|said| from_system(&said).trim_end_matches(['\n', '\r']).to_string()))
}

pub fn git_folder(place: &Path) -> Found<Option<PathBuf>> {
    match at(place, ".git")? {
        None => Ok(None),
        Some(said) if said.is_dir() => Ok(Some(place.join(".git"))),
        Some(_) => match first(place, ".git")?.as_deref().and_then(|said| said.strip_prefix("gitdir: ")) {
            Some(leads) => Ok(Some(place.join(path(leads)))),
            None => wrong("its .git says no folder"),
        },
    }
}

/// The commit where a repository inside is; None when there is no repository.
fn commit(place: &Path) -> Found<Option<String>> {
    let Some(git) = git_folder(place)? else { return Ok(None) };
    let Some(head) = first(&git, "HEAD")? else { return wrong("its repository has no HEAD") };
    let head = head.trim_end(); // as Git
    if is_object_id(head) {
        return Ok(Some(head.into()));
    }
    let Some(branch) = head.strip_prefix("ref: ") else { return wrong("its HEAD says no commit") };
    if branch == "refs/heads/.invalid" {
        return wrong("its format is not read"); // reftable
    }
    let shared = first(&git, "commondir")?.map_or(git.clone(), |leads| git.join(path(&leads)));
    let mut found = first(&shared, branch)?;
    if found.is_none() {
        let packed = safe_fs::read(&shared, &Name::new("packed-refs")?, Some(LARGEST))?.unwrap_or_default();
        found = from_system(&packed).lines().find_map(|line| Some(line.strip_suffix(branch)?.strip_suffix(' ')?.to_string()));
    }
    match found.filter(|found| is_object_id(found)) {
        Some(found) => Ok(Some(found)),
        None => wrong("the commit of its branch is not found"),
    }
}

/// How a submodule is: as in the last commit, changed, or not known.
pub enum State {
    Same,
    Changed(String),
    Unknown(String),
}

/// `was` is what the last commit has at its name, and `noted` the index.
pub fn submodule(folder: &Path, name: &Name, was: Option<&Blob>, noted: Option<&Noted>) -> Found<State> {
    let unknown = |why: &str| Ok(State::Unknown(why.into()));
    let changed = |why: &str| Ok(State::Changed(why.into()));
    let Some(noted) = noted else { return changed("the submodule is taken out") };
    let Some((_, was)) = was.filter(|(mode, _)| mode == LINK) else {
        return unknown("it is a submodule only in what is prepared");
    };
    if noted.stage != "0" {
        return unknown("the submodule is in a merge that is half done");
    }
    let now = match there(folder, name.as_str())? {
        None if noted.left_out() => None,
        None => return changed("the folder of the submodule is gone"),
        Some(said) if !said.is_dir() => return unknown("a file is in the place of the submodule"),
        Some(_) => {
            let place = folder.join(path(name.as_str()));
            match commit(&place) {
                Err(why) => return unknown(&format!("the submodule: {}", why.why())),
                Ok(None) if fs::read_dir(&place)?.next().is_some() => {
                    return unknown("the folder of the submodule has files and no repository");
                }
                Ok(now) => now, // without a commit it was not brought, and is empty
            }
        }
    };
    let short = |commit: &str| commit[..12].to_string();
    let mut said = Vec::new();
    if noted.blob.1 != *was {
        said.push(format!("{} is prepared", short(&noted.blob.1)));
    }
    if let Some(now) = now.filter(|now| now != was) {
        said.push(format!("its folder is at {}", short(&now)));
    }
    if said.is_empty() {
        return Ok(State::Same);
    }
    Ok(State::Changed(format!("the submodule was at {}: {}", short(was), said.join(", and "))))
}

/// Whether a place is a worktree of the project: each one has to lead to the other, for anybody can write one of the two.
pub fn is_ours(place: &Path, common: &Path) -> bool {
    let leads = || {
        let git = git_folder(place).ok()??.canonicalize().ok()?;
        let back = git.join(path(&first(&git, "gitdir").ok()??)).canonicalize().ok()?;
        Some(git.parent()? == common.join("worktrees") && back == place.join(".git").canonicalize().ok()?)
    };
    leads().unwrap_or(false)
}

#[cfg(test)]
#[path = "../tests/unit/inner.rs"]
mod tests;
