//! The commit of what was shown, and only of that (R8, R9, R10). It is the only thing here that writes in the repository of the person,
//! and that runs what the project has: its hooks, its signature and its filters, as in any commit.
use std::collections::BTreeSet;
use std::fs::{self, File};
use std::io::{ErrorKind, Write};
use std::os::unix::ffi::OsStrExt;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::thread;
use std::time::Duration;

use base::error::{Found, Trouble, wrong};
use base::json::Value;
use base::text::{decoded, from_system, path, shown};
use kernel::optional::MANIFEST;
use kernel::safe_fs::Name;

use crate::aside::Aside;
use crate::git::{GIT, line, seen};
use crate::inner::{at, git_folder};
use crate::line::main_line;
use crate::list::{Change, HERE, Project, named, places, quoted, real};
use crate::state::Records;
use crate::tree::{self, REMARKS, Seen};
use crate::{remarks, show, state};

/// The index of the commit, in the Git folder of its worktree. It is there while a save works, and after one that was cut.
const INDEX: &str = "smff-index";
/// Where it is made: it gets its name when it is whole.
const NEW: &str = "smff-index.lock";
/// What this program writes in the lock of what is prepared, to know its own after a cut.
const OURS: &str = "smff";
/// For the commit, with what the project runs in it.
const SECONDS: u64 = 300;
/// What is saved in the folder of the main line.
pub const RECORDS: [&str; 2] = ["progress/proofs", REMARKS];
/// What Git has in the folder of a worktree while something is half done.
const HALF: [(&str, &str); 7] = [
    ("MERGE_HEAD", "a merge"),
    ("CHERRY_PICK_HEAD", "a cherry-pick"),
    ("REVERT_HEAD", "a revert"),
    ("rebase-merge", "a rebase"),
    ("rebase-apply", "a rebase"),
    ("sequencer", "a cherry-pick or a revert"),
    ("BISECT_LOG", "a bisect"),
];

pub enum Refused {
    Changed(String),
    No(Trouble),
}

impl<T: Into<Trouble>> From<T> for Refused {
    fn from(why: T) -> Self {
        Self::No(why.into())
    }
}

fn no(why: impl Into<String>) -> Refused {
    Refused::No(Trouble::Other(why.into()))
}

pub struct Saved {
    pub commit: String,
    pub files: usize,
    /// What the folder had then, with what was left out.
    pub seen: Seen,
    pub another: Option<String>,
}

/// Of the folder of the main line, the records that it has, which are what is saved there.
pub fn records(project: &Project, change: &Change, asked: &[Name]) -> Found<Option<Seen>> {
    match &change.folder {
        Some(folder) if project.is_main(change) => {
            let only = RECORDS.map(Name::new).into_iter().collect::<Found<Vec<_>>>()?;
            tree::read(&project.aside, folder, &change.commit, asked, &only).map(Some)
        }
        _ => Ok(None),
    }
}

fn own(folder: &Path) -> Found<PathBuf> {
    match git_folder(folder)? {
        Some(git) => Ok(git.canonicalize()?),
        None => wrong(format!("{} is no more a folder of this repository", named(folder))),
    }
}

fn head(project: &Project, root: &Path, folder: &Path) -> Found<(String, Option<String>)> {
    let git = project.aside.inside(root)?;
    let all = places(&git, root, project.aside.shared_folder(), &mut Vec::new())?;
    match all.into_iter().find(|place| place.folder == folder) {
        Some(place) => Ok((
            place.head,
            place.branch.map(|branch| real(branch, project.changes.iter().filter_map(|one| one.branch.as_deref()))),
        )),
        None => wrong(format!("Git does not say the commit of {}", named(folder))),
    }
}

/// Its tree, and the commits before it.
pub fn about(aside: &Aside, commit: &str) -> Found<(String, Vec<String>)> {
    let said = from_system(&aside.git().ask(&["cat-file", "commit", commit])?);
    let head = said.split("\n\n").next().unwrap_or_default();
    let of = |word: &'static str| head.lines().filter_map(move |line| line.strip_prefix(word)).map(String::from);
    match of("tree ").next() {
        Some(tree) => Ok((tree, of("parent ").collect())),
        None => wrong(format!("the commit {} has no tree", seen(commit))),
    }
}

fn left(aside: &Aside, folder: &Path) -> Found<String> {
    // To say it, Git writes in the index.
    let copy = aside.file();
    fs::copy(own(folder)?.join(INDEX), &copy)?;
    let asking = aside.inside(folder)?.with("GIT_INDEX_FILE", copy).with("GIT_OBJECT_DIRECTORY", aside.objects());
    Ok(line(&asking.ask(&["write-tree", "--missing-ok"])?))
}

/// What can be said of a save that was cut in a folder, and what the person can do; None when none was.
fn cut_in(aside: &Aside, folder: &Path, head: &str) -> Found<Option<String>> {
    let git = own(folder)?;
    let index = at(&git, INDEX)?;
    if index.is_none() && at(&git, NEW)?.is_none() {
        return Ok(None);
    }
    let lock = git.join("index.lock");
    let ours = fs::read(&lock).is_ok_and(|said| said == OURS.as_bytes());
    let free = if ours { format!("rm -f {} && ", quoted(&lock)) } else { String::new() };
    let out = format!("rm -f {} {}", quoted(&git.join(INDEX)), quoted(&git.join(NEW)));
    let start = format!("A save in {} was cut, unless another one works there now", named(folder));
    if index.is_none_or(|said| said.len() == 0) {
        return Ok(Some(format!("{start}. It made no commit, and no file changed. To go on:\n  {free}{out}")));
    }
    let tree = left(aside, folder)?;
    let (made, before) = about(aside, head)?;
    let ([before], true) = (&before[..], made == tree) else {
        return Ok(Some(format!(
            "{start}. It is not saved in the last commit here, and no file changed. To go on:\n  {free}{out}"
        )));
    };
    let names: Vec<String> = aside.files(before, head)?.iter().filter_map(|file| shown(file.name.as_str())).collect();
    Ok(Some(format!(
        "{start}. Its commit {} was made, and what is prepared does not have it yet. To go on:\n  {free}git --literal-pathspecs -C {} reset -q \
         -- {} && {out}",
        &head[..12],
        quoted(folder),
        names.join(" ")
    )))
}

/// Each can be printed.
pub fn cut(project: &Project) -> Vec<String> {
    let folders = project.changes.iter().filter_map(|change| Some((change.folder.as_ref()?, &change.commit)));
    let said = folders.map(|(folder, head)| {
        cut_in(&project.aside, folder, head)
            .unwrap_or_else(|why| Some(format!("Nobody knows whether a save was cut in {}: {}", named(folder), seen(why.said()))))
    });
    said.flatten().collect()
}

/// Nothing is half done in a folder, or how it ends. Git keeps there what a rebase put away.
pub fn half(aside: &Aside, folder: &Path) -> Found<()> {
    let git = own(folder)?;
    for (name, what) in HALF {
        if at(&git, name)?.is_some() {
            return wrong(format!("{what} is half done in {}: `git status` there says how to end it", named(folder)));
        }
    }
    let half = tree::unmerged(&aside.inside(folder)?)?;
    if !half.is_empty() {
        return wrong(format!("there is a conflict in {}: correct it, and then git add", show::named(&half, show::SOME)));
    }
    Ok(())
}

/// Whether a commit can be made in a folder, or what to do before.
fn able(project: &Project, change: &Change, folder: &Path) -> Found<()> {
    half(&project.aside, folder)?;
    if change.branch.is_none() {
        return wrong(format!(
            "it has no branch, and nobody would find its commit: git -C {} switch -c feat/<name>",
            quoted(folder)
        ));
    }
    if let Some(why) = cut_in(&project.aside, folder, &change.commit)? {
        return wrong(why);
    }
    let git = own(folder)?;
    if at(&git, "index.lock")?.is_some() {
        return wrong(format!(
            "another Git works in {}, or one was cut and left {}",
            named(folder),
            named(&git.join("index.lock"))
        ));
    }
    Ok(())
}

/// Makes the index of the commit from the files that the folder has now, when they are still those of `tree`.
fn prepare(aside: &Aside, folder: &Path, head: &str, tree: &str, index: &Path) -> Result<(), Refused> {
    // Its objects go to the project. Until there is a commit, nobody finds them.
    let new = aside.file();
    let making = aside.inside(folder)?.with("GIT_INDEX_FILE", &new);
    making.ask(&["read-tree", head])?;
    let files = aside.files(head, tree)?;
    let of = |gone: bool| files.iter().filter(move |file| (file.kind == 'D') == gone).map(|file| file.name.as_str());
    aside.tell(&making, &["update-index", "--force-remove", "-z", "--stdin"], of(true), 0)?;
    // One that is gone since is an error for Git.
    let added = aside.tell(&making, &["update-index", "--add", "-z", "--stdin"], of(false), 0);
    let made = added.and_then(|_| making.ask(&["write-tree", "--missing-ok"])).map(|said| line(&said));
    if !made.as_ref().is_ok_and(|made| made == tree) {
        let why = made.err().map(|why| format!(": {}", seen(why.said()))).unwrap_or_default();
        return Err(Refused::Changed(format!("a file changed while it was saved, so nothing was saved{why}")));
    }
    let lock = index.with_file_name(NEW);
    fs::copy(new, &lock)?;
    Ok(fs::rename(lock, index)?)
}

/// The commit that the person asked for, with all that the project runs in one. It is not one of the commands that look.
fn commit(aside: &Aside, folder: &Path, index: &Path, message: &str) -> Found<()> {
    let file = aside.file();
    fs::write(&file, path(message).as_os_str().as_bytes())?;
    let mut git = Command::new("git");
    let of_person = |name: &[u8]| name.starts_with(b"GIT_AUTHOR_") || name.starts_with(b"GIT_COMMITTER_");
    for (name, _) in std::env::vars_os() {
        if name.as_bytes().starts_with(b"GIT_") && !of_person(name.as_bytes()) {
            git.env_remove(name);
        }
    }
    // Nobody answers here, and nothing of Git goes on afterwards.
    git.env("GIT_INDEX_FILE", index).env("GIT_EDITOR", ":").env("GIT_TERMINAL_PROMPT", "0").arg("-C").arg(folder);
    git.args(["-c", "core.splitIndex=false", "-c", "gc.auto=0", "-c", "maintenance.auto=false", "commit", "-q", "-F"]).arg(file);
    let (well, _, errors) = GIT.execute(git, "git commit", SECONDS)?;
    if well { Ok(()) } else { wrong(format!("git commit says:\n{}", show::block(decoded(&errors).trim_end()))) }
}

/// The files of a commit of another that came in the middle, which the `made` tree has again as before it.
fn undone(aside: &Aside, shown: &str, other: &str, made: &str, tree: &str) -> Found<Vec<Name>> {
    let names = |before: &str, after: &str| -> Found<BTreeSet<Name>> {
        Ok(aside.files(before, after)?.into_iter().map(|file| file.name).collect())
    };
    let (theirs, lost, of_hook) = (names(shown, other)?, names(other, made)?, names(tree, made)?);
    Ok(theirs.intersection(&lost).filter(|name| !of_hook.contains(name)).cloned().collect())
}

/// After a commit, what is prepared has its files as they are in it. Every other one stays as it was.
fn settle(aside: &Aside, folder: &Path, before: &str, commit: &str) -> Found<()> {
    let now = tree::files(aside, commit)?;
    let mut files = aside.files(before, commit)?;
    files.sort_by_key(|file| now.contains_key(&file.name)); // a folder can be where a file was
    let lines: Vec<String> = files.iter().map(|file| tree::entry(&now, &file.name, commit.len())).collect();
    let git = aside.inside(folder)?.with("GIT_INDEX_FILE", own(folder)?.join("index"));
    let mut tried = 0;
    loop {
        match aside.tell(&git, &["update-index", "-z", "--index-info"], lines.iter().map(String::as_str), 0) {
            // An editor asks Git now and then, and has the lock for a moment.
            Err(why) if why.said().contains("index.lock") && tried < 20 => {
                tried += 1;
                thread::sleep(Duration::from_millis(100));
            }
            ended => return ended.map(|_| ()),
        }
    }
}

/// Saves what a folder has in a commit of its branch, if it is the `tree` that was shown.
pub fn save(
    project: &Project,
    change: &Change,
    root: &Path,
    tree: &str,
    message: &str,
    asked: &[Name],
) -> Result<Saved, Refused> {
    let aside = &project.aside;
    if remarks::inside_order() {
        return Err(no("this is inside an order, and only the person saves what it made"));
    }
    let Some(folder) = &change.folder else {
        return Err(no(format!("no folder has {} now, so nothing of it waits to be saved", seen(&change.name))));
    };
    let _turn = state::hold(aside.shared_folder(), folder, project.changes.iter().filter_map(|one| one.folder.as_deref()))?;
    able(project, change, folder)?;
    let look =
        |why: &str| Refused::Changed(format!("{why}, so nothing was saved. Look at it again: {} --diff", show::command(change)));
    let has = match records(project, change, asked)? {
        Some(has) => has,
        None => tree::read(aside, folder, &change.commit, asked, &[])?,
    };
    if has.tree != tree {
        return Err(look("it is not what was shown"));
    }
    // Another branch can be the main line for who asks from a folder whose last commit says so.
    let settings = Records::new(aside, None, &change.commit)?.read(MANIFEST)?.unwrap_or(Value::Null);
    let tips: Vec<(String, String)> =
        project.changes.iter().filter_map(|one| Some((one.branch.clone()?, one.commit.clone()))).collect();
    let line = main_line(&settings, &tips).ok().map(|name| format!("{HERE}{name}"));
    if !project.is_main(change) && line == change.branch {
        return Err(no(format!(
            "its last commit says that it is the main line, and here it is {}. Ask from {}",
            seen(&project.main.name),
            named(folder)
        )));
    }
    let files = aside.files(&change.commit, tree)?.len();
    if files == 0 {
        return Err(no("there is nothing to save"));
    }
    let index = own(folder)?.join(INDEX);
    // Of two that save at once, one makes it.
    match File::create_new(&index) {
        Err(why) if why.kind() == ErrorKind::AlreadyExists => {
            return Err(no(format!("another save works in {}", named(folder))));
        }
        made => made.map(drop)?,
    }
    let done = prepare(aside, folder, &change.commit, tree, &index).and_then(|()| {
        // With this no other Git commits here, or goes to another branch, where ours would be.
        let lock = own(folder)?.join("index.lock");
        let mut held = File::create_new(&lock)
            .or_else(|why| wrong(format!("another Git works in {}, or its lock cannot be made: {why}", named(folder))))?;
        let done = held.write_all(OURS.as_bytes()).map_err(Refused::from).and_then(|()| {
            if head(project, root, folder)? != (change.commit.clone(), change.branch.clone()) {
                return Err(look("its last commit is another now"));
            }
            Ok(commit(aside, folder, &index, message)?)
        });
        fs::remove_file(lock)?;
        done
    });
    // Where the branch is says what happened, whatever Git said: a hook can fail or be cut after the commit. While that is not
    // known the index stays, and the next command says so.
    let (now, branch) = head(project, root, folder)?;
    let (made, before) = about(aside, &now)?;
    if now == change.commit
        || matches!(done, Err(Refused::Changed(_)))
        || done.is_err() && !left(aside, folder).is_ok_and(|tree| tree == made)
    {
        fs::remove_file(&index)?;
        return Err(match done {
            Err(Refused::No(why)) => no(format!("nothing was saved, and what was prepared is as it was. {}", why.said())),
            Err(why) => why,
            Ok(()) => no("Git made no commit, so nothing was saved"),
        });
    }
    let mut another = Vec::new();
    if branch != change.branch {
        // Git takes no lock to go to a branch that is at the same commit.
        another.push(format!("it is in {}, where its folder went meanwhile", seen(branch.as_deref().unwrap_or("no branch"))));
    }
    if before != [change.commit.as_str()] {
        let undone = if let [other] = &before[..] { undone(aside, &change.commit, other, &made, tree)? } else { Vec::new() };
        let what = format!(", and undoes what the one before it has in {}", show::named(&undone, usize::MAX));
        let what = if undone.is_empty() { "" } else { &what };
        another.push(format!("it does not come right after the commit that was shown{what}"));
    }
    if made != tree {
        let names: Vec<Name> = aside.files(tree, &made)?.into_iter().map(|file| file.name).collect();
        another.push(format!("a hook of the project changed {}", show::named(&names, usize::MAX)));
    }
    if let Err(Refused::No(why)) = &done {
        another.push(format!("it was made, and Git did not end well: {}", why.said()));
    }
    if let Err(why) = settle(aside, folder, &change.commit, &now) {
        let more = cut_in(aside, folder, &now)?.unwrap_or_default();
        return Err(no(format!("{}. {more}", seen(why.said()))));
    }
    fs::remove_file(&index)?;
    let another = (!another.is_empty()).then(|| {
        let commit = &now[..12];
        format!(
            "the commit {commit} is not only what was shown: {}. Look at it: {} --diff",
            another.join("; "),
            show::command(change)
        )
    });
    Ok(Saved { commit: now, files, seen: has, another })
}
