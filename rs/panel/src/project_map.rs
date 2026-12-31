//! The map of each project, by the crate `map`, which gets from here what Git tracks. It is kept until the last commit, the index,
//! a file that declares pieces, `agentic.json` or the day is another.
use std::collections::{BTreeSet, HashMap};
use std::sync::{Arc, Mutex};

use map::{Commit, Graph, Project, Unread};

use crate::changes::changes;
use crate::clock::now;
use crate::files::{MANIFEST, base_name, blocked, join, load, prefix, real};
use crate::json::Json;
use crate::panel_git::run;
use crate::raw::{Feature, Raw};
use crate::refs::{Id, state};
use crate::sync::{locked, within};
use crate::text::{clean, from_system};
use crate::trouble::{Found, Trouble, wrong};

/// Seconds that an answer waits for a map. One that takes more is kept when it ends.
const SECONDS: u64 = 5;
/// Commits whose files are asked for: a piece can be quiet for long. Fewer when those say too much.
const COMMITS: [&str; 2] = ["--max-count=2000", "--max-count=100"];
/// Bytes of them that are kept.
const ROOM: usize = 8_000_000;
/// Ranges of commits whose files are kept, and merges of a feature that are looked at.
const RANGES: usize = 500;
const MERGES: usize = 5;
/// Seconds until commits that Git could not say are asked for again. Meanwhile the map is drawn without them.
const AGAIN: i64 = 60;

/// The last commit, the marks of the index and of the files, and the day.
type Key = (String, u64, u64, i64);
/// Project and two commits -> the files between them.
type Ranges = HashMap<(String, String), Arc<Vec<String>>>;
/// Project and feature -> all that its last chain comes from, and that chain.
type Chains = HashMap<(String, String), Arc<Mutex<(String, String)>>>;

#[derive(Default)]
struct Kept {
    key: Option<Key>,
    index: Option<String>,
    declared: Vec<String>,
    graph: Option<Arc<Graph>>,
    /// What Git says of the commits up to one, which is always the same.
    commits: Option<(String, String)>,
    /// The commit up to which Git could not say them, and when.
    failed: Option<(String, i64)>,
}

/// The marks of the index and of the files that a map comes from.
fn marks(root: &str, index: Option<&str>, declared: &[String]) -> (u64, u64) {
    let places = [real(&join(root, MANIFEST))].into_iter().chain(declared.iter().map(|name| join(root, name)));
    (state(index.map(crate::text::path)), state(places.map(|place| crate::text::path(&place))))
}

#[derive(Default)]
pub struct Maps {
    held: Mutex<HashMap<String, Arc<Mutex<Kept>>>>,
    ranges: Mutex<Ranges>,
    pub(crate) marks: Mutex<crate::given::Marks>,
    pub(crate) chains: Mutex<Chains>,
}

impl Maps {
    /// The answer of `/map`, of a project of the list.
    pub fn answer(self: &Arc<Self>, root: &str, listed: &[String]) -> Found<String> {
        locked(&self.held).retain(|root, _| listed.contains(root));
        let (own, folder) = (Arc::clone(self), root.to_string());
        let graph = within(&format!("map {root}"), SECONDS, move || own.graph(&folder)).or_else(wrong)??;
        Ok(graph.answer().to_json())
    }

    pub fn graph(&self, root: &str) -> Found<Arc<Graph>> {
        let own = Arc::clone(locked(&self.held).entry(root.into()).or_default());
        let mut kept = locked(&own); // who asks for the same meanwhile takes what this one finds
        let (index, head) = match run(root, &["rev-parse", "--absolute-git-dir", "--revs-only", "--quiet", "HEAD"]) {
            Ok(said) => {
                let said = from_system(&said);
                let (folder, head) = said.split_once('\n').unwrap_or((&said, ""));
                (Some(join(folder, "index")), head.trim_end().to_string())
            }
            Err(Trouble::Other(why)) if why.contains("not a git repository") => (None, String::new()),
            Err(trouble) => return Err(trouble),
        };
        let listed = marks(root, index.as_deref(), &[]).0; // before its names are asked for
        let key = |declared: &[String]| (head.clone(), listed, marks(root, None, declared).1, now().div_euclid(86_400));
        let waits = kept.failed.as_ref().is_some_and(|(of, at)| *of == head && now() - at < AGAIN);
        let whole = waits || kept.failed.is_none();
        if let Some(graph) = kept.graph.as_ref().filter(|_| whole && kept.key.as_ref() == Some(&key(&kept.declared))) {
            return Ok(graph.clone());
        }
        let files = if index.is_some() { names(&run(root, &["ls-files", "-z"])?) } else { Vec::new() };
        let declared: Vec<String> = map::declares(&files).map(str::to_string).collect();
        let key = key(&declared); // before they are read: what changes meanwhile is read again
        if !waits && kept.commits.as_ref().is_none_or(|(of, _)| *of != head) {
            kept.commits = commits(root, &head).map(|said| (head.clone(), said));
            kept.failed = kept.commits.is_none().then(|| (head.clone(), now()));
        }
        let commits = kept.commits.as_ref().map(|(_, said)| told(said));
        let home = [real(root)];
        let read = |name: &str| {
            if blocked(root, name) {
                return Err(Unread::Closed);
            }
            prefix(&join(root, name), map::FILE as u64 + 1, &home).map_err(|_| Unread::Closed)
        };
        let manifest = load(&join(root, MANIFEST), &home).ok();
        let graph = Arc::new(map::graph(&Project {
            name: &clean(base_name(root)),
            files: &files,
            commits: commits.as_deref(),
            read: &read,
            map: manifest.as_ref().and_then(|said| said.get("map")),
            today: key.3,
        }));
        (kept.key, kept.declared, kept.graph, kept.index) = (Some(key), declared, Some(graph.clone()), index);
        Ok(graph)
    }

    /// The key of the last map, if its files are the same. It asks Git nothing.
    pub(crate) fn same(&self, root: &str) -> Option<Key> {
        let own = Arc::clone(locked(&self.held).get(root)?);
        let kept = locked(&own);
        let now = marks(root, kept.index.as_deref(), &kept.declared);
        kept.key.clone().filter(|key| (key.1, key.2) == now)
    }

    /// The files that the branch of a feature changed: against the main line, those that are not committed, and what was merged.
    pub fn changed(&self, raw: &Raw, feature: &Feature) -> BTreeSet<String> {
        let main = raw.main.as_deref();
        let tree =
            raw.worktrees.iter().find(|tree| feature.own && tree.path == feature.worktree && tree.branch.as_deref() != main);
        let branch = |one: &&crate::history::Branch| one.feature.as_ref() == Some(&feature.key) && Some(&*one.name) != main;
        let tip = tree.and_then(|tree| tree.head.as_ref()).or_else(|| Some(&raw.branches.iter().find(branch)?.tip));
        let base = raw.branches.iter().find(|one| Some(&*one.name) == main).map(|one| &one.tip);
        let merges = raw.merges.iter().filter(|one| one.names == [feature.key.as_str()]).take(MERGES);
        let ranges = merges.map(|one| format!("{}^1...{}", one.commit, one.tip));
        let ranges = ranges.chain(base.zip(tip).map(|(base, tip): (&Id, &Id)| format!("{base}...{tip}")));
        let mut found: BTreeSet<String> = ranges.flat_map(|range| self.range(&raw.root, range).to_vec()).collect();
        if let Some(tree) = tree.filter(|tree| tree.there && tree.uncommitted.is_some_and(|count| count > 0)) {
            let others: Vec<String> =
                raw.worktrees.iter().map(|one| &one.path).filter(|path| **path != tree.path).cloned().collect();
            if let Ok(said) = changes(&tree.path, &others, tree.head.as_ref()) {
                found.extend(said.0.iter().cloned());
            }
        }
        found
    }

    /// The files between two commits, which never change. What could not be read is asked again.
    fn range(&self, root: &str, range: String) -> Arc<Vec<String>> {
        let key = (root.to_string(), range);
        if let Some(found) = locked(&self.ranges).get(&key) {
            return found.clone();
        }
        let Ok(said) = run(root, &["diff", "--name-only", "--no-renames", "-z", &key.1, "--"]) else { return Arc::default() };
        let found = Arc::new(names(&said));
        let mut kept = locked(&self.ranges);
        if kept.len() >= RANGES {
            kept.clear();
        }
        kept.insert(key, found.clone());
        found
    }
}

/// The names that Git gives, each one once: in a conflict it says one several times.
fn names(said: &[u8]) -> Vec<String> {
    let mut found: Vec<String> = said.split(|&byte| byte == 0).filter(|name| !name.is_empty()).map(from_system).collect();
    found.dedup();
    found
}

/// The commits up to this one with their files, below the folder of the project. None when Git does not say them.
fn commits(root: &str, head: &str) -> Option<String> {
    let ask = |most: &&str| {
        let form = "--format=%x01%ct%x02%s";
        let quiet = ["--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", "--no-merges", "--encoding=UTF-8"];
        let args = [&["log", "-z", most, form, "--name-only", "--relative"], &quiet[..], &[head, "--"]].concat();
        run(root, &args).ok()
    };
    let mut said = if head.is_empty() { Vec::new() } else { COMMITS.iter().find_map(ask)? };
    said.truncate(ROOM);
    Some(from_system(&said))
}

fn told(said: &str) -> Vec<Commit<'_>> {
    let mut found: Vec<Commit> = Vec::new();
    for part in said.split('\0') {
        // The first name of each commit comes after an end of line.
        let part = part.strip_prefix('\n').unwrap_or(part);
        if let Some((at, text)) = part.strip_prefix('\u{1}').and_then(|head| head.split_once('\u{2}')) {
            found.push(Commit { at: at.parse().unwrap_or_default(), text, files: Vec::new() });
        } else if let Some(last) = found.last_mut().filter(|_| !part.is_empty()) {
            last.files.push(part);
        }
    }
    found
}
