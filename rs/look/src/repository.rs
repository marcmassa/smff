//! The repository of a folder: what Git would run there, and of which project it is a worktree or a clone.
use base::error::{Found, Trouble};
use base::files::{entries, inside, is_folder, is_link, is_there, join, read_bytes};
use base::text::{from_system, path, visible};

use crate::git::{LARGEST, is_repository, listed, strange};
use crate::list::same;
use crate::notes::Notes;
use crate::patience::{Asked, ask};
use crate::place::{plain, up, usable};

type Settings = Vec<(String, String)>;

/// None in `settings` and in `hooks`: it is not known.
#[derive(Default)]
pub(crate) struct Repository {
    /// The project of which the folder is a worktree.
    pub tree: Option<String>,
    pub settings: Option<Settings>,
    pub hooks: Option<Vec<String>>,
    /// From where it was cloned, only to compare it.
    pub origin: Option<String>,
}

/// A folder and from where it was cloned.
pub(crate) type Clone = (String, Option<String>);

pub(crate) fn of(real: &str, notes: &mut Notes) -> Repository {
    let unknown = Repository::default();
    let has = |place: &str| is_there(place).unwrap_or(true);
    let Some(holder) = up(real).find(|one| has(&join(one, ".git")) || is_repository(one)) else {
        return Repository { settings: Some(Vec::new()), hooks: Some(Vec::new()), ..unknown };
    };
    let (own, root) = (join(holder, ".git"), [holder.to_string()]);
    if has(&own) {
        for name in [".git", ".git/HEAD", ".git/objects", ".git/refs"] {
            if let Err(error) = inside(&join(holder, name), &root) {
                notes.add(name, &error.why());
                if matches!(name, ".git" | ".git/HEAD") {
                    return unknown;
                }
            }
        }
    }
    let is_there = has(&own);
    if is_there && !is_folder(&own).unwrap_or(false) {
        let said = notes.sure(".git", read_bytes(&own, LARGEST, &root).map(Some), None).flatten();
        let tree = said.as_deref().and_then(|said| worktree(&from_system(said), holder)).filter(|_| holder == real);
        if said.is_some() {
            notes.add(".git", "its settings are in another folder, and were not looked at");
        }
        return Repository { tree, ..unknown };
    }
    if let Some(why) = strange(&own) {
        let why = if is_there { why } else { "a repository without a folder of work: what git would run is not known" };
        notes.add(".git", why);
        return unknown;
    }
    let [first, second] = ["config", "config.worktree"]
        .map(|name| notes.sure(&format!(".git/{name}"), listed(&join(&own, name), holder), Vec::new()));
    let settings = first.zip(second).map(|(first, second)| [first, second].concat());
    let hooks = notes.sure(".git/hooks", hooks(&own, &root), Vec::new());
    let origin = settings.as_ref().filter(|_| holder == real).and_then(origin);
    Repository { tree: None, settings, hooks, origin }
}

fn hooks(own: &str, root: &[String]) -> Found<Vec<String>> {
    let place = join(own, "hooks");
    // `inside` cannot tell a link that leads nowhere from a folder that is not there.
    if is_link(&place)? && path(&place).metadata().is_err() {
        return Err(Trouble::Other("it is a link that leads nowhere".into()));
    }
    let names = entries(own, "hooks", root)?.into_keys().filter(|name| !name.ends_with(".sample"));
    let mut found: Vec<String> = names.map(|name| visible(&name, false)).collect();
    found.sort();
    Ok(found)
}

/// The project that the `.git` of a worktree names: `gitdir: <project>/.git/worktrees/<name>`.
fn worktree(said: &str, holder: &str) -> Option<String> {
    let said = said.strip_suffix('\n').unwrap_or(said).strip_prefix("gitdir: ").filter(|said| !said.contains('\n'))?;
    let (git, name) = said.strip_suffix('/').unwrap_or(said).rsplit_once("/worktrees/")?;
    if git.is_empty() || name.is_empty() || name.contains('/') {
        return None;
    }
    let project = plain(&join(holder, git));
    Some(project.strip_suffix("/.git").unwrap_or(&project).to_string()).filter(|project| !project.is_empty() && usable(project))
}

fn origin(settings: &Settings) -> Option<String> {
    let (_, said) = settings.iter().rfind(|(name, _)| name == "remote.origin.url")?;
    let mut said = said.strip_prefix("file://").unwrap_or(said).to_string();
    // The user of an address is not a part of what it names.
    if let Some((kind, rest)) = said.split_once("://")
        && !kind.is_empty()
        && kind.chars().all(base::chars::is_word)
    {
        let end = rest.find('/').unwrap_or(rest.len());
        if let Some(at) = rest[..end].rfind('@') {
            said = format!("{kind}://{}", &rest[at + 1..]);
        }
    }
    let said = said.trim_end_matches('/');
    let said = said.strip_suffix("/.git").or_else(|| said.strip_suffix(".git")).unwrap_or(said);
    (!said.is_empty()).then(|| said.into())
}

/// Whether two are of one repository. The disk of one of them can be asked.
pub(crate) fn related(one: &Clone, other: &Clone) -> bool {
    let from = |a: &Clone, b: &Clone| a.1.as_ref().is_some_and(|origin| origin.starts_with('/') && same(origin, &b.0));
    one.1.is_some() && one.1 == other.1 || from(one, other) || from(other, one)
}

/// The projects of the list and where each one comes from: `answers` waits for them a little. None for one that does not answer.
pub(crate) fn known(folders: Vec<String>) -> Asked<Clone> {
    ask(folders, |folder| {
        let origin = of(&folder, &mut Notes::default()).origin;
        (folder, origin)
    })
}

#[cfg(test)]
#[path = "../tests/unit/repository.rs"]
mod tests;
