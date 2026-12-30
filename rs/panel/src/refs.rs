//! The branches and the worktrees of a repository, asked to git only when its folder has changed.
use std::collections::HashMap;
use std::fs;
use std::hash::{DefaultHasher, Hash, Hasher};
use std::path::Path;
use std::sync::{Arc, LazyLock, Mutex};

use crate::files::{base_name, is_folder, is_there, join, mark_of, real};
use crate::panel_git::run;
use crate::record::record;
use crate::sync::locked;
use crate::text::{clean, from_system, path};
use crate::trouble::{Found, Trouble, wrong};

const MAIN_LINES: [&str; 2] = ["main", "master"];
/// Worktrees of a repository whose marks are looked at.
const TREES: usize = 5000;

pub type Id = Arc<str>;

record! {
    /// A worktree. Without a branch it has None, and one whose folder is gone is not there.
    Tree {
        path: String,
        name: String,
        branch: Option<String>,
        head: Option<Id>,
        there: bool,
        /// How many features it lists; None: not read.
        features: Option<usize>,
        uncommitted: Option<usize>,
        /// The newest time among the uncommitted files.
        edited: Option<i64>,
        /// Whether its list of features is not committed.
        listed: bool,
    }
}

impl Tree {
    pub fn new(path: String, name: String, there: bool) -> Self {
        Tree { path, name, branch: None, head: None, there, features: None, uncommitted: None, edited: None, listed: false }
    }

    /// A project without a repository of its own.
    pub fn alone(root: &str) -> Self {
        Tree::new(root.into(), clean(base_name(root)), true)
    }
}

/// The git folder that the worktrees of a project share, and whether the project is only a folder of the repository of another.
#[derive(Clone, Debug, PartialEq)]
pub struct Repository {
    pub common: String,
    pub nested: bool,
}

/// The repository of a project; None without git.
pub fn repository(root: &str) -> Found<Option<Repository>> {
    let said = match run(root, &["rev-parse", "--is-inside-work-tree", "--show-cdup", "--git-common-dir"]) {
        Err(Trouble::Other(why)) if why.contains("not a git repository") && !is_there(&join(root, ".git")) => return Ok(None),
        said => said?,
    };
    let mut parts = said.splitn(3, |&byte| byte == b'\n');
    let (inside, up, common) = (parts.next(), parts.next().unwrap_or_default(), parts.next().unwrap_or_default());
    if inside != Some(b"true") {
        return wrong("its git repository has no working tree here");
    }
    let common = from_system(common.strip_suffix(b"\n").unwrap_or(common));
    Ok(Some(Repository { common: real(&join(root, &common)), nested: !up.is_empty() }))
}

/// The branches of this machine, by their names, each with its last commit.
pub type Tips = Vec<(String, Id)>;

pub fn tips(root: &str) -> Found<Tips> {
    let said = run(root, &["for-each-ref", "--format=%(objectname) %(refname:lstrip=2)", "refs/heads"])?;
    let mut found: Tips = Vec::new();
    for line in said.split(|&byte| byte == b'\n').filter(|line| !line.is_empty()) {
        let line = shown(line);
        let (commit, name) = line.split_once(' ').unwrap_or((&line, ""));
        let name = clean(name);
        match found.iter_mut().find(|(known, _)| *known == name) {
            Some(known) => known.1 = commit.into(),
            None => found.push((name, commit.into())),
        }
    }
    Ok(found)
}

/// Text of git, where a byte that is no text is written with its number.
fn shown(said: &[u8]) -> String {
    let mut found = String::new();
    for part in said.utf8_chunks() {
        found.push_str(part.valid());
        part.invalid().iter().for_each(|byte| found.push_str(&format!("\\x{byte:02x}")));
    }
    found
}

pub fn main_line(tips: &Tips) -> Option<&'static str> {
    MAIN_LINES.into_iter().find(|name| tips.iter().any(|(branch, _)| branch == name))
}

pub fn worktrees(root: &str) -> Found<Vec<Tree>> {
    let (said, end) = match run(root, &["worktree", "list", "--porcelain", "-z"]) {
        Err(Trouble::Other(_)) => (run(root, &["worktree", "list", "--porcelain"])?, b'\n'), // before git 2.36
        said => (said?, 0),
    };
    let mut found: Vec<Tree> = Vec::new();
    for line in said.split(|&byte| byte == end) {
        let place = line.iter().position(|&byte| byte == b' ').unwrap_or(line.len());
        let (word, value) = (&line[..place], line.get(place + 1..).unwrap_or_default());
        match (word, found.last_mut()) {
            (b"worktree", _) => {
                let name = value.rsplit(|&byte| byte == b'/').next().unwrap_or(value);
                let place = from_system(value);
                let there = is_folder(&place);
                found.push(Tree::new(place, clean(&shown(name)), there));
            }
            (b"HEAD", Some(tree)) if value.iter().any(|&byte| byte != b'0') => tree.head = Some(shown(value).into()),
            (b"branch", Some(tree)) => tree.branch = Some(clean(&shown(value.get(b"refs/heads/".len()..).unwrap_or_default()))),
            (b"bare", Some(_)) => {
                found.pop();
            }
            _ => {}
        }
    }
    Ok(found)
}

/// A number that is another when one of these files or folders is.
pub fn state<P: AsRef<Path>>(places: impl IntoIterator<Item = P>) -> u64 {
    let mut hash = DefaultHasher::new();
    for place in places {
        fs::symlink_metadata(place)
            .ok()
            .map(|said| mark_of(&said))
            .map(|[number, _, changed, made]| [number, changed, made])
            .hash(&mut hash);
    }
    hash.finish()
}

fn folders_in(place: &Path, found: &mut Vec<std::path::PathBuf>) {
    found.push(place.to_path_buf());
    let inner = fs::read_dir(place).into_iter().flatten().flatten();
    for entry in inner.filter(|entry| entry.file_type().is_ok_and(|kind| kind.is_dir())) {
        folders_in(&entry.path(), found);
    }
}

/// What another commit of a branch or of a worktree, a new one or one that is gone, changes in the git folder: git writes
/// each file apart and puts it in its place, which marks the folder.
fn refs(common: &str) -> u64 {
    let (common, trees) = (path(common), path(common).join("worktrees"));
    let mut places: Vec<_> =
        ["HEAD", "config", "packed-refs", "reftable", "shallow"].iter().map(|name| common.join(name)).collect();
    let mut each: Vec<_> = fs::read_dir(&trees).into_iter().flatten().flatten().map(|entry| entry.file_name()).collect();
    each.sort();
    for tree in each.iter().take(TREES) {
        places.extend([".", "gitdir", "reftable"].map(|name| trees.join(tree).join(name)));
    }
    places.push(trees);
    let mut heads = Vec::new();
    folders_in(&common.join("refs/heads"), &mut heads);
    heads.sort();
    state(places.into_iter().chain(heads))
}

/// What git says of a project: its repository, its branches and its worktrees.
#[derive(Clone, Debug, Default)]
pub struct Facts {
    pub repository: Option<Repository>,
    pub tips: Tips,
    pub trees: Vec<Tree>,
}

type Marks = (u64, u64, Vec<bool>);

static FACTS: LazyLock<Mutex<HashMap<String, (Marks, Facts)>>> = LazyLock::new(Mutex::default);

fn marks(root: &str, facts: &Facts) -> Option<Marks> {
    let common = &facts.repository.as_ref()?.common;
    Some((state([path(&join(root, ".git"))]), refs(common), facts.trees.iter().map(|tree| is_folder(&tree.path)).collect()))
}

/// The next look asks Git, whatever its folder says: what a person confirms is not what was known.
pub(crate) fn forget(root: &str) {
    locked(&FACTS).remove(root);
}

/// What git says, asked to it only when the git folder has changed.
pub fn facts(root: &str) -> Found<Facts> {
    let known = locked(&FACTS).get(root).cloned();
    if let Some((before, facts)) = known
        && marks(root, &facts).as_ref() == Some(&before)
    {
        return Ok(facts);
    }
    let repository = match repository(root)? {
        Some(found) if !found.nested => found,
        other => return Ok(Facts { repository: other, ..Facts::default() }),
    };
    let before = refs(&repository.common);
    let (tips, trees) = std::thread::scope(|scope| {
        let tips = scope.spawn(|| tips(root));
        let trees = worktrees(root);
        (tips.join().unwrap_or_else(|_| wrong("the branches could not be read")), trees)
    });
    let facts = Facts { repository: Some(repository), tips: tips?, trees: trees? };
    if let Some(now) = marks(root, &facts).filter(|now| now.1 == before) {
        locked(&FACTS).insert(root.into(), (now, facts.clone())); // else it changed while it was read
    }
    Ok(facts)
}
