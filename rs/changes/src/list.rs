//! What waits: each branch of here and of the server, and each worktree, with work that the main line lacks (R1, R2).
use std::collections::{BTreeMap, BTreeSet, HashSet};
use std::path::{Path, PathBuf};

use base::error::{Found, wrong};
use base::text::{from_os, from_system, path, shown};
use kernel::git_state::{in_verification_tree, verification_place};

use crate::aside::Aside;
use crate::git::{ABOUT, Git, TIPS, seen};
use crate::inner::{git_folder, is_ours};
use crate::line::{Main, main_line, settled};
use crate::way::clear;

pub const HERE: &str = "refs/heads/";
pub const SERVER: &str = "refs/remotes/origin/";

pub fn quoted(place: &Path) -> String {
    shown(&from_os(place.as_os_str())).unwrap_or_default()
}

pub fn named(place: &Path) -> String {
    seen(&from_os(place.as_os_str()))
}

/// A folder of the project, its commit, and the whole name of its branch.
#[derive(Debug)]
pub struct Place {
    pub folder: PathBuf,
    pub head: String,
    pub branch: Option<String>,
}

/// Something that can wait.
pub struct Change {
    /// As the person calls it: a branch, or the folder of a worktree without one.
    pub name: String,
    pub commit: String,
    pub branch: Option<String>,
    pub folder: Option<PathBuf>,
    /// The other version of the branch, here or in the server.
    pub twin: Option<String>,
    /// Neither main line has its last commit.
    pub out: bool,
}

impl Change {
    fn new(name: String, commit: String, branch: Option<String>, folder: Option<PathBuf>) -> Self {
        Self { name, commit, branch, folder, twin: None, out: false }
    }

    pub fn of_server(&self) -> bool {
        self.branch.as_ref().is_some_and(|branch| branch.starts_with(SERVER))
    }
}

#[derive(Clone, Default)]
pub struct About {
    pub at: i64,
    pub who: String,
    pub said: String,
}

pub struct Project {
    pub aside: Aside,
    pub main: Main,
    pub changes: Vec<Change>,
    pub about: BTreeMap<String, About>,
    /// What was not looked at, and what the person has to know of all of them. It can be printed.
    pub notes: Vec<String>,
    /// `git replace` gives some object another content: every other Git takes that one, and none of this program does.
    pub replaced: bool,
}

fn short(branch: &str) -> &str {
    branch.strip_prefix(HERE).or_else(|| branch.strip_prefix("refs/remotes/")).unwrap_or(branch)
}

fn tips(git: &Git, notes: &mut Vec<String>) -> Found<Vec<(String, String)>> {
    let ended = git.end(&TIPS, None)?;
    if !ended.well {
        return Err(ended.whole().unwrap_err());
    }
    if !ended.why.is_empty() {
        notes.push(format!("Git leaves out some branch, and nobody knows what it has: {}", ended.why));
    }
    let (mut found, mut others, mut many) = (Vec::<(String, String)>::new(), BTreeSet::new(), 0);
    let said = from_system(&ended.out);
    for line in said.lines() {
        let Some((commit, name)) = line.split_once(' ') else { return wrong("git for-each-ref says a branch otherwise") };
        match name.strip_prefix("refs/remotes/").map(|name| name.split('/').next().unwrap_or(name)) {
            Some(remote) if remote != "origin" => {
                others.insert(remote);
                many += 1;
            }
            _ => found.push((name.into(), commit.into())),
        }
    }
    if many > 0 {
        let servers = if others.len() == 1 { "another server".into() } else { format!("{} other servers", others.len()) };
        let branches = if many == 1 { "1 branch".into() } else { format!("{many} branches") };
        notes.push(format!("Only the server `origin` is looked at: nobody looked at {branches} of {servers}"));
    }
    // It is another name of a branch of the server, unless somebody wrote it so.
    if let Some(at) = found.iter().position(|(name, _)| name == "refs/remotes/origin/HEAD") {
        let (name, commit) = found.remove(at);
        if !found.iter().any(|(_, other)| *other == commit) {
            found.push((name, commit));
        }
    }
    Ok(found)
}

/// The branch of a folder as it is in the list of them. Where capitals are no difference, `git switch Main` takes `main`, and Git
/// says that the folder has `Main`.
pub fn real<'a>(branch: String, all: impl Iterator<Item = &'a str> + Clone) -> String {
    if all.clone().any(|one| one == branch) {
        return branch;
    }
    let small = branch.to_lowercase();
    all.clone().find(|one| one.to_lowercase() == small).map_or(branch, String::from)
}

/// `proof_places._worktrees`: each folder of the project but those where `verify` works.
pub fn places(git: &Git, root: &Path, common: &Path, notes: &mut Vec<String>) -> Found<Vec<Place>> {
    let mut found = Vec::new();
    let is_first = |folder: &Path| {
        git_folder(folder).ok().flatten().and_then(|git| git.canonicalize().ok()).is_some_and(|git| git == common)
    };
    for entry in from_system(&git.ask(&["worktree", "list", "--porcelain", "-z"])?).split("\0\0") {
        let of = |word: &str| entry.split('\0').find_map(|line| line.strip_prefix(word)?.strip_prefix(' '));
        let Some(mut folder) = of("worktree").map(path) else { continue };
        if entry.split('\0').any(|line| line == "bare") {
            continue;
        }
        let mut note = |said: &str| notes.push(format!("{} is not looked at: {said}", named(&folder)));
        if folder.canonicalize().is_ok_and(|folder| folder == common) {
            // Git says its own folder when that is in another place, as that of a submodule.
            if !is_first(root) {
                note("it is the Git folder, and only the first folder of the project knows where it is. Ask from there");
                continue;
            }
            folder = root.to_owned();
        } else if !folder.is_dir() {
            note("it is not there, and nobody knows whether it had files that were not saved. If it is gone: git worktree prune");
            continue;
        }
        let mut note = |said: &str| notes.push(format!("{} is not looked at: {said}", named(&folder)));
        if !is_first(&folder) && !is_ours(&folder, common) {
            note("it is no more a folder of this repository");
        } else if in_verification_tree(&folder)? {
            // Anybody can write that mark, so it is said of one in another place.
            let place = std::env::var_os("HARNESS_VERIFY_DIR")
                .map_or_else(|| verification_place(root, Some(common)), |own| Ok(own.into()))?;
            if !folder.canonicalize()?.starts_with(place.canonicalize().unwrap_or(place)) {
                note("it has the mark of a folder of `verify`, .harness/verification-tree, and is not where they are");
            }
        } else {
            match of("HEAD").filter(|head| head.contains(|one| one != '0')) {
                Some(head) => found.push(Place { head: head.into(), branch: of("branch").map(String::from), folder }),
                None => note("its branch has no commit yet"),
            }
        }
    }
    Ok(found)
}

/// The names have to be different: one that is not is said whole, and one that is in two folders, by its folder.
fn rename(changes: &mut [Change]) {
    let whole: [fn(&Change) -> Option<String>; 2] =
        [|change| change.branch.clone(), |change| change.folder.as_ref().map(|folder| from_os(folder.as_os_str()))];
    for name in whole {
        let mut times = BTreeMap::new();
        for change in changes.iter() {
            *times.entry(change.name.clone()).or_insert(0) += 1;
        }
        for change in changes.iter_mut().filter(|change| times[&change.name] > 1) {
            change.name = name(change).unwrap_or_else(|| change.name.clone());
        }
    }
}

/// Of each commit that is not one, is not here or is damaged, what to say of it.
fn strange(aside: &Aside, commits: &BTreeSet<String>) -> BTreeMap<String, String> {
    let ask = |asked: &mut dyn Iterator<Item = &str>| -> Found<BTreeMap<String, String>> {
        let args = ["cat-file", "--batch-check=%(objectname) %(objecttype)"];
        let mut found = BTreeMap::new();
        for line in from_system(&aside.tell(aside.git(), &args, asked, b'\n')?).lines() {
            let Some((commit, kind)) = line.split_once(' ') else { return wrong("git cat-file says an object otherwise") };
            let said = match kind {
                "commit" => continue,
                "missing" => "its commit is not in this copy of the project".into(),
                _ => format!("it is a {kind}, and no commit"),
            };
            found.insert(commit.into(), said);
        }
        Ok(found)
    };
    // With one that is damaged Git answers for none.
    ask(&mut commits.iter().map(String::as_str)).unwrap_or_else(|_| {
        let one = |commit: &String| match ask(&mut [commit.as_str()].into_iter()) {
            Ok(found) => found.into_iter().next(),
            Err(why) => Some((commit.clone(), seen(why.said()))),
        };
        commits.iter().filter_map(one).collect()
    })
}

impl Project {
    /// What can wait, without looking at any file.
    pub fn new(root: &Path) -> Found<Self> {
        if git_folder(root)?.is_none() {
            return wrong(format!("{} is not the top folder of a Git repository, and only that is looked at", named(root)));
        }
        let aside = Aside::new(root)?;
        let git = aside.inside(root)?;
        let mut notes = Vec::new();
        let mut tips = tips(&git, &mut notes)?;
        let all = tips.len();
        tips.retain(|(name, _)| !name.starts_with("refs/replace/"));
        let replaced = tips.len() < all;
        let mut places = places(&git, root, aside.shared_folder(), &mut notes)?;
        // One that is broken is named, and the others are looked at.
        let commits = tips.iter().map(|(_, commit)| commit).chain(places.iter().map(|place| &place.head)).cloned().collect();
        let strange = strange(&aside, &commits);
        let mut whole = |name: String, commit: &String| {
            strange.get(commit).map(|why| notes.push(format!("{name} is not looked at: {why}"))).is_none()
        };
        places.retain(|place| whole(named(&place.folder), &place.head));
        tips.retain(|(name, commit)| whole(seen(name), commit));
        let top = root.canonicalize()?;
        let here = places.iter().find(|place| place.folder.canonicalize().is_ok_and(|folder| folder == top));
        let (manifest, note) = settled(&aside, root, here.map(|place| place.head.as_str()))?;
        notes.extend(note);
        let name = main_line(&manifest, &tips)?;
        let of =
            |start: &str| tips.iter().find(|(tip, _)| tip.strip_prefix(start) == Some(&name)).map(|(_, commit)| commit.clone());
        let mut main = Main { here: of(HERE), server: of(SERVER), folder: None, written: name.clone(), name };
        let mut changes = Vec::new();
        for mut place in places {
            let written = place.branch.take();
            place.branch = written.clone().map(|branch| real(branch, tips.iter().map(|(name, _)| name.as_str())));
            if place.branch.as_deref().and_then(|branch| branch.strip_prefix(HERE)) == Some(&main.name) {
                main.folder = Some(place.folder.clone());
                main.written = short(&written.unwrap_or_default()).into();
            }
            let name = place.branch.as_deref().map_or_else(|| from_os(place.folder.as_os_str()), |branch| short(branch).into());
            changes.push(Change::new(name, place.head, place.branch, Some(place.folder)));
        }
        for (branch, commit) in tips {
            if !changes.iter().any(|change| change.branch.as_ref() == Some(&branch)) {
                changes.push(Change::new(short(&branch).into(), commit, Some(branch), None));
            }
        }
        Self::twins(&aside, &mut changes);
        rename(&mut changes);
        let mut found = Self { aside, main, changes, about: BTreeMap::new(), notes, replaced };
        found.know()?;
        Ok(found)
    }

    /// Of a branch that is also in the server, that version is another change only when it has something that the one of here lacks.
    fn twins(aside: &Aside, changes: &mut Vec<Change>) {
        for at in (0..changes.len()).rev() {
            let Some(name) = changes[at].branch.as_deref().and_then(|branch| branch.strip_prefix(SERVER)) else { continue };
            let here = Some(format!("{HERE}{name}"));
            let Some(other) = changes.iter().position(|change| change.branch == here) else { continue };
            let (mine, theirs) = (changes[other].commit.clone(), changes[at].commit.clone());
            if mine == theirs || aside.shared(&mine, &theirs).is_ok_and(|shared| shared.as_ref() == Some(&theirs)) {
                changes.remove(at);
            } else {
                changes[other].twin = Some(changes[at].name.clone());
                changes[at].twin = Some(changes[other].name.clone());
            }
        }
    }

    /// The commits of these, and those before them, that no main line has.
    fn outside<'a>(&self, changes: impl IntoIterator<Item = &'a Change>) -> Found<HashSet<String>> {
        let without: Vec<String> = self.main.tips().iter().map(|tip| format!("^{tip}")).collect();
        let asked = without.iter().map(String::as_str).chain(changes.into_iter().map(|change| change.commit.as_str()));
        let said = self.aside.tell(self.aside.git(), &["rev-list", "--stdin"], asked, b'\n')?;
        Ok(from_system(&said).lines().map(String::from).collect())
    }

    /// Of each commit, whether a main line has it, its date and who made it; and whether the main line of the server is ahead.
    fn know(&mut self) -> Found<()> {
        let out = match self.outside(&self.changes) {
            Ok(out) => out,
            Err(_) => {
                // One of them lacks a commit of before.
                for change in std::mem::take(&mut self.changes) {
                    match self.outside([&change]) {
                        Ok(_) => self.changes.push(change),
                        Err(why) => {
                            self.notes.push(format!("{} is not looked at: {}", seen(&change.name), seen(why.said())));
                        }
                    }
                }
                self.outside(&self.changes)?
            }
        };
        let (aside, main) = (&self.aside, &self.main);
        let commits = self.changes.iter().map(|change| change.commit.as_str());
        let said = from_system(&aside.tell(aside.git(), &ABOUT, commits, b'\n')?);
        let fields: Vec<&str> = said.split('\0').collect();
        for [commit, at, who, said] in fields.as_chunks().0 {
            let about = About { at: at.parse().unwrap_or(0), who: who.to_string(), said: said.to_string() };
            self.about.insert(commit.trim_start().into(), about);
        }
        for change in &mut self.changes {
            change.out = out.contains(&change.commit);
        }
        self.changes.sort_by_key(|change| std::cmp::Reverse(self.about.get(&change.commit).map_or(0, |about| about.at)));
        if aside.is_part() {
            self.notes.push(
                "This copy has only a part of the history: what is in the main line can be shown as if it waited, and with more \
                 than it changes. To bring the rest: git fetch --unshallow"
                    .into(),
            );
        }
        let Some(server) = &main.server else { return Ok(()) };
        let shared = main.here.as_ref().map(|here| aside.shared(here, server)).transpose()?.flatten();
        if shared.as_ref() == Some(server) {
            return Ok(());
        }
        let theirs = shown(&format!("{SERVER}{}", main.name)).unwrap_or_default();
        let mut way = Vec::new();
        let how = match &main.folder {
            _ if main.here.is_some() && shared != main.here => {
                "and the one of here have each something that the other lacks. A merge joins them. Without a word, it writes over what \
                 Git ignores in its folder: look at that first"
                    .into()
            }
            Some(folder) if !clear(self, folder, &Ok((server.clone(), Vec::new())), &mut way)? => {
                format!("is ahead of the one of here.{}", from_system(&way).trim_end_matches(".\n"))
            }
            Some(folder) => format!(
                "is ahead of the one of here. To bring it:\n  git -C {} merge --ff-only --no-overwrite-ignore {theirs}",
                quoted(folder)
            ),
            None => {
                let here = shown(&format!("{HERE}{}", main.name)).unwrap_or_default();
                format!("is ahead of the one of here. To bring it:\n  git fetch . {theirs}:{here}")
            }
        };
        self.notes.push(format!("The {} of the server, as last fetched, {how}", seen(&main.name)));
        Ok(())
    }

    pub fn is_main(&self, change: &Change) -> bool {
        change.branch.as_deref().and_then(|branch| branch.strip_prefix(HERE)) == Some(&self.main.name)
    }

    pub fn find(&self, asked: &str) -> Found<&Change> {
        let end = format!("/{asked}");
        let exact = |change: &&Change| change.name == asked || change.branch.as_deref() == Some(asked);
        let mut found: Vec<&Change> = self.changes.iter().filter(exact).collect();
        if found.is_empty() {
            found = self.changes.iter().filter(|change| change.name.ends_with(&end)).collect();
            // The version of here goes before that of the server.
            let here: Vec<&str> = found.iter().filter(|change| !change.of_server()).map(|change| change.name.as_str()).collect();
            found.retain(|change| !change.of_server() || change.twin.as_deref().is_none_or(|twin| !here.contains(&twin)));
        }
        match found[..] {
            [one] => Ok(one),
            [] => wrong(format!("there is no change {}. Without a name, `changes` says all of them", seen(asked))),
            _ => {
                let names: Vec<String> = found.iter().map(|change| seen(&change.name)).collect();
                wrong(format!("{} can be any of these: {}", seen(asked), names.join(", ")))
            }
        }
    }
}
