//! What Git says about the candidate in a work record, as in git_candidate.py.
use std::collections::BTreeSet;
use std::path::Path;

use base::error::{Found, Trouble, wrong};
use base::json::Value;
use base::text::from_system;

use crate::git_state::{self, Env, MADE, is_object_id, require_repository};

/// Written after the review, so it is not of the candidate.
pub const STATE_PATHS: [&str; 2] = ["feature_list.json", "progress/"];

#[derive(Clone, Debug, PartialEq)]
pub struct Entry {
    pub mode: String,
    pub kind: String,
    pub object: String,
}

// With the filters of the project, as the Python: without them, one with Git LFS would never be clean, and could not close.
fn git(root: &Path, args: &[&str]) -> Found<Option<Vec<u8>>> {
    let ended = git_state::git(root, &[&MADE[..], args].concat(), None)?;
    Ok(ended.well().then_some(ended.out))
}

fn status(root: &Path, more: &[&str]) -> Found<String> {
    let args = [&["status", "--porcelain=v1", "-z", "--untracked-files=all"], more].concat();
    let ended = git_state::git_list(Env::All, root, &args, None)?;
    if ended.well() { Ok(from_system(&ended.out)) } else { wrong("cannot read working tree state") }
}

// Revisions reach Git before '--'. They must never turn into options such as --output or --textconv.
fn revision_arg(s: &str) -> bool {
    !s.starts_with('-')
}

pub fn tree_entry(root: &Path, revision: &str, relative: &str) -> Found<Option<Entry>> {
    let failed = || Trouble::Other(format!("cannot inspect {relative} at {revision}"));
    if !revision_arg(revision) {
        return Err(failed());
    }
    let listing = git(root, &["ls-tree", "-z", revision, "--", relative])?.ok_or_else(failed)?;
    let listing = from_system(&listing);
    let mut entries = listing.split('\0').filter(|s| !s.is_empty());
    let Some(entry) = entries.next() else { return Ok(None) };
    let (metadata, name) = entry.split_once('\t').ok_or_else(failed)?;
    if entries.next().is_some() || name != relative.trim_end_matches('/') {
        return wrong(format!("ambiguous tree entry for {relative} at {revision}"));
    }
    let mut fields = metadata.split_ascii_whitespace();
    let mode = fields.next().ok_or_else(failed)?.into();
    let kind = fields.next().ok_or_else(failed)?.into();
    let object = fields.next().filter(|s| is_object_id(s)).ok_or_else(failed)?.into();
    Ok(Some(Entry { mode, kind, object }))
}

pub fn optional_blob_at(root: &Path, revision: &str, relative: &str, label: &str) -> Found<Option<Vec<u8>>> {
    let Some(entry) = tree_entry(root, revision, relative)? else { return Ok(None) };
    if entry.kind != "blob" || !matches!(entry.mode.as_str(), "100644" | "100755") {
        return wrong(format!("{label} is not a regular file at {revision}: {relative}"));
    }
    let Some(content) = git(root, &["cat-file", "blob", &entry.object])? else {
        return wrong(format!("cannot read {relative} at {revision}"));
    };
    Ok(Some(content))
}

pub fn regular_blob_at(root: &Path, revision: &str, relative: &str, label: &str) -> Found<Vec<u8>> {
    optional_blob_at(root, revision, relative, label)?
        .ok_or_else(|| Trouble::Other(format!("{label} is not in candidate revision: {relative}")))
}

pub fn worktree_clean(root: &Path) -> Found<bool> {
    Ok(status(root, &[])?.is_empty())
}

pub fn paths_in_history(root: &Path, folder: &str) -> Found<BTreeSet<String>> {
    require_repository(root)?;
    if !git_state::has_commit(root)? {
        return Ok(BTreeSet::new());
    }
    let args = ["log", "--format=", "--name-only", "-z", "--no-renames", "HEAD", "--", folder];
    let Some(out) = git(root, &args)? else { return wrong(format!("cannot read history of {folder}")) };
    Ok(from_system(&out).split('\0').map(|s| s.trim_matches('\n')).filter(|s| !s.is_empty()).map(str::to_owned).collect())
}

fn state(name: &str) -> bool {
    STATE_PATHS.iter().any(|s| name == *s || s.ends_with('/') && name.starts_with(s))
}

pub fn only_state_paths<'a>(paths: impl IntoIterator<Item = &'a str>) -> bool {
    paths.into_iter().all(state)
}

pub fn merge_base(root: &Path, first: &str, second: &str) -> Found<String> {
    if revision_arg(first)
        && revision_arg(second)
        && let Some(out) = git(root, &["merge-base", first, second])?
    {
        return Ok(from_system(&out).trim().to_owned());
    }
    wrong(format!("no common history between {first} and {second}"))
}

pub fn require_commit(root: &Path, value: &Value, field: &str) -> Found<String> {
    // Python's '$' in OBJECT_ID.match accepts one final newline. Git still receives the original argument.
    let Some(id) = value.text().filter(|id| is_object_id(id.strip_suffix('\n').unwrap_or(id))) else {
        return wrong(format!("{field} must be a full Git object id"));
    };
    require_repository(root)?;
    if git(root, &["cat-file", "-e", &format!("{id}^{{commit}}")])?.is_none() {
        return wrong(format!("{field} is not a commit in this repository: {id}"));
    }
    Ok(id.into())
}

pub fn require_ancestor(root: &Path, ancestor: &str, descendant: &str, field: &str) -> Found<()> {
    if revision_arg(ancestor)
        && revision_arg(descendant)
        && git(root, &["merge-base", "--is-ancestor", ancestor, descendant])?.is_some()
    {
        return Ok(());
    }
    wrong(format!("{field} is not an ancestor of candidate {descendant}"))
}

pub fn candidate_paths_dirty(root: &Path) -> Found<Vec<String>> {
    let said = status(root, &["--no-renames"])?;
    Ok(said.split('\0').filter_map(|entry| entry.get(3..)).filter(|s| !s.is_empty() && !state(s)).map(str::to_owned).collect())
}

pub fn changed_paths(root: &Path, base: &str, candidate: &str) -> Found<Vec<String>> {
    let args = ["diff", "--name-only", "-z", "--no-renames", "--no-ext-diff", "--no-textconv", base, candidate, "--"];
    if revision_arg(base)
        && revision_arg(candidate)
        && let Some(out) = git(root, &args)?
    {
        return Ok(from_system(&out).split('\0').filter(|s| !s.is_empty()).map(str::to_owned).collect());
    }
    wrong(format!("cannot compare {base} with {candidate}"))
}

#[cfg(test)]
#[path = "../tests/unit/candidate.rs"]
mod tests;
