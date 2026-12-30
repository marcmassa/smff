//! Git writes the checkout before the branch.
use std::collections::{BTreeSet, HashSet};
use std::path::{Path, PathBuf};

use base::error::{Found, Trouble, wrong};
use base::text::{decoded, from_os, path, squeezed};
use kernel::git_state::{self, Env, MADE, git_as, is_object_id};
use kernel::look;
use proofs::{code, runs::places};

use super::{Caller, Integration, git, proceed};

const LOCAL: &str = "submodule.recurse=false";

pub(super) fn holder(caller: &Caller, into: &str) -> Found<Option<PathBuf>> {
    let root = caller.root();
    let mut found: Option<PathBuf> = None;
    for entry in places::entries(root)? {
        if entry.branch.as_deref() != Some(into) {
            continue;
        }
        let top = entry.top;
        caller.worktree(&top)?;
        if let Some(first) = found {
            return wrong(format!("{into} is checked out twice, in {} and {}", first.display(), top.display()));
        }
        attached(&top, into, None)?;
        found = Some(top);
    }
    Ok(found)
}

fn parents(name: &str) -> impl Iterator<Item = &str> {
    name.match_indices('/').map(|(i, _)| &name[..i])
}

/// Git's dry run misses ignored and sparse paths and staged file/directory collisions.
pub(super) fn blocked(top: &Path, old: &str, new: &str) -> Found<Option<String>> {
    let here = git(top, &["rev-parse", "--absolute-git-dir"])?.text();
    let dir = path(here.trim_end_matches('\n'));
    for (name, why) in [("MERGE_HEAD", "a merge is in progress"), ("index.lock", "the index is locked")] {
        if look::entry(&dir.join(name))?.is_some() {
            return wrong(format!("{}: {why} in {}", name, top.display()));
        }
    }
    let refresh = git_state::git(top, &[MADE[0], MADE[1], "update-index", "-q", "--refresh"], None)?;
    if !matches!(refresh.code, 0 | 1) {
        return wrong(format!("git update-index exited {}: {}", refresh.code, decoded(&refresh.errors).trim()));
    }
    let dry = git_state::git(top, &[MADE[0], MADE[1], "-c", LOCAL, "read-tree", "--dry-run", "-m", "-u", old, new], None)?;
    let names = code::said(top, &["diff-tree", "-r", "-z", "--name-only", "--no-renames", "--ignore-submodules=none", old, new])?;
    let brought: HashSet<_> = names.split_terminator('\0').collect();
    let mut over = brought.clone();
    for name in &brought {
        over.extend(parents(name));
    }
    let touches = |name: &str| over.contains(name) || parents(name).any(|p| brought.contains(p));
    let mut found = BTreeSet::new();
    let status = code::said(
        top,
        &["status", "--porcelain", "-z", "--no-renames", "--untracked-files=all", "--ignored", "--ignore-submodules=none"],
    )?;
    for line in status.split_terminator('\0') {
        let Some((kind, name)) = line.split_at_checked(2).and_then(|(k, s)| Some((k, s.strip_prefix(' ')?))) else {
            return wrong("git status: incomplete or invalid answer");
        };
        let name = name.trim_end_matches('/');
        if kind != " D" && touches(name) && (!dry.well() || matches!(kind, "??" | "!!") || !brought.contains(name)) {
            found.insert(name.to_owned());
        }
    }
    // Check assume-unchanged and skip-worktree files through Git's clean filter.
    let index = code::said(top, &["ls-files", "-v", "-s", "-z"])?;
    let mut tracked = HashSet::new();
    for row in index.split_terminator('\0') {
        let Some((meta, name)) = row.split_once('\t') else { return wrong("git ls-files: incomplete answer") };
        tracked.insert(name);
        if meta.starts_with("H ") || !touches(name) {
            continue;
        }
        if let Some(file) = look::entry(&top.join(path(name)))?
            && (!file.is_file()
                || meta.split_whitespace().nth(2) != Some(code::said(top, &["hash-object", "--", name])?.as_str()))
        {
            found.insert(name.to_owned());
        }
    }
    // Look for case aliases of untracked paths without following links.
    for name in over.difference(&tracked) {
        if parents(name).any(|p| tracked.contains(p) || found.contains(p)) {
            continue;
        }
        let mut current = top.to_owned();
        for part in name.split('/') {
            current.push(path(part));
            let Some(meta) = look::entry(&current)? else { break };
            if !meta.is_dir() {
                let relative = current.strip_prefix(top).map_err(|e| Trouble::Other(e.to_string()))?;
                found.insert(from_os(relative.as_os_str()));
                break;
            }
        }
    }
    if !found.is_empty() {
        return code::listed(&found.into_iter().collect::<Vec<_>>(), 10).map(Some);
    }
    if !dry.well() {
        let why = squeezed(&decoded(&dry.errors));
        if why.is_empty() {
            return wrong(format!("git read-tree --dry-run exited {}", dry.code));
        }
        return Ok(Some(why));
    }
    Ok(None)
}

fn attached(top: &Path, into: &str, moved: Option<&str>) -> Found<()> {
    let head = git_as(Env::Place, top, &["symbolic-ref", "-q", "HEAD"], None, None)?;
    let name = head.text();
    if head.well() && name == format!("refs/heads/{into}\n") {
        return Ok(());
    }
    let name = name.trim_end();
    let now = match (head.code, moved) {
        (0, Some(id)) if super::tree::object(top, name)?.as_deref() == Some(id) => {
            format!("{name}, which moved to the merge {id}")
        }
        (0, _) => name.into(),
        (1, _) => "detached HEAD".into(),
        _ => format!("unknown HEAD (git symbolic-ref exited {})", head.code),
    };
    wrong(format!("checkout in {} changed from {into} to {now}", top.display()))
}

pub(super) fn tip(root: &Path, into: &str) -> Found<String> {
    let name = format!("refs/heads/{into}");
    let line = git(root, &["for-each-ref", "--format=%(objectname) %(refname) %(symref)", "--", &name])?.text();
    if let Some(id) = line.strip_suffix(&format!(" {name} \n")).filter(|id| is_object_id(id)) {
        return Ok(id.into());
    }
    if let Some((_, target)) = line.split_once(&format!(" {name} ")) {
        return wrong(format!(
            "{into} is symbolic. Its target could change during verification. Use --into {} directly",
            target.trim_end().trim_start_matches("refs/heads/")
        ));
    }
    // Where capitals are no difference, `git switch Main` takes `main`, and Git lists only `main`. The one checkout that has it says its name.
    let mut taken =
        places::entries(root)?.into_iter().filter_map(|entry| entry.branch).filter(|name| name.eq_ignore_ascii_case(into));
    if taken.next().as_deref() == Some(into)
        && taken.next().is_none()
        && git_as(Env::Place, root, &["symbolic-ref", "-q", &name], None, None)?.code == 1
        && let Some(id) = super::tree::object(root, &name)?
    {
        return Ok(id);
    }
    wrong(format!("not a local branch: {into}"))
}

fn refused_move(top: &Path, into: &str, why: &str) -> Trouble {
    Trouble::Other(format!(
        "{into} could not fast-forward in {}: {why}. Files of the merge may be left there. Check git log -1, git status, git diff and git diff --cached. Save your changes first. Only for paths you know came from the merge, run git restore --source=HEAD --staged --worktree -- <paths>. Move aside any new untracked files.",
        top.display()
    ))
}

pub(super) fn publish(
    gate: &Integration,
    top: Option<&Path>,
    old: &str,
    new: &str,
    refused: &mut Option<String>,
) -> Found<Option<String>> {
    let (caller, into) = (gate.caller, gate.into);
    let root = caller.root();
    if tip(root, into)? != old {
        return Ok(None);
    }
    caller.again()?;
    if let Some(top) = top {
        attached(top, into, None)?;
        if let Some(stops) = blocked(top, old, new)? {
            return wrong(format!("{into} could not fast-forward in {}: unsaved changes in the way: {stops}", top.display()));
        }
    }
    if holder(caller, into)?.as_deref() != top {
        return wrong(format!("the checkout of {into} changed while the merge was verified"));
    }
    let name = format!("refs/heads/{into}");
    let update = ["update-ref", "--no-deref", &name, new, old];
    let merge =
        [MADE[0], MADE[1], "-c", "merge.autoStash=false", "-c", LOCAL, "merge", "--ff-only", "--no-overwrite-ignore", "-q", new];
    let (folder, args) = if let Some(top) = top { (top, &merge[..]) } else { (root, &update[..]) };
    if tip(root, into)? != old {
        return Ok(None);
    }
    if let Some(top) = top {
        attached(top, into, None)?;
    }
    caller.again()?;
    proceed()?;
    // A killed Git may already have published.
    *refused = None;
    let explain = |why: Trouble| match top {
        Some(top) => refused_move(top, into, why.said()),
        None => why,
    };
    let done = git_as(Env::Place, folder, args, None, None).map_err(explain)?;
    let now = tip(root, into)?;
    // A hook or a person may have committed on top of the merge.
    if now != new && (now == old || !super::merge_base(root, &["--is-ancestor", new, &now])?) {
        *refused = Some(new.into());
        if let Some(top) = top {
            attached(top, into, done.well().then_some(new)).map_err(explain)?;
        }
        if now != old {
            return Ok(None);
        }
        let text = squeezed(&format!("{} {}", decoded(&done.errors), done.text()));
        let action = if top.is_some() { "merge" } else { "update-ref" };
        return Err(explain(Trouble::Other(format!("git {action} exited {}. {into} remains at {old}. {text}", done.code))));
    }
    // The merge itself can upgrade the caller.
    gate.event(new, "merged");
    Ok(Some(top.map_or_else(|| "ref updated".into(), |top| format!("fast-forwarded in {}", top.display()))))
}
