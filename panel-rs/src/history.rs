//! The commits of a repository, the line that holds each one, and the merges into the main line.
use std::collections::{BTreeSet, HashMap, HashSet};
use std::sync::{Arc, LazyLock, Mutex};

use crate::files::{is_file, join};
use crate::panel_git::{LARGEST, run};
use crate::patterns::merged_branch;
use crate::record::record;
use crate::refs::{Id, Tips, main_line, state};
use crate::sync::locked;
use crate::text::{clean_lines, decoded, path, strip};
use crate::trouble::{Found, Trouble};

const COMMITS: usize = 20_000;
const BRANCHES: usize = 500;
const AHEAD: usize = 5000;
/// The last second of the year 9999.
const LATEST: i64 = 253_402_300_799;

record! {
    /// A commit. `on` is the branch that holds it, and `merge` the one that brought it to the main line.
    Commit {
        id: Id,
        parents: Vec<Id>,
        at: Option<i64>,
        on: Option<Id>,
        merge: Option<Id>,
        text: Id,
        names: Vec<String>,
    }
}

record! {
    /// A branch. `commits`: ahead of the main line, None past a limit. `first`: when it began.
    Branch {
        name: String,
        tip: Id,
        at: Option<i64>,
        commits: Option<usize>,
        first: Option<i64>,
        feature: Option<String>,
    }
}

record! {
    Merge {
        commit: Id,
        at: Option<i64>,
        text: Id,
        tip: Id,
        commits: usize,
        branch: Option<String>,
        first: Option<i64>,
        names: Vec<String>,
    }
}

/// Where a digest of a spec was committed first, and when.
pub type Approvals = HashMap<String, (Id, Option<i64>)>;

/// The commits of every branch and worktree, newest first, the branches, and the merges into the main line from the newest.
#[derive(Clone, Debug, Default)]
pub struct History {
    pub commits: Vec<Commit>,
    pub branches: Vec<Branch>,
    pub merges: Vec<Merge>,
    /// The branches that are left out.
    pub left: usize,
    /// The history lacks the parents of some commits.
    pub cut: bool,
}

/// What a project knows of its history: `searched` when the approvals were looked for, and why they could not be read.
#[derive(Clone, Default)]
pub struct Known {
    pub history: Arc<History>,
    pub approvals: Arc<Approvals>,
    pub searched: bool,
    pub unread: Option<String>,
}

type State = (Tips, Vec<Id>, u64);

/// Git folder of a repository -> its last history: a commit never changes.
static READ: LazyLock<Mutex<HashMap<String, (State, Known)>>> = LazyLock::new(Mutex::default);

fn time_of(said: &[u8]) -> Option<i64> {
    let said =
        std::str::from_utf8(said).ok().filter(|said| !said.is_empty() && said.bytes().all(|byte| byte.is_ascii_digit()))?;
    said.parse().ok().filter(|at| *at <= LATEST)
}

fn ids(said: &[u8]) -> impl Iterator<Item = &str> {
    std::str::from_utf8(said).unwrap_or_default().split_ascii_whitespace()
}

fn commits(root: &str, heads: &[Id]) -> Found<Vec<Commit>> {
    let most = format!("--max-count={COMMITS}");
    let mut args = vec!["log", "-z", &most, "--encoding=UTF-8", "--format=%H%x00%P%x00%ct%x00%B", "--branches"];
    args.extend(heads.iter().map(|head| &**head));
    args.push("--");
    let said = run(root, &args)?;
    let mut known: HashSet<Id> = HashSet::new();
    let mut kept = |id: &str| {
        let id = known.get(id).cloned().unwrap_or_else(|| id.into());
        known.insert(id.clone());
        id
    };
    let parts: Vec<&[u8]> = said.split(|&byte| byte == 0).collect();
    let commits = parts.as_chunks::<4>().0.iter().map(|part| Commit {
        id: kept(std::str::from_utf8(part[0]).unwrap_or_default()),
        parents: ids(part[1]).map(&mut kept).collect(),
        at: time_of(part[2]),
        on: None,
        merge: None,
        text: clean_lines(strip(&decoded(&part[3][..part[3].len().min(4000)])), 1000).into(),
        names: Vec::new(),
    });
    Ok(commits.collect())
}

/// The commits by the line that holds them: first the main line, then the branch that adds the fewest.
struct Lines<'a> {
    commits: &'a [Commit],
    places: HashMap<&'a str, usize>,
    on: Vec<Option<&'a str>>,
    shallow: &'a HashSet<String>,
}

impl<'a> Lines<'a> {
    fn free(&self, commit: &str) -> Option<usize> {
        self.places.get(commit).copied().filter(|&place| self.on[place].is_none())
    }

    fn is_held(&self, commit: &str) -> bool {
        self.places.get(commit).is_some_and(|&place| self.on[place].is_some())
    }

    /// The commits from `tip` back, by first parents, up to one that a line holds; and whether it does get there.
    fn first_parents(&self, tip: Option<&'a str>) -> (Vec<usize>, bool) {
        let (mut found, mut seen) = (Vec::new(), HashSet::new());
        let Some(mut tip) = tip else { return (found, false) };
        while let Some(place) = self.free(tip).filter(|place| seen.insert(*place)) {
            found.push(place);
            match self.commits[place].parents.first() {
                Some(parent) => tip = parent,
                None => return (found, !self.shallow.contains(tip)),
            }
        }
        (found, self.is_held(tip))
    }

    /// Every commit that `tip` holds and no line does, up to a limit.
    fn held(&self, tip: &'a str, limit: usize) -> Vec<usize> {
        let (mut found, mut seen, mut waiting) = (Vec::new(), HashSet::new(), vec![tip]);
        while found.len() <= limit {
            let Some(commit) = waiting.pop() else { break };
            if let Some(place) = self.free(commit).filter(|place| seen.insert(*place)) {
                found.push(place);
                waiting.extend(self.commits[place].parents.iter().map(|parent| &**parent));
            }
        }
        found
    }

    /// When the work of a line began: its first commit; None when the history does not say.
    fn start(&self, tip: &'a str) -> Option<i64> {
        let (line, whole) = self.first_parents(Some(tip));
        self.commits[*line.last().filter(|_| whole)?].at
    }
}

/// The commits whose parents a clone with part of the history does not have.
fn shallow(common: &str) -> Found<HashSet<String>> {
    let place = join(common, "shallow");
    if !is_file(&place) {
        return Ok(HashSet::new());
    }
    let mut said = Vec::new();
    std::io::Read::read_to_end(&mut std::io::Read::take(std::fs::File::open(path(&place))?, LARGEST), &mut said)?;
    Ok(decoded(&said).split_whitespace().map(str::to_string).collect())
}

fn read(root: &str, common: &str, tips: &Tips, heads: &[Id]) -> Found<History> {
    let mut commits = if tips.is_empty() && heads.is_empty() { Vec::new() } else { commits(root, heads)? };
    let (shallow, main) = (shallow(common)?, main_line(tips));
    let mut lines = Lines {
        commits: &commits,
        places: commits.iter().enumerate().map(|(place, commit)| (&*commit.id, place)).collect(),
        on: vec![None; commits.len()],
        shallow: &shallow,
    };
    let time = |tip: &str| lines.places.get(tip).and_then(|&place| commits[place].at).unwrap_or(0);
    let times: Vec<i64> = tips.iter().map(|(_, tip)| time(tip)).collect();
    let by_tip: HashMap<&str, &str> =
        tips.iter().filter(|(name, _)| Some(&**name) != main).map(|(name, tip)| (&**tip, &**name)).collect();
    let (mut merges, mut brought): (Vec<Merge>, Vec<Option<Id>>) = (Vec::new(), vec![None; commits.len()]);
    let tip = main.and_then(|main| tips.iter().find(|(name, _)| name == main)).map(|(_, tip)| &**tip);
    for place in lines.first_parents(tip).0.into_iter().rev() {
        let said = &commits[place];
        lines.on[place] = main;
        for side in said.parents.iter().skip(1) {
            let held = lines.held(side, COMMITS);
            merges.push(Merge {
                commit: said.id.clone(),
                at: said.at,
                text: said.text.clone(),
                tip: side.clone(),
                commits: held.len(),
                branch: merged_branch(&said.text).or_else(|| by_tip.get(&**side).copied()).map(str::to_string),
                first: lines.start(side),
                names: Vec::new(),
            });
            for one in held {
                lines.on[one] = main;
                brought[one] = Some(said.id.clone());
            }
            brought[place] = Some(said.id.clone());
        }
    }
    merges.reverse();
    let mut order: Vec<usize> = (0..tips.len()).collect();
    order.sort_by_key(|&place| (Some(&*tips[place].0) != main, -times[place]));
    let mut open = Vec::new();
    for &place in order.iter().take(BRANCHES) {
        let (name, tip) = &tips[place];
        let held = if Some(&**name) == main { Vec::new() } else { lines.held(tip, AHEAD) };
        let branch = Branch {
            name: name.clone(),
            tip: tip.clone(),
            at: Some(times[place]).filter(|at| *at != 0),
            commits: Some(held.len()).filter(|count| *count <= AHEAD),
            first: if main.is_some() && !held.is_empty() { lines.start(tip) } else { None },
            feature: None,
        };
        open.push((held, place, branch));
    }
    let mut fewest: Vec<_> = open.iter().map(|(held, place, _)| (held, *place)).collect();
    fewest.sort_by_key(|(held, _)| held.len());
    for (held, place) in fewest {
        held.iter().for_each(|&one| {
            lines.on[one].get_or_insert(&tips[place].0);
        });
    }
    let lacks = |commit: &Commit| commit.parents.iter().any(|parent| !lines.places.contains_key(&**parent));
    let cut = !shallow.is_empty() || commits.iter().any(lacks);
    let named: HashMap<&str, Id> = tips.iter().map(|(name, _)| (&**name, name.as_str().into())).collect();
    let on: Vec<Option<Id>> = lines.on.iter().map(|on| named.get((*on)?).cloned()).collect();
    for ((commit, on), merge) in commits.iter_mut().zip(on).zip(brought) {
        (commit.on, commit.merge) = (on, merge);
    }
    let branches = open.into_iter().map(|(_, _, branch)| branch).collect();
    Ok(History { commits, branches, merges, left: tips.len().saturating_sub(BRANCHES), cut })
}

/// The digests of specs that a line of a change adds.
fn digests(line: &[u8]) -> impl Iterator<Item = String> {
    const NAME: &[u8] = b"\"spec_digest\"";
    let places = line.windows(NAME.len()).enumerate().filter(|(_, part)| *part == NAME).map(|(place, _)| place + NAME.len());
    places.filter_map(|place| {
        let rest = line[place..].trim_ascii_start().strip_prefix(b":")?.trim_ascii_start().strip_prefix(b"\"")?;
        let digest = rest.get(..64).filter(|_| rest.get(64) == Some(&b'"'))?;
        std::str::from_utf8(digest).ok().filter(|said| crate::events::is_commit(said)).map(str::to_string)
    })
}

/// Digest of a spec -> the first commit whose list of features has it, and its time.
fn approvals(root: &str, heads: &[Id]) -> Found<Approvals> {
    let mut args = vec!["log", "-p", "-U0", "--no-ext-diff", "--no-textconv", "--no-color", "--format=%x00%H %ct", "--branches"];
    args.extend(heads.iter().map(|head| &**head));
    args.extend(["--", "feature_list.json"]);
    let said = run(root, &args)?;
    let (mut found, mut commit): (Approvals, (Id, Option<i64>)) = (HashMap::new(), ("".into(), None));
    for line in said.split(|&byte| matches!(byte, b'\n' | b'\r')) {
        // From the newest commit to the oldest, which stays.
        if let Some(head) = line.strip_prefix(b"\0") {
            let place = head.iter().position(|&byte| byte == b' ').unwrap_or(head.len());
            commit = (
                std::str::from_utf8(&head[..place]).unwrap_or_default().into(),
                time_of(head.get(place + 1..).unwrap_or_default()),
            );
        } else if line.starts_with(b"+") {
            found.extend(digests(line).map(|digest| (digest, commit.clone())));
        }
    }
    Ok(found)
}

/// Commit -> the one that it merges, of commits that no branch holds: a merge that failed never got to the main line.
pub fn sides(root: &str, commits: &[&str]) -> Found<HashMap<Id, Id>> {
    let mut args = vec!["log", "--no-walk", "--ignore-missing", "--format=%H %P"];
    args.extend(commits);
    args.push("--");
    let said = run(root, &args)?;
    let each = said.split(|&byte| byte == b'\n').map(|line| ids(line).collect::<Vec<_>>());
    Ok(each.filter(|one| one.len() > 2).map(|one| (one[0].into(), one[2].into())).collect())
}

/// The history of a repository, and in `approvals` where each of `digests` was committed. It is read again only when a branch
/// has moved.
pub fn history(root: &str, common: &str, tips: &Tips, heads: &[Id], digests: &BTreeSet<String>) -> Found<Known> {
    let now = (tips.clone(), heads.to_vec(), state([path(&join(common, "shallow"))]));
    let before = locked(&READ).get(common).cloned();
    let (moved, mut known) = before.map_or((true, Known::default()), |(before, known)| (before != now, known));
    let lacks = |known: &Known| digests.iter().any(|digest| !known.approvals.contains_key(digest));
    std::thread::scope(|scope| -> Found<()> {
        // What approvals say is asked beside the commits: a repository without commits gives none.
        let look = (moved || !known.searched && !known.history.commits.is_empty())
            && lacks(&known)
            && !(tips.is_empty() && heads.is_empty());
        let asked = look.then(|| scope.spawn(|| approvals(root, heads)));
        if moved {
            known.history = Arc::new(read(root, common, tips, heads)?);
            (known.searched, known.unread) = (false, None);
        }
        match asked.map(|asked| asked.join().unwrap_or_else(|_| Err(Trouble::Other("they could not be read".into())))) {
            Some(Ok(found)) => (known.approvals, known.searched, known.unread) = (Arc::new(found), true, None),
            Some(Err(trouble)) => {
                known.searched = !matches!(trouble, Trouble::Late(_)); // the commits are known all the same
                known.unread = Some(trouble.said().into());
            }
            None => {}
        }
        Ok(())
    })?;
    locked(&READ).insert(common.into(), (now, known.clone()));
    Ok(known)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_digest_is_found_in_the_line_that_adds_it() {
        let one = "a".repeat(64);
        let found = |line: String| digests(line.as_bytes()).collect::<Vec<_>>();
        assert_eq!(found(format!("+ \"spec_digest\" : \"{one}\", \"spec_digest\":\"{one}\"")), [one.clone(), one.clone()]);
        assert!(found(format!("+\"spec_digest\": \"{one}b\"")).is_empty());
        assert!(found(format!("+\"spec_digest\": \"{}\"", &one[1..])).is_empty());
        assert!(found("+\"spec_digest\"".into()).is_empty());
    }

    #[test]
    fn a_time_has_an_end() {
        assert_eq!((time_of(b"12"), time_of(b""), time_of(b"-1"), time_of(b"253402300800")), (Some(12), None, None, None));
    }
}
