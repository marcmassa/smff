//! The files of a worktree that are not committed, asked to git only when something that it looks at is another.
use std::collections::{BTreeSet, HashMap, HashSet};
use std::fs;
use std::path::PathBuf;
use std::sync::{Arc, LazyLock, Mutex};
use std::time::Instant;

use crate::clock::now;
use crate::files::{base_name, is_file, is_folder, is_there, join, open, real};
use crate::panel_git::run;
use crate::refs::state;
use crate::sync::{Room, locked};
use crate::text::{from_os, from_system, path};
use crate::trouble::{Found, wrong};

/// Files that are looked at without git, of a worktree and of all.
const WATCHED: usize = 50_000;
const ROOM: usize = 1_000_000;
/// Seconds until git looks all the same.
const AGAIN: u64 = 120;
/// Files whose time is looked at.
const FILES: usize = 5000;

/// The names of the uncommitted files, and the time of the last edit among them.
pub type Said = Arc<(BTreeSet<String>, Option<i64>)>;

/// What git said depends on this too: the other worktrees, the last commit, and the time.
type About = (Vec<String>, Option<Arc<str>>, u64);

#[derive(Clone)]
struct Kept {
    about: About,
    watched: Arc<Vec<PathBuf>>,
    state: u64,
    said: Said,
    /// Git said the same twice.
    sure: bool,
    asked: u64,
}

static KEPT: LazyLock<Mutex<HashMap<String, Kept>>> = LazyLock::new(Mutex::default);
static BEGAN: LazyLock<Instant> = LazyLock::new(Instant::now);

/// One worktree is looked at each time: in the systems that were measured, the looks of several threads at many files wait for
/// each other, and take more of the processor for the same.
static LOOKS: Room = Room::new(1);

fn looked_at(places: &[PathBuf]) -> u64 {
    let _place = LOOKS.enter();
    state(places)
}

fn parent(name: &str) -> &str {
    name.rsplit_once('/').map_or("", |(folder, _)| folder)
}

/// Where a worktree has its index. An error when it is in two files: git marks the second one as used each time it reads it.
fn git_folder(tree: &str) -> Found<String> {
    let own = join(tree, ".git");
    let folder = if is_folder(&own) {
        own
    } else {
        let short = fs::metadata(path(&own)).is_ok_and(|said| said.is_file() && said.len() < 5000);
        if !short {
            return wrong("its .git is not a file of git");
        }
        let mut said = Vec::new();
        std::io::Read::read_to_end(&mut open(&own, &[real(&own)])?, &mut said)?;
        join(tree, from_system(said.get(8..).unwrap_or_default()).trim_end_matches('\n'))
    };
    let split = fs::read_dir(path(&folder)).into_iter().flatten().flatten();
    if split.into_iter().any(|entry| from_os(&entry.file_name()).starts_with("sharedindex.")) {
        return wrong("its index is split: git writes in it to look at the files");
    }
    Ok(folder)
}

/// `os.path.expanduser`, for the person of this process.
pub fn at_home(name: &str) -> String {
    match name.strip_prefix('~') {
        Some(rest) if rest.is_empty() || rest.starts_with('/') => {
            let home = std::env::home_dir().map(|home| from_os(home.as_os_str())).unwrap_or_default();
            format!("{}{rest}", home.trim_end_matches('/'))
        }
        _ => name.into(),
    }
}

/// Where the settings and the rules of ignored files of the person and of the machine are, or would be.
fn settings(tree: &str) -> Found<Vec<String>> {
    let said = run(tree, &["config", "--list", "--show-origin", "--includes", "-z"])?;
    let set = std::env::var_os("XDG_CONFIG_HOME").filter(|set| !set.is_empty());
    let own = join(&set.map_or_else(|| at_home("~/.config"), |set| from_os(&set)), "git");
    let mut found = vec![at_home("~/.gitconfig")];
    found.extend(["config", "ignore", "attributes"].map(|name| join(&own, name)));
    for one in said.split(|&byte| byte == 0) {
        let named =
            [&b"file:"[..], b"core.excludesfile\n", b"core.attributesfile\n"].iter().find_map(|name| one.strip_prefix(*name));
        found.extend(named.map(|name| join(tree, &at_home(&from_system(name)))));
    }
    Ok(found)
}

/// Adds a folder and all the folders in it. False when there are too many.
fn walk(tree: &str, name: &str, folders: &mut HashSet<String>) -> bool {
    let mut left = vec![name.to_string()];
    while let Some(here) = left.pop() {
        let place = join(tree, &here);
        let mut inner = Vec::new();
        for entry in fs::read_dir(path(&place)).into_iter().flatten().flatten() {
            let Ok(kind) = entry.file_type() else { continue };
            let name = join(&here, &from_os(&entry.file_name()));
            if kind.is_dir() {
                inner.push(name.clone());
            }
            if kind.is_dir() || kind.is_symlink() && entry.path().is_dir() {
                folders.insert(name); // one may be closed to us
            }
        }
        folders.insert(here);
        if folders.len() > WATCHED {
            return false;
        }
        if !is_there(&join(&place, ".git")) {
            left.extend(inner); // else it is another repository, or a worktree of this one
        }
    }
    true
}

/// All that `git status` looks at: the files of the index, those of `names`, their folders and those that git does not know,
/// where a new file would be, and what says which files are ignored. None when it is too much, or there is a submodule, whose
/// commit is in another place.
fn watched(tree: &str, folder: &str, names: &BTreeSet<String>) -> Found<Option<Vec<PathBuf>>> {
    let (listed, unknown, set) = std::thread::scope(|scope| {
        let unknown = scope.spawn(|| run(tree, &["ls-files", "-o", "--directory", "--exclude-standard", "-z"]));
        let set = scope.spawn(|| settings(tree));
        let listed = run(tree, &["ls-files", "-s", "-z"]);
        let lost = || wrong("what git looks at could not be read");
        (
            listed,
            unknown.join().unwrap_or_else(|_| lost()),
            set.join().unwrap_or_else(|_| wrong("the settings could not be read")),
        )
    });
    let listed = listed?;
    let mut files: HashSet<String> = names.iter().cloned().collect();
    for one in listed.split(|&byte| byte == 0) {
        if one.starts_with(b"160000") {
            return Ok(None);
        }
        let name = one.iter().position(|&byte| byte == b'\t').map_or(&b""[..], |place| &one[place + 1..]);
        files.insert(from_system(name));
    }
    if files.len() > WATCHED {
        return Ok(None);
    }
    let mut folders = HashSet::new();
    for name in &files {
        let mut name = parent(name);
        while !folders.contains(name) {
            folders.insert(name.to_string());
            name = parent(name);
        }
    }
    for name in unknown?.split(|&byte| byte == 0) {
        if let Some(name) = name.strip_suffix(b"/")
            && !walk(tree, &from_system(name), &mut folders)
        {
            return Ok(None);
        }
    }
    let common = if is_file(&join(folder, "commondir")) { parent(parent(folder)) } else { folder };
    let mut found: BTreeSet<PathBuf> =
        ["config", "info/exclude", "info/attributes"].iter().map(|name| path(&join(common, name))).collect();
    found.extend(["index", "config.worktree"].map(|name| path(&join(folder, name))));
    found.extend(set?.iter().map(|name| path(name)));
    let ignores = folders.iter().flat_map(|one| [".gitignore", ".gitattributes"].map(|file| path(&join(tree, &join(one, file)))));
    found.extend(ignores.filter(|place| place.symlink_metadata().is_ok()));
    found.extend(files.iter().chain(&folders).map(|name| path(&join(tree, name))));
    Ok(Some(found.into_iter().collect()))
}

/// What git says now, but the folders of `others`: worktrees.
fn ask(tree: &str, others: &[String]) -> Found<Said> {
    let said = crate::panel_git::change_status(tree)?;
    let (mut names, mut entries) = (BTreeSet::new(), said.split(|&byte| byte == 0).filter(|entry| !entry.is_empty()));
    while let Some(entry) = entries.next() {
        names.insert(from_system(entry.get(3..).unwrap_or_default()));
        if entry.iter().take(2).any(|kind| matches!(kind, b'R' | b'C')) {
            entries.next(); // the name that it had: it is one file
        }
    }
    for other in others {
        if let Some(inner) = other.strip_prefix(tree).and_then(|rest| rest.strip_prefix('/')) {
            names.remove(&format!("{inner}/"));
        }
    }
    let late = now() + 1;
    let times = names.iter().take(FILES).filter_map(|name| fs::symlink_metadata(path(&join(tree, name))).ok()?.modified().ok());
    let times = times.map(|at| match at.duration_since(std::time::UNIX_EPOCH) {
        Ok(since) => since.as_secs() as i64,
        Err(before) => -(before.duration().as_secs() as i64),
    });
    let last = times.filter(|at| *at <= late).max();
    Ok(Arc::new((names, last)))
}

/// The uncommitted files of a worktree. Git is asked again only when something that it looks at is another. It is asked twice
/// after a change: what changed while it looked the first time is seen by the second.
pub fn changes(tree: &str, others: &[String], head: Option<&Arc<str>>) -> Found<Said> {
    let now = BEGAN.elapsed().as_secs();
    let folder = git_folder(tree)?;
    let mut others = others.to_vec();
    others.sort();
    let about = (others, head.cloned(), now / AGAIN);
    if crate::order_guard::pending(&crate::panel_git::notes()?)? {
        locked(&KEPT).remove(tree);
        return ask(tree, &about.0);
    }
    let known = locked(&KEPT).get_mut(tree).map(|known| {
        known.asked = now;
        known.clone()
    });
    let same = known.filter(|known| known.about == about && known.state == looked_at(&known.watched));
    if let Some(known) = same.as_ref().filter(|known| known.sure) {
        return Ok(known.said.clone());
    }
    let said = ask(tree, &about.0)?;
    if same.as_ref().is_some_and(|known| known.watched.is_empty()) {
        return Ok(said); // it is too much, or has a submodule: git is always asked
    }
    let mut watched = watched(tree, &folder, &said.0)?.unwrap_or_default();
    let mut kept = locked(&KEPT);
    if let Some(known) = same
        && known.said.0 == said.0
        && *known.watched == watched
    {
        kept.insert(tree.into(), Kept { said: said.clone(), sure: true, ..known });
        return Ok(said);
    }
    kept.retain(|_, one| now - one.asked.min(now) <= AGAIN); // worktrees come and go
    let others: usize = kept.iter().filter(|(name, _)| *name != tree).map(|(_, one)| one.watched.len()).sum();
    if others + watched.len() > ROOM {
        watched = Vec::new();
    }
    drop(kept);
    let state = state(&watched);
    locked(&KEPT)
        .insert(tree.into(), Kept { about, watched: Arc::new(watched), state, said: said.clone(), sure: false, asked: now });
    Ok(said)
}

/// The name of a folder of a worktree, in one line.
pub fn shown_name(tree: &str) -> String {
    crate::text::clean(base_name(tree))
}
