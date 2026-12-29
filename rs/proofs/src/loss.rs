//! What merges outside the reviewed history left out of the work.
use std::collections::hash_map::Entry;
use std::collections::{BTreeSet, HashMap, HashSet};
use std::path::Path;

use super::{ancestor, bad, main, quote, show};
use crate::code::*;
use base::error::Found;
use kernel::git_state::{MADE, is_object_id};

/// The work side and receiving side of one merge relevant to the reviewed commit.
pub struct Join {
    pub here: bool,
    pub onto: String,
    pub side: String,
    pub merge: String,
    coverage: Coverage,
}

// Label a line by the reviewed history reachable from it. Equal labels
// prove equal bases. Only incomparable histories need a fresh label.
#[derive(Clone, Copy, PartialEq)]
enum Coverage {
    SameOrLess,
    More,
    Compare,
}

impl Join {
    fn more(&self, root: &Path, commit: &str) -> Found<bool> {
        match self.coverage {
            Coverage::SameOrLess => Ok(false),
            Coverage::More => Ok(true),
            Coverage::Compare => {
                let side = bases(root, commit, &[&self.side])?;
                let onto = bases(root, commit, &[&self.onto])?;
                if side.iter().all(|id| onto.contains(id)) {
                    return Ok(false);
                }
                for id in onto {
                    if !side.contains(&id) && !ancestor(root, &id, &self.side)? {
                        return Ok(false);
                    }
                }
                Ok(true)
            }
        }
    }
}

// Neither parent order nor the first-parent chain tells us where the
// feature was lost. A copy of the work may even have different commit IDs.
pub fn joins(root: &Path, commit: &str, mains: &Tips) -> Found<Vec<Join>> {
    let mut args = vec!["rev-list", "--topo-order", "--parents"];
    for (_, tip) in mains {
        bases(root, commit, &[tip])?;
        args.push(tip);
    }
    let exclude = format!("^{commit}");
    args.extend([&exclude, "--"]);
    let graph = said(root, &args)?;
    let mut labels = HashMap::new();
    let mut unions = HashMap::new();
    let mut found = Vec::new();
    // In reverse topological order, a parent outside the map belongs to
    // the review. An unrelated root reaches none of it (the empty label).
    for row in graph.lines().rev() {
        let ids: Vec<_> = row.split_ascii_whitespace().collect();
        if ids.is_empty() || !ids.iter().all(|id| is_object_id(id)) {
            return Err(bad("rev-list"));
        }
        let parents = &ids[1..];
        // A colleague branching from an older part adds no reviewed history.
        // Cache by the two labels, which can survive thousands of merges.
        let mut label = "";
        for &parent in parents {
            let next = labels.get(parent).copied().unwrap_or(parent);
            if label == next || next.is_empty() || label == commit {
                continue;
            }
            if label.is_empty() || next == commit {
                label = next;
                continue;
            }
            let pair = (label.min(next), label.max(next));
            let larger = match unions.entry(pair) {
                Entry::Occupied(e) => *e.get(),
                Entry::Vacant(e) => {
                    let common = base(root, label, &[next])?;
                    *e.insert(match common.as_deref() {
                        Some(id) if id == label => Some(next),
                        Some(id) if id == next => Some(label),
                        _ => None,
                    })
                }
            };
            label = larger.unwrap_or(ids[0]);
        }
        labels.insert(ids[0], label);
        for &other in parents.iter().skip(1).rev() {
            for (here, onto, side) in [(true, ids[1], other), (false, other, ids[1])].into_iter().rev() {
                let a = labels.get(side).copied().unwrap_or(side);
                let b = labels.get(onto).copied().unwrap_or(onto);
                let coverage = if a == b || b == label || b == commit || a.is_empty() {
                    Coverage::SameOrLess
                } else if a == commit || b.is_empty() {
                    Coverage::More
                } else {
                    Coverage::Compare
                };
                found.push(Join { here, onto: onto.into(), side: side.into(), merge: ids[0].into(), coverage });
            }
        }
    }
    found.reverse();
    Ok(found)
}

type Files = BTreeSet<String>;

fn owned(root: &Path, start: &str, commit: &str, mains: &Tips) -> Found<Files> {
    let mut args = vec!["rev-list", "--first-parent"];
    args.extend(mains.iter().map(|p| p.1.as_str()));
    args.push("--");
    let text = said(root, &args)?;
    let line: HashSet<_> = text.lines().collect();
    if !line.iter().all(|id| is_object_id(id)) || !mains.iter().all(|p| line.contains(p.1.as_str())) {
        return Err(bad("rev-list"));
    }
    // Ordinary commits and sub-branches contribute their first-parent diff.
    // A sync contributes only resolutions that differ from every parent.
    let log = said(
        root,
        &[
            "log",
            "--first-parent",
            "--diff-merges=first-parent",
            "--no-show-signature",
            "--no-color",
            "--no-renames",
            "--no-ext-diff",
            "--ignore-submodules=none",
            "--relative",
            "--format=%x00%H %P",
            "--name-only",
            "-z",
            commit,
            &format!("^{start}"),
            "--",
        ],
    )?;
    let mut paths = Files::new();
    let mut fields = log.split_terminator('\0').peekable();
    while let Some(marker) = fields.next() {
        let ids: Vec<_> = fields.next().ok_or_else(|| bad("log"))?.split_ascii_whitespace().collect();
        if !marker.is_empty() || ids.is_empty() || !ids.iter().all(|id| is_object_id(id)) {
            return Err(bad("log"));
        }
        let mut files = Files::new();
        let mut first = true;
        while let Some(name) = fields.next_if(|s| !s.is_empty()) {
            let name = if first { name.strip_prefix('\n').ok_or_else(|| bad("log"))? } else { name };
            first = false;
            if is_code(name) {
                files.insert(name.to_owned());
            }
        }
        if ids.len() > 2 && ids[2..].iter().all(|id| line.contains(id)) {
            for parent in &ids[2..] {
                let diff = Files::from_iter(changed(root, parent, ids[0])?);
                files.retain(|file| diff.contains(file));
            }
        }
        paths.extend(files);
    }
    // Do not attribute work undone by the branch before review.
    let net = Files::from_iter(changed(root, start, commit)?);
    paths.retain(|file| net.contains(file));
    Ok(paths)
}

// A legacy proof has no starting point. Keep all possible omissions,
// but do not mistake a new path on main for a deletion in the review.
fn possible(root: &Path, commit: &str, mut paths: Files) -> Found<Files> {
    let names = said(
        root,
        &[
            "log",
            "--format=",
            "--name-only",
            "--no-show-signature",
            "--no-color",
            "--no-ext-diff",
            "--ignore-submodules=none",
            "--root",
            "--diff-merges=separate",
            "--no-renames",
            "--diff-filter=AD",
            "--relative",
            "-z",
            commit,
            "--",
        ],
    )?;
    let ever: HashSet<_> = names.split_terminator('\0').collect();
    paths.retain(|name| ever.contains(name.as_str()));
    Ok(paths)
}

// A file changed relative to the other parent alone cannot be a loss on this side.
fn relevant(root: &Path, commit: &str, mains: &Tips, own: &Files, joins: &mut Vec<Join>) -> Found<()> {
    let tree = said(root, &["ls-tree", "-r", "-z", commit, "--"])?;
    let mut reviewed = HashMap::new();
    for row in tree.split_terminator('\0') {
        let (info, name) = row.split_once('\t').ok_or_else(|| bad("ls-tree"))?;
        let parts: Vec<_> = info.split_ascii_whitespace().collect();
        if parts.len() != 3 || !is_object_id(parts[2]) {
            return Err(bad("ls-tree"));
        }
        reviewed.insert(name, (parts[0], parts[2]));
    }
    // One comparison per parent, even for an octopus. Check the merge list
    // against joins. --always includes empty diffs, the echoed end detects a cut.
    let mut list = vec!["log", "--merges", "--full-history", "--no-show-signature", "--no-color", "--format=%H %P"];
    list.extend(mains.iter().map(|p| p.1.as_str()));
    let exclude = format!("^{commit}");
    list.extend([&exclude, "--"]);
    let mut pairs = String::new();
    for row in said(root, &list)?.lines() {
        let ids: Vec<_> = row.split_ascii_whitespace().collect();
        if ids.len() < 3 || !ids.iter().all(|id| is_object_id(id)) {
            return Err(bad("log"));
        }
        for parent in &ids[1..] {
            pairs.push_str(&format!("{} {parent}\n", ids[0]));
        }
    }
    pairs.push_str("end\n");
    let args = [
        MADE[0],
        MADE[1],
        "diff-tree",
        "--stdin",
        "--always",
        "--format=%x00%H %P",
        "--no-show-signature",
        "--no-renames",
        "--no-ext-diff",
        "--no-color",
        "--ignore-submodules=none",
        "--relative",
        "--raw",
        "--no-abbrev",
        "-r",
        "-z",
        "--",
    ];
    let result = kernel::git_state::git(root, &args, Some(pairs.as_bytes()))?;
    if !result.well() || !result.errors.is_empty() {
        let why = String::from_utf8_lossy(&result.errors);
        return base::error::wrong(format!("git diff-tree: exit {}: {}", result.code, why.trim()));
    }
    let invalid = || bad("diff-tree");
    let answer = result.text();
    let mut fields = answer.strip_suffix("\0end\n").ok_or_else(invalid)?.split('\0').peekable();
    let mut flags = HashMap::new();
    for pair in pairs.lines().take_while(|s| *s != "end") {
        if fields.next() != Some("") || fields.next() != Some(pair) {
            return Err(invalid());
        }
        let mark = flags.entry(pair.split_once(' ').unwrap()).or_insert((false, false));
        while let Some(field) = fields.next_if(|s| !s.is_empty()) {
            let info = field.trim_start_matches('\n').strip_prefix(':').ok_or_else(invalid)?;
            let parts: Vec<_> = info.split_ascii_whitespace().collect();
            let name = fields.next().filter(|s| !s.is_empty()).ok_or_else(invalid)?;
            if parts.len() != 5 || !is_object_id(parts[2]) || !is_object_id(parts[3]) {
                return Err(invalid());
            }
            if own.contains(name) {
                mark.0 = true;
                mark.1 |= match reviewed.get(name) {
                    Some(version) => *version == (parts[0], parts[2]),
                    None => parts[0] == "000000",
                };
            }
        }
    }
    fn key(j: &Join) -> (&str, &str) {
        (&j.merge, &j.side)
    }
    if fields.next().is_some() || joins.iter().any(|j| !flags.contains_key(&key(j))) {
        return Err(invalid());
    }
    joins.retain(|j| {
        let (touched, exact) = flags[&key(j)];
        touched && (exact || j.coverage != Coverage::SameOrLess)
    });
    Ok(())
}

fn brings(root: &Path, onto: &str, side: &str) -> Found<Files> {
    let (tree, conflicts) = merging(root, onto, side)?;
    let Some(tree) = tree else { return Ok(Files::new()) };
    Ok(changed(root, onto, &tree)?.into_iter().chain(conflicts).collect())
}

fn replay(root: &Path, onto: &str, side: &str, mains: &Tips, left: &mut Files) -> Found<String> {
    // Git already considers the side merged. Replay its tree as a single
    // commit on its base to see what is still absent on every main tip.
    let base = base(root, side, &[onto])?.ok_or_else(|| bad("merge-base"))?;
    let work = said(
        root,
        &[
            "-c",
            "user.name=smff",
            "-c",
            "user.email=smff@example.invalid",
            "commit-tree",
            &format!("{side}^{{tree}}"),
            "-p",
            &base,
            "-m",
            "work",
        ],
    )?;
    if !is_object_id(&work) {
        return Err(bad("commit-tree"));
    }
    for (_, tip) in mains {
        let still = brings(root, tip, &work)?;
        left.retain(|file| still.contains(file));
    }
    Ok(base)
}

// A topic can discard its own work while merging main. Show that choice
// to the reviewer, but it is not a loss caused by main receiving the topic.
pub(crate) fn topic_notices(root: &Path, topics: &Tips, since: Option<&str>, files: &mut Files) -> Found<()> {
    if topics.is_empty() {
        return Ok(());
    }
    let (_, mains) = main(root)?;
    let exclude: Vec<_> = match since {
        Some(id) if exists(root, id)? => vec![format!("^{id}")],
        _ => mains.iter().map(|(_, id)| format!("^{id}")).collect(),
    };
    let mut seen = HashSet::new();
    for (_, tip) in topics {
        if !seen.insert(tip) {
            continue;
        }
        let mut args = vec!["rev-list", "--first-parent", "--merges", "--parents", tip];
        args.extend(exclude.iter().map(String::as_str));
        args.push("--");
        for row in said(root, &args)?.lines() {
            let ids: Vec<_> = row.split_ascii_whitespace().collect();
            if ids.len() < 3 || !ids.iter().all(|id| is_object_id(id)) {
                return Err(bad("rev-list"));
            }
            let side = ids[1];
            for onto in &ids[2..] {
                let mut left = brings(root, onto, side)?;
                for path in changed(root, onto, tip)? {
                    left.remove(&path);
                }
                if !left.is_empty() {
                    replay(root, onto, side, &mains, &mut left)?;
                    files.extend(left);
                }
            }
        }
    }
    Ok(())
}

/// A whole omission has Python's recovery instruction. A partial omission
/// still blocks closure: the caller must name the files and offer review of main.
#[derive(Debug, Default)]
pub struct Lost {
    pub why: Option<String>,
    pub files: Vec<String>,
}

/// Keep the responsible commits until the review target is known. A file
/// can be lost more than once, even on different tips of the main line.
#[derive(Default)]
pub(crate) struct Omissions {
    pub why: Option<String>,
    pub files: Files,
    merges: BTreeSet<String>,
}

impl Omissions {
    pub fn covered(&self, root: &Path, id: &str) -> Found<bool> {
        for merge in &self.merges {
            if !ancestor(root, merge, id)? {
                return Ok(false);
            }
        }
        Ok(true)
    }

    pub fn report(self) -> Lost {
        Lost { why: self.why, files: self.files.into_iter().collect() }
    }
}

/// Pass the proof's original start, even for an already integrated branch.
/// Once integrated, its current merge base cannot identify the feature's files.
pub fn lost(root: &Path, commit: &str, name: &str, branch: &str, since: Option<&str>) -> Found<Lost> {
    let mut all = Omissions::default();
    collect(root, commit, name, branch, since, &mut all)?;
    Ok(all.report())
}

pub(crate) fn collect(
    root: &Path,
    commit: &str,
    name: &str,
    branch: &str,
    since: Option<&str>,
    all: &mut Omissions,
) -> Found<()> {
    let (line, mains) = main(root)?;
    let mut candidates = joins(root, commit, &mains)?;
    if candidates.is_empty() {
        return Ok(());
    }
    // A replay of later edits can conflict even when main has put back
    // exactly the reviewed file. Such a path is no longer missing.
    let mut own = Files::from_iter(changed(root, commit, &mains[0].1)?);
    for (_, tip) in &mains[1..] {
        let missing = Files::from_iter(changed(root, commit, tip)?);
        own.retain(|file| missing.contains(file));
    }
    if let Some(start) = since
        && exists(root, start)?
    {
        let feature = owned(root, start, commit, &mains)?;
        own.retain(|file| feature.contains(file));
    } else {
        own = possible(root, commit, own)?;
    }
    if own.is_empty() {
        return Ok(());
    }
    if candidates.len() > 2 {
        relevant(root, commit, &mains, &own, &mut candidates)?;
    }
    for join in candidates {
        let mut left = Files::from_iter(changed(root, &join.side, &join.merge)?);
        left.retain(|file| own.contains(file));
        // Later edits may be lost with the reviewed lines. If neither
        // parent holds more of the review, require the exact reviewed version.
        if !left.is_empty() && join.side != commit && !join.more(root, commit)? {
            for file in changed(root, &join.side, commit)? {
                left.remove(&file);
            }
        }
        if left.is_empty() {
            continue;
        }
        let Join { here, onto, side, merge, .. } = join;
        for file in changed(root, &onto, &merge)? {
            left.remove(&file);
        }
        if left.is_empty() {
            continue;
        }
        let brought = brings(root, &onto, &side)?;
        left.retain(|file| brought.contains(file));
        if left.is_empty() || here && copied(root, &side, &onto)?.is_some() {
            continue;
        }
        let base = replay(root, &onto, &side, &mains, &mut left)?;
        let mut whole = here && left == brought;
        if whole {
            for (_, tip) in &mains {
                if left.is_subset(&changed(root, &merge, tip)?.into_iter().collect()) {
                    whole = false;
                    break;
                }
            }
        }
        if whole && all.why.is_none() {
            let (line, id, name) = (quote(&line), &merge[..12], show(name)?);
            all.why = Some(format!(
                "the merge {id} left out all the code of {name}. Put it on {line} again: `git switch -C {branch} {commit} && git rebase --onto {line} {base}`, have it reviewed and merge it; if {line} is right without it, the owner decides it: \"merged\": false until this feature ends. Set it under {SETTING}."
            ));
        }
        if !left.is_empty() {
            all.merges.insert(merge);
            all.files.extend(left);
        }
    }
    Ok(())
}
