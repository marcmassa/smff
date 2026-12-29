//! Receipt on a first-parent line, including squashes and rebases.
use super::*;
use kernel::git_state::is_ancestor;

const LOOKED: &str = "200";

#[derive(Debug)]
pub struct Receipt {
    pub commit: String,
    pub into: String,
    pub commits_after_it: usize,
}

fn common(root: &Path, commit: &str, tips: &[&str]) -> Found<Vec<String>> {
    let args = [&["merge-base", "--all", commit][..], tips].concat();
    let done = ask(root, &args)?;
    if done.code == 1 && done.out.is_empty() && done.errors.is_empty() {
        return Ok(Vec::new());
    }
    if !done.well() {
        return Err(failure("merge-base", &done));
    }
    let mut found: Vec<_> = done.text().lines().map(String::from).collect();
    if !done.out.ends_with(b"\n") || found.is_empty() || found.iter().any(|id| !is_object_id(id)) {
        return Err(incomplete("merge-base"));
    }
    // A criss-cross has several best bases. Prefer the one the main line itself had.
    if found.len() > 1 {
        let line = said(root, &[&["rev-list", "--first-parent"][..], tips, &["--"]].concat())?;
        let order: HashMap<_, _> = line.lines().enumerate().map(|(i, id)| (id, i)).collect();
        found.sort_by_key(|s| order.get(s.as_str()).copied().unwrap_or(usize::MAX));
    }
    Ok(found)
}

pub fn bases(root: &Path, commit: &str, tips: &[&str]) -> Found<Vec<String>> {
    original(root, &[&[commit][..], tips].concat(), true)?;
    common(root, commit, tips)
}

pub fn base(root: &Path, commit: &str, tips: &[&str]) -> Found<Option<String>> {
    Ok(bases(root, commit, tips)?.into_iter().next())
}

type Merge = (Option<String>, Vec<String>);

fn merge(root: &Path, onto: &str, commit: &str) -> Found<Merge> {
    let args = ["merge-tree", "--write-tree", "-z", "--name-only", "--messages", onto, commit];
    let done = ask(root, &args)?;
    match done.code {
        129 => return wrong(format!("this needs Git 2.38 or later: update it, or write \"merged\": false in {SETTING}")),
        0 | 1 => {}
        128 if common(root, commit, &[onto])?.is_empty() => return Ok((None, vec![])),
        _ => return Err(failure("merge-tree", &done)),
    }
    let bad = || incomplete("merge-tree");
    let text = done.text();
    let mut fields = text.strip_suffix('\0').ok_or_else(bad)?.split('\0');
    let tree = fields.next().filter(|s| is_object_id(s)).ok_or_else(bad)?;
    let mut names = Vec::new();
    loop {
        let name = fields.next().ok_or_else(bad)?;
        if name.is_empty() {
            break;
        }
        names.push(name);
    }
    // Directory renames can conflict only in the messages, even with no unmerged paths.
    while let Some(count) = fields.next() {
        let count = count.parse::<usize>().map_err(|_| bad())?;
        let mut paths = fields.by_ref().take(count).collect::<Vec<_>>();
        let kind = fields.next().ok_or_else(bad)?;
        fields.next().ok_or_else(bad)?;
        if kind.starts_with("CONFLICT") {
            names.append(&mut paths);
        }
    }
    if done.well() {
        return Ok((Some(tree.into()), vec![]));
    }
    let prefix = inside(root)?;
    let conflicts = if names.is_empty() {
        vec!["a conflict that Git does not name".into()]
    } else {
        names
            .into_iter()
            .filter_map(|name| {
                if prefix.starts_with(&format!("{name}/")) {
                    Some(String::new())
                } else {
                    name.strip_prefix(&prefix).filter(|s| is_code(s)).map(String::from)
                }
            })
            .collect()
    };
    Ok((Some(tree.into()), conflicts))
}

pub fn merging(root: &Path, onto: &str, commit: &str) -> Found<Merge> {
    original(root, &[onto, commit], true)?;
    merge(root, onto, commit)
}

fn matches_merge(root: &Path, result: &str, onto: &str, commit: &str) -> Found<bool> {
    let (tree, conflicts) = merge(root, onto, commit)?;
    let Some(tree) = tree else { return Ok(false) };
    Ok(conflicts.is_empty() && diff(root, result, &tree)?.is_empty())
}

pub fn joined(root: &Path, result: &str, onto: &str, commit: &str) -> Found<bool> {
    original(root, &[result, onto, commit], true)?;
    matches_merge(root, result, onto, commit)
}

/// All descendants up to the tip in one walk. On the first-parent chain the first
/// non-descendant is precisely the parent immediately before the merge.
struct Line<'a> {
    after: Vec<&'a str>,
    parents: HashMap<&'a str, Vec<&'a str>>,
    brought: &'a str,
    before: Option<&'a str>,
}

impl<'a> Line<'a> {
    fn read(graph: &'a str, commit: &'a str, tip: &'a str) -> Found<Self> {
        let mut parents = HashMap::new();
        for row in graph.lines() {
            let ids: Vec<_> = row.split_ascii_whitespace().collect();
            if ids.len() < 2 || !ids.iter().all(|id| is_object_id(id)) {
                return Err(incomplete("rev-list"));
            }
            parents.insert(ids[0], ids[1..].to_vec());
        }
        let mut after = Vec::new();
        let mut id = tip;
        while id != commit {
            let Some(row) = parents.get(id) else { return Err(incomplete("rev-list")) };
            if row[0] != commit && !parents.contains_key(row[0]) {
                if is_object_id(commit) && !row[1..].iter().any(|&p| p == commit || parents.contains_key(p)) {
                    return Err(incomplete("rev-list"));
                }
                let before = Some(row[0]);
                return Ok(Self { after, parents, brought: id, before });
            }
            after.push(id);
            if after.len() > parents.len() {
                return Err(incomplete("rev-list"));
            }
            id = row[0];
        }
        Ok(Self { after, parents, brought: commit, before: None })
    }

    fn outside(&self, id: &str) -> Option<&str> {
        self.parents[id][1..].iter().copied().find(|&other| other != self.brought && !self.parents.contains_key(other))
    }
}

fn graph(root: &Path, commit: &str, tip: &str) -> Found<String> {
    said(root, &["rev-list", "--ancestry-path", "--parents", tip, &format!("^{commit}"), "--"])
}

// Merge bases are always object IDs. A caller may name a branch instead, and
// its spelling is part of the receipt when the branch itself is the tip.
fn commit_id(root: &Path, name: &str) -> Found<String> {
    if is_object_id(name) {
        return Ok(name.into());
    }
    let id = said(root, &["rev-parse", "--verify", &format!("{name}^{{commit}}")])?;
    if is_object_id(&id) { Ok(id) } else { Err(incomplete("rev-parse")) }
}

fn arrival(root: &Path, commit: &str, tip: &str) -> Found<(String, Option<String>)> {
    if commit_id(root, commit)? == tip {
        return Ok((commit.into(), None));
    }
    let text = graph(root, commit, tip)?;
    let line = Line::read(&text, commit, tip)?;
    Ok((line.brought.into(), line.before.map(String::from)))
}

pub fn came(root: &Path, commit: &str, tip: &str) -> Found<(String, Option<String>)> {
    original(root, &[commit, tip], true)?;
    arrival(root, commit, &commit_id(root, tip)?)
}

fn merged(root: &Path, commit: &str, tip: &str) -> Found<Option<String>> {
    let text = graph(root, commit, tip)?;
    let line = Line::read(&text, commit, tip)?;
    if let Some(before) = line.before {
        if diff(root, before, line.brought)?.is_empty() {
            // An empty merge can follow an earlier squash.
            return copy_of(root, commit, before);
        }
        return Ok(matches_merge(root, line.brought, before, commit)?.then(|| line.brought.into()));
    }
    // A fast-forward may have brought the main line into the topic, losing its work.
    for id in &line.after {
        let parents = &line.parents[id];
        if let Some(other) = line.outside(id)
            && (parents.len() > 2 || !matches_merge(root, id, parents[0], other)?)
        {
            return Ok(None);
        }
    }
    Ok(Some(commit.into()))
}

struct Patch<'a> {
    id: &'a str,
    before: &'a str,
    key: &'a str,
    paths: Vec<(&'a str, Option<&'a str>)>,
}

/// Parse statuses before interpreting the next field as a header. A name can
/// itself begin with SOH or a newline.
fn patches(log: &str) -> Found<Vec<Patch<'_>>> {
    let bad = || incomplete("log");
    let mut fields = log.split_terminator('\0').peekable();
    let mut result = Vec::new();
    while let Some(header) = fields.next() {
        let (head, key) = header.strip_prefix('\x01').and_then(|s| s.split_once('\n')).ok_or_else(bad)?;
        let mut ids = head.split_ascii_whitespace();
        let id = ids.next().filter(|s| is_object_id(s)).ok_or_else(bad)?;
        let before = ids.next();
        let mut paths = Vec::new();
        while fields.peek().is_some_and(|s| !s.starts_with('\x01')) {
            let status = fields.next().ok_or_else(bad)?.trim_start_matches('\n');
            if status.is_empty() {
                continue;
            }
            let name = fields.next().ok_or_else(bad)?;
            let mut renamed = None;
            if status.starts_with(['R', 'C']) {
                let to = fields.next().ok_or_else(bad)?;
                if status.starts_with('R') {
                    renamed = Some(to);
                }
                paths.push((to, None));
            }
            paths.push((name, renamed));
        }
        // A first-parent walk can include an unrelated root. It has no preimage for a trial merge.
        if let Some(before) = before {
            result.push(Patch { id, before, key, paths });
        }
    }
    Ok(result)
}

fn copy_from(root: &Path, commit: &str, tip: &str, base: &str) -> Found<Option<String>> {
    let mut names: HashSet<_> = diff(root, base, commit)?.into_iter().collect();
    if names.is_empty() {
        return Ok(Some(tip.into()));
    }
    let own = said(
        root,
        &["log", "--no-merges", "--no-show-signature", "--format=%at %ae %an %s", &format!("{base}..{commit}"), "--"],
    )?;
    let keys: HashSet<_> = base::text::lines(&own).collect();
    let log = said(
        root,
        &[
            "log",
            "--first-parent",
            "--diff-merges=first-parent",
            "-n",
            LOOKED,
            "-M",
            "-z",
            "--name-status",
            "--relative",
            "--no-color",
            "--no-ext-diff",
            "--no-show-signature",
            "--ignore-submodules=none",
            "--format=%x01%H %P%n%at %ae %an %s",
            &format!("{base}..{tip}"),
            "--",
        ],
    )?;
    let mut row = Vec::new();
    let mut broken = false;
    for patch in patches(&log)?.into_iter().rev() {
        for &(name, to) in &patch.paths {
            if let Some(to) = to
                && names.contains(name)
            {
                names.insert(to.to_owned());
            }
        }
        let files: Vec<_> = patch.paths.iter().map(|p| p.0).filter(|s| is_code(s)).collect();
        if files.is_empty() {
            continue;
        }
        if keys.contains(patch.key) {
            row.push(patch.before);
        } else {
            broken |= !row.is_empty();
            row.clear();
        }
        // Never take a tail of an interrupted rebase. It could hide a conflict in the first part.
        if (!row.is_empty() || files.iter().all(|s| names.contains(*s)))
            && (!broken || row.len() == keys.len())
            && matches_merge(root, patch.id, row.first().copied().unwrap_or(patch.before), commit)?
        {
            return Ok(Some(patch.id.into()));
        }
    }
    Ok(None)
}

fn copy_of(root: &Path, commit: &str, tip: &str) -> Found<Option<String>> {
    let Some(base) = common(root, commit, &[tip])?.into_iter().next() else { return Ok(None) };
    copy_from(root, commit, tip, &base)
}

pub fn copied(root: &Path, commit: &str, tip: &str) -> Found<Option<String>> {
    original(root, &[commit, tip], true)?;
    copy_of(root, commit, tip)
}

/// The oldest point demonstrably on the main line. Stop at a discontinuity in
/// each local reflog. Older entries can describe a discarded history.
fn settled(root: &Path, found: &str, tip: &str, main: &str, tips: &Tips) -> Found<(String, usize)> {
    if found == tip {
        return Ok((found.into(), 0));
    }
    let text = graph(root, found, tip)?;
    let line = Line::read(&text, found, tip)?;
    if line.before.is_some() {
        return Err(incomplete("rev-list"));
    }
    let Some(last) = line.after.iter().position(|id| line.outside(id).is_some()) else {
        return Ok((found.into(), line.after.len()));
    };
    let here: HashSet<_> = line.after.iter().copied().chain([found]).collect();
    let mut had = HashSet::new();
    for (name, _) in tips {
        let prefix = if name == main { "refs/heads/" } else { "refs/remotes/" };
        let log = said(root, &["log", "-g", "--no-show-signature", "--format=%H", &format!("{prefix}{name}"), "--"])?;
        had.extend(log.lines().take_while(|id| here.contains(id)).map(String::from));
    }
    for i in (last..=line.after.len()).rev() {
        let id = line.after.get(i).copied().unwrap_or(found);
        if i == last || had.contains(id) {
            return Ok((id.into(), i));
        }
    }
    Err(incomplete("log -g"))
}

pub fn received(root: &Path, commit: &str) -> Found<Option<Receipt>> {
    let history = History::read(root)?;
    if commit.is_empty() || !present(root, commit)? {
        return wrong(absent(commit));
    }
    let (main, tips) = main_tips(root)?;
    let id = commit_id(root, commit)?;
    for (i, (name, tip)) in tips.iter().enumerate() {
        history.check(root, &[commit, tip], true)?;
        // Ask even on a fast-forward: an unsupported merge-tree has its own diagnostic.
        if i == 0 && !matches_merge(root, commit, commit, commit)? {
            return Ok(None);
        }
        if id == *tip {
            return Ok(Some(Receipt { commit: commit.into(), into: name.clone(), commits_after_it: 0 }));
        }
        let Some(base) = common(root, commit, &[tip])?.into_iter().next() else { continue };
        let found = if base == id { merged(root, commit, tip)? } else { copy_from(root, commit, tip, &base)? };
        if let Some(found) = found {
            let (commit, commits_after_it) = settled(root, &found, tip, &main, &tips)?;
            return Ok(Some(Receipt { commit, into: name.clone(), commits_after_it }));
        }
    }
    Ok(None)
}

pub fn line_from(root: &Path, got: &Receipt) -> Found<Vec<String>> {
    let history = History::read(root)?;
    let Some((_, tip)) = branches(root, None)?.into_iter().find(|p| p.0 == got.into) else {
        return wrong(format!("branch {} disappeared", got.into));
    };
    history.check(root, &[&got.commit, &tip], true)?;
    let later = said(root, &["rev-list", "--first-parent", "-n", LOOKED, &format!("{}..{tip}", got.commit), "--"])?;
    if later.lines().any(|id| !is_object_id(id)) {
        return Err(incomplete("rev-list"));
    }
    Ok(std::iter::once(got.commit.clone()).chain(later.lines().map(String::from)).collect())
}

fn left(root: &Path, commit: &str) -> Found<Vec<String>> {
    let history = History::read(root)?;
    let (_, tips) = main_tips(root)?;
    let mut names = vec![commit];
    names.extend(tips.iter().map(|p| p.1.as_str()));
    history.check(root, &names, true)?;
    let mut sides = Vec::new();
    for (_, tip) in tips {
        if !is_ancestor(root, commit, &tip)? {
            sides.push(tip);
        } else if let Some(before) = arrival(root, commit, &tip)?.1 {
            sides.push(before);
        }
    }
    if sides.is_empty() {
        return Ok(vec![]);
    }
    common(root, commit, &sides.iter().map(String::as_str).collect::<Vec<_>>())
}

pub fn left_at(root: &Path, commit: &str) -> Found<Option<String>> {
    Ok(left(root, commit)?.into_iter().next())
}

pub fn updated(root: &Path, seen: &str, commit: &str) -> Found<bool> {
    if alike(root, seen, commit)? {
        return Ok(true);
    }
    if !settings(root)?.merged {
        return Ok(false);
    }
    let mut bases = left(root, commit)?;
    if bases.is_empty() {
        if !is_ancestor(root, seen, commit)? {
            let Some(found) = copied(root, seen, commit)? else { return Ok(false) };
            return Ok(diff(root, &found, commit)?.is_empty());
        }
        let merge =
            said(root, &["rev-list", "--first-parent", "--merges", "--parents", "-n", "1", commit, &format!("^{seen}"), "--"])?;
        bases.extend(merge.split_whitespace().nth(2).map(String::from));
    }
    for base in bases {
        if joined(root, commit, &base, seen)? {
            return Ok(true);
        }
    }
    Ok(false)
}
