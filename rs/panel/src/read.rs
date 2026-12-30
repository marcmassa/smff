//! Reads one project, and changes nothing of it.
//!
//! `stamp` says in little time whether a project has changed; `read` reads it whole, and is called only when the stamp is
//! another; `look` brings up to date what changes without a new stamp. A project can be of any version: what cannot be read is
//! in `problems`, and one that is broken does not hide the others.
use std::collections::{BTreeSet, HashMap};
use std::hash::{DefaultHasher, Hash, Hasher};
use std::sync::Arc;

use crate::changes::changes;
use crate::clock::now;
use crate::features::{FEATURE_LIST, add_marks, listed, merge, stale};
use crate::files::{ENTRIES, MANIFEST, base_name, is_folder, join, load, mark, real};
use crate::history::{Commit, Known, Merge, history, sides};
use crate::hooks;
use crate::json::Value;
use crate::log::{LOGS, events_of};
use crate::raw::Raw;
use crate::refs::{Facts, Id, Tips, Tree, facts, main_line};
use crate::specs::add_specs;
use crate::sync::each;
use crate::text::clean;
use crate::trouble::{Found, Notes, Trouble};
use crate::verifications::{self, Branches};

/// Worktrees of a project whose files are read.
const WORKTREES: usize = 50;
/// Commits that no branch holds and whose parents are asked for.
const LOST: usize = 500;

/// What git says of a project now.
struct State {
    common: Option<String>,
    /// It is a folder of the repository of another.
    nested: bool,
    tips: Tips,
    /// The one of the main line first.
    trees: Vec<Tree>,
    /// The commits that the worktrees have.
    heads: Vec<Id>,
}

/// A tree where commits are verified is not work: it is left out, but what it has can be a merge on its way.
fn state(root: &str) -> Found<State> {
    let Facts { repository, tips, mut trees } = facts(root)?;
    let Some(repository) = repository.as_ref().filter(|found| !found.nested) else {
        let common = repository.as_ref().map(|found| found.common.clone());
        return Ok(State {
            nested: common.is_some(),
            common,
            tips: Vec::new(),
            trees: vec![Tree::alone(root)],
            heads: Vec::new(),
        });
    };
    if !trees.is_empty() && trees.iter().all(|tree| tree.path != root) {
        // git names the worktree of a submodule by its git folder
        let first = &trees[0];
        trees[0] = Tree { branch: first.branch.clone(), head: first.head.clone(), ..Tree::alone(root) };
    }
    let heads: BTreeSet<Id> = trees.iter().filter_map(|tree| tree.head.clone()).collect();
    let (main, place) = (main_line(&tips), verifications::place(root, Some(&repository.common)));
    trees.retain(|tree| tree.path == root || !verifications::is_tree(&tree.path, &place));
    let order = |tree: &Tree| (main.is_none() || tree.branch.as_deref() != main, tree.path != root, tree.path.clone());
    trees.sort_by_key(order);
    Ok(State { common: Some(repository.common.clone()), nested: false, tips, trees, heads: heads.into_iter().collect() })
}

/// Where the worktrees that are there are, up to a limit.
pub fn folders_of(trees: &[Tree]) -> Vec<String> {
    trees.iter().filter(|tree| tree.there).take(WORKTREES).map(|tree| real(&tree.path)).collect()
}

pub(crate) fn log_folder(root: &str, common: Option<&str>) -> String {
    common.map_or_else(|| join(root, ".harness"), |common| join(common, "smff"))
}

/// What tells that a project has changed: the last commit of each branch and worktree, and the times of its lists of features,
/// specs, logs and verifications. Take it before `read`. It never fails.
pub fn stamp(root: &str) -> u64 {
    let (root, mut hash) = (real(root), DefaultHasher::new());
    let state = match state(&root) {
        Ok(state) => state,
        Err(trouble) => {
            (trouble.said(), mark(&root)).hash(&mut hash); // `read` says it
            return hash.finish();
        }
    };
    (mark(&join(&root, MANIFEST)), hooks::marks(&root)).hash(&mut hash);
    let folders = folders_of(&state.trees);
    folders.iter().for_each(|folder| add_marks(folder, &folders, &mut hash));
    let common = state.common.as_deref();
    let (place, log) = (verifications::place(&root, common), log_folder(&root, common));
    verifications::FILES.map(|name| mark(&join(&place, name))).hash(&mut hash);
    LOGS.map(|name| mark(&join(&log, name))).hash(&mut hash);
    common.map(|common| mark(&join(common, "shallow"))).hash(&mut hash);
    (common, &state.tips, &state.heads).hash(&mut hash);
    state.trees.iter().for_each(|tree| (&tree.path, &tree.branch, &tree.head, tree.there).hash(&mut hash));
    hash.finish()
}

/// Status can invoke a filter during creation. Check the shared record on every
/// refresh, before consulting even the cache of worktree changes.
fn creating(log: Option<&str>, trees: &[Tree]) -> bool {
    let Some(log) = log else { return true };
    match load(&join(log, "create.json"), &[real(log)]) {
        Err(Trouble::Missing(_)) => false,
        // Python also treats ENOTDIR as absent. Keep unreadable records closed.
        Err(_) => std::fs::metadata(crate::text::path(log)).map_or(true, |entry| entry.is_dir()),
        Ok(record) => {
            let over = record.get("over").is_some_and(Value::is_true);
            let own = record.get("own").is_some_and(Value::is_true);
            !(over || own && trees.iter().any(|tree| tree.head.as_ref().is_some_and(|head| !head.is_empty())))
        }
    }
}

/// The worktrees with what is not committed in them; None where it is not known.
fn edited(git: bool, log: Option<&str>, trees: &[Tree]) -> (Vec<Tree>, Notes) {
    let ask = git && !creating(log, trees);
    let paths: Vec<&str> = trees.iter().map(|tree| &*tree.path).collect();
    let found = each(trees, |tree| {
        let others: Vec<String> = paths.iter().filter(|path| **path != tree.path).map(|path| path.to_string()).collect();
        let mut notes = Notes::default();
        let said = (ask && tree.there).then(|| changes(&tree.path, &others, tree.head.as_ref()));
        let said = said.and_then(|said| notes.attempt("changes", &tree.path, said));
        let mut tree = tree.clone();
        tree.uncommitted = said.as_ref().map(|said| said.0.len());
        tree.edited = said.as_ref().and_then(|said| said.1);
        tree.listed = said.is_some_and(|said| said.0.contains(FEATURE_LIST));
        (tree, notes)
    });
    let (mut trees, mut notes) = (Vec::new(), Notes::default());
    for (tree, more) in found {
        trees.push(tree);
        notes.join(more);
    }
    (trees, notes)
}

/// What was read, brought up to date in what changes without a new stamp: the uncommitted files and the last edit of each
/// worktree, and whether each verification that began still runs. To call each time.
pub fn look(raw: &Raw) -> Raw {
    let (worktrees, notes) = edited(raw.git == Some(true), raw.log.as_deref(), &raw.worktrees);
    let mut problems = raw.problems.clone();
    problems.retain(|problem| problem.code != "changes");
    problems.extend(notes.problems);
    let verifications = verifications::running(&raw.verifications);
    Raw { worktrees, verifications, problems, retry: raw.retry || notes.retry, ..raw.clone() }
}

/// Commit -> the branch that it is of. A merge that is not in the main line is of none: it is of the one that it brings.
fn branches(raw: &mut Raw, commits: &[Commit], asked: &[&Id], notes: &mut Notes) -> Branches {
    let known: HashMap<&Id, &Commit> = commits.iter().map(|commit| (&commit.id, commit)).collect();
    let merges = commits.iter().filter(|one| one.on.is_none() && one.parents.len() > 1);
    let mut found: HashMap<Id, Id> = merges.map(|one| (one.id.clone(), one.parents[1].clone())).collect();
    let lost: Vec<&str> = asked.iter().filter(|commit| !known.contains_key(**commit)).map(|commit| &***commit).collect();
    let lost = &lost[lost.len().saturating_sub(LOST)..];
    if raw.git == Some(true) && !lost.is_empty() {
        found.extend(notes.attempt("verifications", &raw.root, sides(&raw.root, lost)).unwrap_or_default());
    }
    let on = |commit: &Id| known.get(found.get(commit).unwrap_or(commit)).and_then(|commit| commit.on.clone());
    let answer = asked.iter().map(|commit| ((*commit).clone(), on(commit))).collect();
    raw.sides = Arc::new(found);
    answer
}

/// All that the panel knows of a project. It never fails; what it could not read is in `problems`.
pub fn read(root: &str) -> Raw {
    let (root, mut notes) = (real(root), Notes::default());
    let mut raw = Raw::new(root.clone(), clean(base_name(&root)), now());
    if !is_folder(&root) {
        notes.add("absent", &root, "its folder is not there");
        raw.problems = notes.problems;
        return raw;
    }
    let home = [root.clone()];
    let manifest = notes.attempt("manifest", MANIFEST, load(&join(&root, MANIFEST), &home));
    if manifest.is_none() && notes.problems.is_empty() {
        notes.add("manifest", MANIFEST, "it is not there: SMFF is not installed in this folder");
    }
    let known = notes.attempt("git", &root, state(&root));
    raw.git = known.as_ref().map(|state| state.common.is_some() && !state.nested);
    let mut state = known.unwrap_or_else(|| State {
        common: None,
        nested: false,
        tips: Vec::new(),
        trees: vec![Tree::alone(&root)],
        heads: Vec::new(),
    });
    if state.nested {
        notes.add("nested", &root, "it is a folder of another repository, whose history is not its own");
    }
    let (folders, main) = (folders_of(&state.trees), main_line(&state.tips));
    raw.main = main.map(str::to_string);
    if folders.len() < state.trees.iter().filter(|tree| tree.there).count() {
        notes.add("left", &root, format!("only the features of {} worktrees are read", folders.len()));
    }
    let mut lists = Vec::new();
    for (tree, folder) in state.trees.iter_mut().filter(|tree| tree.there).zip(&folders) {
        let place = join(folder, FEATURE_LIST);
        let Some((features, left)) = notes.attempt("features", &place, listed(folder, &folders)) else { continue };
        if left > 0 {
            let why = format!("{left} entries were left out: without an identifier or a name, repeated, or over {ENTRIES}");
            notes.add("left", &place, why);
        }
        tree.features = Some(features.len());
        lists.push((tree.clone(), features));
    }
    let git = raw.git == Some(true);
    let log = log_folder(&root, state.common.as_deref());
    let digests: BTreeSet<String> =
        lists.iter().flat_map(|(_, features)| features).filter_map(|item| item.digest.clone()).collect();
    // The history is read beside the worktrees: both are git, and neither needs the other.
    let (known, (worktrees, more)) = std::thread::scope(|scope| {
        let looks = scope.spawn(|| edited(git, Some(&log), &state.trees));
        let common = state.common.as_deref().filter(|_| git);
        let known = common.map(|common| history(&root, common, &state.tips, &state.heads, &digests));
        (known, looks.join().unwrap_or_else(|failed| std::panic::resume_unwind(failed)))
    });
    let Known { history, approvals, searched, unread } =
        known.and_then(|known| notes.attempt("history", &root, known)).unwrap_or_default();
    if let Some(unread) = unread {
        notes.add("approvals", FEATURE_LIST, unread);
        notes.retry |= !searched;
    }
    if history.left > 0 {
        notes.add("left", &root, format!("the {} branches that moved least recently are left out", history.left));
    }
    notes.join(more);
    raw.worktrees = worktrees;
    let lists = lists.iter().map(|(tree, features)| (tree, features.clone())).collect();
    let (mut features, names) = merge(lists, main, &stale(&raw.worktrees, &history.branches, main));
    raw.specs = Arc::new(add_specs(&mut features, &state.trees, &folders, &mut notes));
    for item in &mut features {
        if let (Some(approval), Some((commit, at))) =
            (&mut item.feature.approval, item.digest.as_ref().and_then(|digest| approvals.get(digest)))
        {
            (approval.commit, approval.at) = (Some(commit.clone()), *at);
        }
    }
    let branch_of = |name: &str| if Some(name) == main { None } else { names.owner(name) };
    let mut branches_ = history.branches.clone();
    branches_.iter_mut().for_each(|branch| branch.feature = branch_of(&branch.name));
    let (mut told, mut tests, skipped) = events_of(&log, &mut notes);
    if state.nested {
        // the log is of all the repository
        let ours = base_name(&root);
        for some in [&mut told, &mut tests] {
            some.retain(|event| event.worktree.as_deref() == Some(ours));
        }
    }
    raw.log = Some(log);
    raw.clis = Arc::new(hooks::clis(&root, manifest.as_ref(), &told));
    raw.commits = Arc::new(
        history.commits.iter().map(|one| Commit { names: names.text(&one.text).into_iter().collect(), ..one.clone() }).collect(),
    );
    let merge_names = |one: &Merge| {
        let mut found = names.text(&one.text);
        found.extend(names.branch(one.branch.as_deref()));
        found.into_iter().collect()
    };
    raw.merges = Arc::new(history.merges.iter().map(|one| Merge { names: merge_names(one), ..one.clone() }).collect());
    let place = verifications::place(&root, state.common.as_deref());
    let said = verifications::read(&place, &told, &mut notes, |asked, notes| branches(&mut raw, &history.commits, asked, notes));
    raw.verifications = verifications::running(&said);
    raw.features = Arc::new(features.into_iter().map(|item| item.feature).collect());
    (raw.branches, raw.events, raw.tests) = (Arc::new(branches_), Arc::new(told), Arc::new(tests));
    (raw.cut, raw.skipped) = (history.cut, Some(skipped));
    (raw.retry, raw.problems) = (notes.retry, notes.problems);
    raw
}
