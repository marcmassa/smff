//! Work belonging to a project, and the part that reached its main line.
use std::collections::{BTreeSet, HashMap, HashSet};
use std::os::unix::fs::MetadataExt;
use std::path::{Path, PathBuf};

use base::chars::is_printable;
use base::error::{Found, Trouble, wrong};
use base::text::{from_os, from_system, path};
use kernel::git_state::{in_verification_tree, is_object_id};
use kernel::{look, safe_fs};

use super::{common, directory};
use crate::code::*;

fn quote(name: &str) -> String {
    if !name.is_empty() && name.bytes().all(|b| b.is_ascii_alphanumeric() || b"_@%+=:,./-".contains(&b)) {
        name.into()
    } else {
        format!("'{}'", name.replace('\'', "'\"'\"'"))
    }
}

pub fn said_as(name: &str, tip: &str) -> String {
    if name.chars().all(is_printable) { quote(name) } else { tip.into() }
}

fn show(name: &str) -> Found<String> {
    listed(&[name.into()], 1)
}

fn bad(what: &str) -> Trouble {
    Trouble::Other(format!("git {what}: incomplete or invalid answer"))
}

// A stale worktree may have been replaced by a file, even further up its path.
#[expect(clippy::disallowed_methods, reason = "look::seen erases ENOTDIR, which proves this checkout is absent")]
fn checkout(place: &Path) -> Found<Option<std::fs::Metadata>> {
    match place.metadata() {
        Ok(meta) => Ok(Some(meta)),
        Err(e) if matches!(e.kind(), std::io::ErrorKind::NotFound | std::io::ErrorKind::NotADirectory) => Ok(None),
        Err(e) => Err(kernel::python::os_error(&e, place)),
    }
}

fn same(a: &Path, b: &Path) -> Found<bool> {
    let Some(a) = checkout(a)? else { return Ok(false) };
    let b = look::seen(b)?.ok_or_else(|| Trouble::Missing(b.display().to_string()))?;
    Ok(a.dev() == b.dev() && a.ino() == b.ino())
}

#[derive(Debug)]
pub struct Entry {
    pub top: PathBuf,
    pub head: Option<String>,
    pub branch: Option<String>,
}

// Ask for the old format only on Git versions without -z. A failed list is never retried as empty.
fn registrations(root: &Path) -> Found<String> {
    let v = said(root, &["version"])?;
    if v.strip_prefix("git version 2.").and_then(|v| v.split('.').next()?.parse::<u32>().ok()).is_some_and(|n| n < 36) {
        let old = said(root, &["worktree", "list", "--porcelain"])?;
        for row in old.split("\n\n") {
            if !row.starts_with("worktree ")
                || row.lines().skip(1).any(|s| {
                    !matches!(s.split(' ').next(), Some("HEAD" | "branch" | "detached" | "bare" | "locked" | "prunable"))
                })
            {
                return wrong("a worktree has a line break in its folder: move it, or update Git to 2.36");
            }
        }
        return Ok(old.replace('\n', "\0") + "\0\0");
    }
    said(root, &["worktree", "list", "--porcelain", "-z"])
}

fn repair(place: &Path, why: impl std::fmt::Display) -> Trouble {
    Trouble::Other(format!("worktree {}: {why}. Run git worktree repair or git worktree prune", place.display()))
}

// The registration, Git's list and the checkout are three separate observations.
// If one changes under us, make one fresh observation of the whole set.
fn retry<T>(read: impl Fn() -> Found<T>) -> Found<T> {
    match read() {
        result @ (Ok(_) | Err(Trouble::Stopped(_))) => result,
        Err(_) => read(),
    }
}

/// Include bare and stale registrations for callers asking which branch Git has checked out.
pub fn entries(root: &Path) -> Found<Vec<Entry>> {
    retry(|| snapshot(root))
}

fn snapshot(root: &Path) -> Found<Vec<Entry>> {
    let dir = common(root)?;
    // Git can silently omit a registration whose back pointer it cannot read.
    let mut count = 1;
    for (name, kind) in safe_fs::list(&dir, &safe_fs::Name::new("worktrees")?)? {
        let place = dir.join("worktrees").join(path(&name));
        if kind == safe_fs::Kind::File {
            continue;
        }
        let Some(back) = look::read(&place.join("gitdir"), 65536)? else { continue };
        let back = from_system(&back);
        let back = back.trim_end_matches(['\r', '\n']);
        if back.is_empty() {
            return Err(repair(&place, "empty gitdir"));
        }
        let head = from_system(&look::read(&place.join("HEAD"), 65536)?.unwrap_or_default());
        let head = head.trim_end();
        if !is_object_id(head)
            && !head.strip_prefix("ref:").and_then(|s| s.trim_start().strip_prefix("refs/heads/")).is_some_and(|s| !s.is_empty())
        {
            return Err(repair(&path(back), "invalid HEAD"));
        }
        count += 1;
    }
    let text = registrations(root)?;
    let invalid = || bad("worktree list");
    let mut found = Vec::new();
    for row in text.strip_suffix("\0\0").ok_or_else(invalid)?.split("\0\0") {
        let mut fields = row.split('\0');
        let name = fields.next().and_then(|s| s.strip_prefix("worktree ")).filter(|s| !s.is_empty()).ok_or_else(invalid)?;
        let mut entry = Entry { top: path(name), head: None, branch: None };
        let (mut bare, mut detached) = (false, false);
        for field in fields {
            if let Some(head) = field.strip_prefix("HEAD ") {
                if !is_object_id(head) {
                    return Err(repair(&entry.top, invalid()));
                }
                entry.head = Some(head.into());
            } else if let Some(branch) = field.strip_prefix("branch refs/heads/") {
                entry.branch = Some(branch.into());
            } else if field == "bare" {
                bare = true;
            } else if field == "detached" {
                detached = true;
            }
        }
        if bare == entry.head.is_some() || !bare && !detached && entry.branch.is_none() {
            return Err(repair(&entry.top, invalid()));
        }
        found.push(entry);
    }
    if found.len() < count {
        return Err(invalid());
    }
    Ok(found)
}

struct Tree {
    name: String,
    folder: PathBuf,
    head: String,
    branch: Option<String>,
}

fn worktrees(root: &Path) -> Found<Vec<Tree>> {
    retry(|| scan(root))
}

fn scan(root: &Path) -> Found<Vec<Tree>> {
    let inside = path(&inside(root)?);
    let dir = common(root)?;
    let mut found = Vec::new();
    for Entry { mut top, head, branch } in snapshot(root)? {
        let Some(head) = head.filter(|s| s.bytes().any(|b| b != b'0')) else { continue };
        if same(&top, &dir)? {
            // A separate git directory names the first checkout only from that checkout,
            // or through core.worktree (as in a submodule).
            if same(&directory(root, "--absolute-git-dir")?, &dir)? {
                top = directory(root, "--show-toplevel")?;
            } else if said(&dir, &["config", "--name-only", "--list"])?.lines().any(|s| s == "core.worktree") {
                top = directory(&dir, "--show-toplevel")?;
            } else {
                continue;
            }
        }
        let folder = top.join(&inside);
        if !checkout(&folder)?.is_some_and(|m| m.is_dir()) {
            continue;
        }
        let Some(dot) = look::seen(&top.join(".git"))? else { continue };
        if dot.is_dir() && look::entry(&top.join(".git/HEAD"))?.is_none() {
            return wrong(format!(
                "worktree {}: missing .git/HEAD. First move the .git folder away, then run git worktree prune",
                top.display()
            ));
        }
        if dot.is_file() && dot.len() == 0 {
            return wrong(format!("worktree {}: empty .git file. Run git worktree repair", top.display()));
        }
        let other = common(&top).map_err(|why| repair(&top, why))?;
        if same(&other, &dir)? && !in_verification_tree(&folder)? {
            found.push(Tree { name: show(&from_os(top.file_name().unwrap_or_default()))?, folder, head, branch });
        }
    }
    if !found.is_empty() {
        let mut args = vec!["rev-list", "--no-walk"];
        args.extend(found.iter().map(|t| t.head.as_str()));
        args.push("--");
        let text = said(root, &args)?;
        let order: HashMap<_, _> = text.lines().enumerate().map(|(i, s)| (s, i)).collect();
        if found.iter().any(|t| !order.contains_key(t.head.as_str())) {
            return Err(bad("rev-list"));
        }
        found.sort_by_key(|t| order[t.head.as_str()]);
    }
    Ok(found)
}

fn ancestor(root: &Path, commit: &str, tip: &str) -> Found<bool> {
    Ok(bases(root, commit, &[tip])?.iter().any(|id| id == commit))
}

fn lacks(root: &Path, commit: &str, mains: &Tips, merges: bool) -> Found<bool> {
    for (_, tip) in mains {
        let bases = bases(root, commit, &[tip])?;
        for base in &bases {
            if alike(root, base, commit)? {
                return Ok(false);
            }
        }
        if !bases.is_empty() && merges && joined(root, tip, tip, commit)? {
            return Ok(false);
        }
    }
    Ok(true)
}

pub(crate) fn main(root: &Path) -> Found<(String, Tips)> {
    let line = main_line(root)?;
    let mains = tips(root, Some(&line))?;
    if mains.is_empty() {
        return wrong(format!("branch {line} disappeared"));
    }
    Ok((line, mains))
}

pub fn elsewhere(root: &Path) -> Found<Vec<String>> {
    let (line, mains) = main(root)?;
    let merges = settings(root)?.merged;
    let mut told = HashSet::from([Some(line.clone()), Some(format!("origin/{line}"))]);
    let mut found = Vec::new();
    for Tree { name, folder, head, branch } in worktrees(root)? {
        let left = waiting(&folder)?;
        if !left.is_empty() || !told.contains(&branch) && lacks(root, &head, &mains, merges)? {
            let at = match &branch {
                Some(b) => show(b)?,
                None => format!("no branch, at {}", &head[..12]),
            };
            let why = if left.is_empty() { String::new() } else { format!(", not committed: {}", listed(&left, 3)?) };
            found.push(format!("the worktree {name} ({at}{why})"));
            told.insert(branch.filter(|b| b != &line));
        }
    }
    for (name, commit) in tips(root, None)? {
        if found.len() >= 10 {
            break;
        }
        if !told.contains(&Some(name.clone()))
            && !told.contains(&Some(plain(&name).into()))
            && lacks(root, &commit, &mains, merges)?
        {
            found.push(show(&name)?);
            told.insert(Some(name));
        }
    }
    Ok(found)
}

pub fn work(root: &Path, feature: &str, named: Option<&str>) -> Found<(Option<String>, String)> {
    match select(root, feature, named)? {
        Work::Selected(branch, id) => Ok((branch, id)),
        Work::Missing(why) => wrong(why),
    }
}

pub(crate) enum Work {
    Selected(Option<String>, String),
    Missing(String),
}

pub(crate) fn select(root: &Path, feature: &str, named: Option<&str>) -> Found<Work> {
    let line = main_line(root)?;
    let all = tips(root, None)?;
    let own: BTreeSet<_> = all
        .iter()
        .filter(|(s, _)| s.rsplit('/').next() == Some(feature) && plain(s) != line)
        .map(|(s, _)| plain(s).to_owned())
        .collect();
    if let Some(name) = named.filter(|s| !s.is_empty()) {
        let here = tips(root, Some(plain(name)))?;
        if let Some((_, id)) = here.iter().find(|p| p.0 == name).or(here.first()) {
            return Ok(Work::Selected(Some(plain(name).into()), id.clone()));
        }
        if name.starts_with('-') || !exists(root, name)? {
            return Ok(Work::Missing(format!("{} is not a branch or a commit of this repository", show(name)?)));
        }
        let id = said(root, &["rev-parse", "--verify", &format!("{name}^{{commit}}")])?;
        if !is_object_id(&id) {
            return Err(bad("rev-parse"));
        }
        let mut matching = Vec::new();
        for branch in own {
            for (_, tip) in tips(root, Some(&branch))? {
                if ancestor(root, &id, &tip)? {
                    matching.push(branch);
                    break;
                }
            }
        }
        return Ok(Work::Selected(if matching.len() == 1 { matching.pop() } else { None }, id));
    }
    let own: Vec<_> = own.into_iter().collect();
    if let [name] = &own[..] {
        let first = tips(root, Some(name))?.into_iter().next().ok_or_else(|| bad("for-each-ref"))?;
        return Ok(Work::Selected(Some(name.clone()), first.1));
    }
    let why = if own.is_empty() {
        format!("no branch has the name of {feature}")
    } else {
        format!("more than one branch has the name of {feature}: {}", listed(&own, own.len())?)
    };
    let places = elsewhere(root)?.join("; ");
    let places = if places.is_empty() { "no place that Git knows" } else { &places };
    Ok(Work::Missing(format!(
        "{why}: say which one has the work with --revision <branch or commit>. There is work that {line} lacks in: {places}"
    )))
}

#[path = "loss.rs"]
mod loss;
pub use loss::*;

/// None outside the main line. On it, give the refusal or the omissions to show the reviewer.
pub fn behind(
    root: &Path,
    feature: &str,
    commit: &str,
    last: Option<&str>,
    seen: Option<&str>,
    since: Option<&str>,
) -> Found<Option<Lost>> {
    Ok(match inspect(root, feature, commit, last, seen, since)? {
        Behind::Outside => None,
        Behind::Unmerged(why) => Some(Lost { why: Some(why), files: vec![] }),
        Behind::Main(all, _) if all.why.is_some() => Some(Lost { why: all.why, files: vec![] }),
        Behind::Main(all, _) => Some(all.report()),
    })
}

pub(crate) enum Behind {
    Outside,
    Unmerged(String),
    Main(Omissions, Tips),
}

pub(crate) fn inspect(
    root: &Path,
    feature: &str,
    commit: &str,
    last: Option<&str>,
    seen: Option<&str>,
    since: Option<&str>,
) -> Found<Behind> {
    let (line, mut mains) = main(root)?;
    let mut here = false;
    for (_, tip) in &mains {
        if ancestor(root, commit, tip)? {
            here = true;
            break;
        }
    }
    if !here {
        return Ok(Behind::Outside);
    }
    let previous = match last {
        Some(name) if name != line => tips(root, Some(name))?.into_iter().next().map(|p| p.0),
        _ => None,
    };
    let mut own: Tips = tips(root, None)?
        .into_iter()
        .filter(|(name, _)| {
            plain(name) != line
                && (previous.as_ref() == Some(name) || !name.starts_with("origin/") && name.rsplit('/').next() == Some(feature))
        })
        .collect();
    if last == Some(&line) {
        // The reviewed main can still prove delivery after a squash was
        // edited or reverted. Only lacks uses it, never loss detection.
        if let Some(id) = seen
            && !mains.iter().any(|p| p.1 == id)
            && (commit == id || exists(root, id)? && ancestor(root, id, commit)?)
        {
            mains.push((line.clone(), id.into()));
        }
    } else if let Some(id) = seen
        && exists(root, id)?
    {
        if let Some(p) = own.iter_mut().find(|p| p.0 == id) {
            p.1 = id.into();
        } else {
            own.push((id.into(), id.into()));
        }
    }
    let merges = settings(root)?.merged;
    let home = format!("feat/{feature}");
    let mut all = Omissions::default();
    let mut checked = HashSet::new();
    for (name, tip) in &own {
        if !checked.insert(tip) {
            continue;
        }
        let review = Some(name.as_str()) == seen;
        // A prior review can describe a hand resolution. When accepting a
        // loss, even a deleted branch must have delivered its reviewed work.
        let prior = review && (last.is_some() || own.len() > 1);
        // A later review replaces the old revision. A receipt can still
        // prove a squash that no longer matches either tip.
        let missing = lacks(root, tip, &mains, merges)? && (!merges || received(root, tip)?.is_none());
        if merges {
            let branch = if review { last.unwrap_or(&home) } else { plain(name) };
            collect(root, tip, name, &said_as(branch, &quote(&home)), since, &mut all)?;
        }
        if (!prior || !all.files.is_empty()) && missing {
            let enter =
                if !review && name.chars().all(is_printable) { quote(name) } else { format!("-c {} {tip}", quote(&home)) };
            let (line, name) = (quote(&line), show(name)?);
            let why = format!(
                "{name} has work that {line} lacks: merge it. If it is there with a conflict solved by hand, bring {line} into it (`git switch {enter} && git merge {line}`) and repeat this"
            );
            return Ok(Behind::Unmerged(why));
        }
    }
    Ok(Behind::Main(all, own))
}

pub fn uncommitted(root: &Path, seen: &str, branch: Option<&str>) -> Found<Vec<String>> {
    let mut found = Vec::new();
    for tree in worktrees(root)? {
        if tree.branch.as_deref().map_or(tree.head == seen, |b| Some(b) == branch) {
            let left = waiting(&tree.folder)?;
            if !left.is_empty() {
                found.push(format!("the worktree {} has code that is not committed: {}", tree.name, listed(&left, 3)?));
            }
        }
    }
    Ok(found)
}

pub fn unseen(root: &Path, seen: &str, branch: Option<&str>) -> Found<Vec<String>> {
    let (line, mains) = main(root)?;
    let branches = if branch.is_some() { tips(root, branch)? } else { vec![] };
    let mut found = Vec::new();
    for (name, tip) in &branches {
        if branch != Some(&line) && !ancestor(root, tip, seen)? && !updated(root, seen, tip)? {
            found.push(format!(
                "{} has code that nobody reviewed: look at git diff {} {}",
                show(name)?,
                base::text::cut(seen, 12),
                said_as(name, tip)
            ));
        }
    }
    found.extend(uncommitted(root, seen, branch)?);
    if branches.is_empty() {
        for (name, tip) in mains {
            if ancestor(root, seen, &tip)? && came(root, seen, &tip)?.1.is_none() && !alike(root, seen, &tip)? {
                found.push(format!("{name} went on from the reviewed commit with more code, and its branch is gone: review {name}, or name the branch again"));
                break;
            }
        }
    }
    Ok(found)
}
