//! The verification tree: a commit as Git writes it for this project, with the files that Git ignores and the harness needs.
//! It is of one repository, and what is of somebody else is neither cleaned nor written.
use std::collections::HashSet;
use std::fs::{File, FileTimes};
use std::io::Write;
use std::os::unix::fs::{MetadataExt, PermissionsExt};
use std::path::{Path, PathBuf};

use base::error::{Found, Trouble, wrong};
use base::files::{LIST, real};
use base::text::{decoded, from_os, from_system, path, quoted, shown, strip};
use kernel::git_state::{self, Ended, Env, MADE, VERIFICATION_MARK as MARK, git_as, git_list, is_object_id};
use kernel::python::os_error;
use kernel::safe_fs::{self, Kind, Name, folder_of};
use kernel::{judge, look};
use rustix::fs::{AtFlags, Mode, OFlags, openat, unlinkat};
use rustix::io::Errno;

use crate::candidate::{Candidate, Part, STARTS, starts};
use crate::verify::rules;
use crate::written::{Note, WHOLE, made, renew, whole};

/// What `git clean` leaves, so the next run builds less.
pub(crate) const KEPT: [&str; 4] = ["target/", "node_modules/", ".harness/", ".venv/"];
/// What is copied from the folder that asks, if Git ignores it there.
const HARNESS: [&str; 11] = [
    ".agents",
    ".githooks",
    "hooks",
    "check.sh",
    "AGENTS.md",
    "DESIGN.md",
    "specs",
    "steering",
    "progress",
    "feature_list.json",
    "docs",
];
const NEVER: [&str; 6] = [".git", "target", "node_modules", ".harness", ".venv", "__pycache__"];

/// Where a path leads, through its links.
pub(crate) fn spelled(place: &Path) -> PathBuf {
    path(&real(&from_os(place.as_os_str())))
}

/// `home`: where the tree, the results and the logs of a repository are, for all its worktrees.
pub(crate) fn home(root: &Path) -> Found<PathBuf> {
    let Some(said) = std::env::var_os("HARNESS_VERIFY_DIR").filter(|said| !said.is_empty()) else {
        return git_state::verification_place(root, None);
    };
    let said = from_os(&said);
    let place = match said.strip_prefix('~') {
        None => path(&said),
        Some(rest) if rest.is_empty() || rest.starts_with('/') => match std::env::home_dir() {
            Some(home) => home.join(path(rest.trim_start_matches('/'))),
            None => return wrong("Could not determine home directory."),
        },
        Some(_) => return wrong(format!("HARNESS_VERIFY_DIR needs a whole path, and no ~ of another person: {said}")),
    };
    Ok(spelled(&place))
}

/// Old Git can override GIT_NO_REPLACE_OBJECTS. Pass MADE to checks, filters and hooks too.
pub(crate) fn originals(command: &mut std::process::Command) -> Found<()> {
    let count = std::env::var("GIT_CONFIG_COUNT").unwrap_or_default();
    let n = match count.trim() {
        "" => 0,
        n => n.parse::<u32>().map_err(|_| Trouble::Other("invalid GIT_CONFIG_COUNT".into()))?,
    };
    let (key, value) = MADE[1].split_once('=').unwrap();
    command
        .env("GIT_NO_REPLACE_OBJECTS", "1")
        .env("GIT_CONFIG_COUNT", (u64::from(n) + 1).to_string())
        .env(format!("GIT_CONFIG_KEY_{n}"), key)
        .env(format!("GIT_CONFIG_VALUE_{n}"), value);
    Ok(())
}

/// Run Git with the project's environment, settings and filters.
pub(crate) fn git(folder: &Path, args: &[&str]) -> Found<Ended> {
    // Worktree add also starts checkout. Its wrapper needs the same environment.
    let ended = if args.contains(&WHOLE) {
        let mut command = std::process::Command::new("git");
        command.current_dir(folder).args(args.iter().map(|arg| path(arg)));
        for name in git_state::GIT_LOCATION {
            command.env_remove(name);
        }
        originals(&mut command)?;
        let (ok, out, errors) = base::process::Commands::new(1).execute(command, "git checkout", u64::MAX)?;
        Ended { code: i32::from(!ok), out, errors }
    } else {
        git_as(Env::Place, folder, &[&MADE[..], args].concat(), None, None)?
    };
    if !ended.well() {
        // Without the settings that only this command has: the person did not write them.
        let mut said = args;
        while let ["-c", _, rest @ ..] = said {
            said = rest;
        }
        return wrong(format!("git {}: {}", said.join(" "), decoded(&ended.errors).trim()));
    }
    Ok(ended)
}

/// The object that a name has; None when Git says that no object has it, and not that it could not look.
pub(crate) fn object(root: &Path, name: &str) -> Found<Option<String>> {
    let ended = git_as(Env::Place, root, &[MADE[0], MADE[1], "rev-parse", "--verify", "-q", name], None, None)?;
    let said = ended.text();
    match (ended.code, strip(&said)) {
        (0, id) if is_object_id(id) => Ok(Some(id.into())),
        (1, "") => Ok(None),
        _ => wrong(format!("Git cannot look for {name}: {}", decoded(&ended.errors).trim())),
    }
}

/// Whether there is a reference with this whole name. Git leaves out of its list one that it cannot read, so its file is looked for too.
fn referenced(root: &Path, name: &str) -> Found<bool> {
    let ended = git(root, &["for-each-ref", "--format=%(refname)", "--", name])?;
    if ended.text().lines().any(|line| line == name) {
        return Ok(true);
    }
    if name.split('/').any(|part| part.is_empty() || part.starts_with('.')) {
        return Ok(false); // no reference, and as a path it would lead to another place
    }
    let Some(common) = git_state::common_folder(root)? else { return Ok(false) };
    let mut place = common;
    for part in name.split('/') {
        place.push(path(part));
        match look::entry(&place)? {
            None => return Ok(false),
            Some(found) if found.is_dir() => {}
            Some(_) => return Ok(place.ends_with(path(name))),
        }
    }
    Ok(false)
}

/// The commit of a branch, here or remote, before that of a tag with its name, which Git would take. None if it is not a commit.
pub(crate) fn commit_of(root: &Path, rev: &str) -> Found<Option<String>> {
    let names = if is_object_id(rev) { Vec::new() } else { vec![format!("refs/heads/{rev}"), format!("refs/remotes/{rev}")] };
    for name in names {
        if referenced(root, &name)? {
            let commit = object(root, &format!("{name}^{{commit}}"))?;
            return commit
                .map_or_else(|| wrong(format!("Git cannot look for {name}, which is there")), |commit| Ok(Some(commit)));
        }
    }
    object(root, &format!("{rev}^{{commit}}"))
}

/// The tree of a commit, which two commits with the same files share.
pub(crate) fn tree_of(root: &Path, commit: &str) -> Found<String> {
    object(root, &format!("{commit}^{{tree}}"))?.ok_or_else(|| Trouble::Other(format!("the commit {commit} has no tree")))
}

/// What says that two paths are the same folder, however each one is written. None if it is not there.
fn identity(place: &Path) -> Found<Option<(u64, u64)>> {
    Ok(look::seen(place)?.map(|found| (found.dev(), found.ino())))
}

fn same_place(a: &Path, b: &Path) -> Found<bool> {
    Ok(identity(a)?.is_some_and(|a| identity(b).is_ok_and(|b| b == Some(a))))
}

/// An error if the tree would be the repository, in it or around it.
pub(crate) fn outside(root: &Path, place: &Path) -> Found<()> {
    let (root, tree) = (spelled(root), spelled(&place.join("tree")));
    for (inner, outer) in [(&tree, &root), (&root, &tree)] {
        let Some(outer) = identity(outer)? else { continue };
        for above in inner.ancestors() {
            if identity(above)? == Some(outer) {
                return wrong(format!("the verification tree must be outside the repository: {}", from_os(tree.as_os_str())));
            }
        }
    }
    Ok(())
}

/// The entry that Git has for `tree`, if it is a worktree of the repository of `root` by what both sides say.
fn entry_of(root: &Path, tree: &Path) -> Found<Option<PathBuf>> {
    let own = git_as(Env::Place, tree, &["rev-parse", "--absolute-git-dir"], None, None)?;
    let (true, Some(common)) = (own.well(), git_state::common_folder(root)?) else { return Ok(None) };
    let said = own.text();
    let own = spelled(&path(said.strip_suffix('\n').unwrap_or(&said)));
    let Some(above) = own.parent() else { return Ok(None) };
    if !same_place(above, &common.join("worktrees"))? {
        return Ok(None);
    }
    let Some(back) = look::read(&own.join("gitdir"), 1 << 16)? else { return Ok(None) };
    let back = from_system(&back);
    let back = own.join(path(back.strip_suffix('\n').unwrap_or(&back)));
    // A copy of a worktree says that it is the first one.
    if !back.parent().map_or(Ok(false), |back| same_place(back, tree))? {
        return Ok(None);
    }
    Ok(Some(own))
}

/// The same for the verification tree. An error for one without the mark that this program did not make: it is cleaned without asking,
/// and somebody can work there.
fn ours(root: &Path, tree: &Path, note: &Note) -> Found<Option<PathBuf>> {
    let Some(own) = entry_of(root, tree)? else { return Ok(None) };
    if !git_state::in_verification_tree(tree)? && !note.proves(tree, &own)? {
        let named = from_os(tree.as_os_str());
        let named = shown(&named).unwrap_or_else(|| quoted(&named));
        return wrong(format!(
            "{named} is a worktree of this repository that verify did not make, or it lost its mark. It can have work that is nowhere \
             else. Look first: git -C {named} status and git -C {named} log -5. To keep it: git worktree move {named} <other folder>, \
             or set HARNESS_VERIFY_DIR. Only if nothing in it is needed: git worktree remove --force {named}, which deletes also what \
             has no commit."
        ));
    }
    Ok(Some(own))
}

/// `prepare`, its first half: the tree at `commit`, written by Git, without what a run of before left but its build output.
pub(crate) fn checkout(root: &Path, commit: &str, place: &Path) -> Found<()> {
    let (root, tree) = (spelled(root), spelled(&place.join("tree")));
    let named = from_os(tree.as_os_str());
    git_as(Env::Place, &root, &["worktree", "prune"], None, None)?;
    let found = look::entry(&tree)?;
    let folder = found.as_ref().is_some_and(|found| found.is_dir());
    let note = Note::read(place)?;
    let own = if folder { ours(&root, &tree, &note)? } else { None };
    let (own, how) = if let Some(own) = own {
        whole(&tree, &own)?;
        let how = rules(&tree, commit)?;
        // It says how the files are again when they are.
        Note { folder: made(&tree)?, entry: made(&own)?, ..Note::default() }.write(place)?;
        renew(&tree, commit, &note, how.as_deref())?;
        (own, how)
    } else {
        let (Some(above), Some(name)) = (tree.parent(), tree.file_name()) else {
            return wrong(format!("{named} cannot be a verification tree"));
        };
        if found.is_some() && !(folder && safe_fs::list(above, &Name::new(&from_os(name))?)?.is_empty()) {
            return wrong(format!("{named} exists and is not a verification tree; remove it or set HARNESS_VERIFY_DIR"));
        }
        std::fs::create_dir_all(&tree).map_err(|error| os_error(&error, &tree))?;
        // Without the mark yet, it is known by this if the run is cut.
        Note { folder: made(&tree)?, ..Note::default() }.write(place)?;
        if let Err(why) = git(&root, &["-c", WHOLE, "worktree", "add", "--detach", "--force", &named, commit]) {
            let _ = std::fs::remove_dir(&tree); // only if Git left it empty
            return Err(why);
        }
        let Some(own) = entry_of(&root, &tree)? else { return wrong(format!("{named} went away")) };
        whole(&tree, &own)?;
        let how = rules(&tree, commit)?;
        (own, how)
    };
    for (name, text) in [(".harness/.gitignore", "*\n"), (MARK, "a verification tree: its hooks do not queue\n")] {
        put(&tree, &Part { name: name.into(), bytes: text.into(), mode: 0o666, modified: None })?;
    }
    Note { folder: made(&tree)?, entry: made(&own)?, commit: commit.into(), rules: how.unwrap_or_default() }.write(place)
}

/// Install the candidate's exact start, removing stale parts. Count copied files.
pub(crate) fn furnish(root: &Path, tree: &Path, candidate: &Candidate) -> Found<usize> {
    let (root, tree) = (spelled(root), spelled(tree));
    let own: HashSet<_> = candidate.start.iter().map(|part| part.name.as_str()).collect();
    let others = listed(&tree, &["ls-files", "--others", "-z", "--", ".agents", ".harness/installed.json", "check.sh"])?;
    let mut left = Vec::new();
    for name in others {
        // A folder is a repository that somebody left there: Git does not say what is in it.
        match name.strip_suffix('/') {
            Some(folder) if folder.starts_with(".agents/lib/") => walk(&tree, folder, &mut left)?,
            _ => left.push(name),
        }
    }
    let known = STARTS.iter().map(|name| (*name).to_owned());
    for name in left.into_iter().filter(|name| starts(name)).chain(known).filter(|name| !own.contains(name.as_str())) {
        let name = Name::new(&name)?;
        if safe_fs::exists(&tree, &name)? {
            safe_fs::remove(&tree, &name)?;
        }
    }
    let tracked: HashSet<_> = listed(&tree, &[&["ls-files", "-z", "--"], &HARNESS[..]].concat())?.into_iter().collect();
    let commit = candidate.judge.kind() == judge::Kind::Commit;
    let mut copied = 0;
    for name in harness_files(&root)? {
        if commit && starts(&name) || tracked.contains(&name) && look::seen(&tree.join(path(&name)))?.is_some() {
            continue;
        }
        if !own.contains(name.as_str()) {
            put(&tree, &read(&root, &name)?)?;
        }
        copied += 1;
    }
    let mut written = Vec::new();
    for part in &candidate.start {
        if !same(&tree, part)? {
            put(&tree, part)?;
            written.push(part.name.as_str());
        }
    }
    looked_at(&tree, &written)?;
    match candidate
        .start
        .iter()
        .find_map(|part| same(&tree, part).map_or_else(|why| Some(Err(why)), |same| (!same).then_some(Ok(part))))
    {
        Some(part) => wrong(format!("{} of the verification tree is not that of the candidate", part?.name)),
        None => Ok(copied),
    }
}

/// Makes Git look into files that were written after its checkout. Up to Git 2.55 it takes one with another size than in its index for
/// changed, and an attribute can give the file of the checkout another size with the same bytes in the commit.
fn looked_at(tree: &Path, names: &[&str]) -> Found<()> {
    if names.is_empty() {
        return Ok(());
    }
    let entries = git(tree, &[&["--literal-pathspecs", "ls-files", "-s", "-z", "--"], names].concat())?.out;
    let text = from_system(&entries);
    let known: Vec<_> = text.split('\0').filter_map(|entry| Some(entry.split_once('\t')?.1)).collect();
    if known.is_empty() {
        return Ok(());
    }
    let args = [MADE[0], MADE[1], "update-index", "-z", "--index-info"];
    let ended = git_as(Env::Place, tree, &args, Some(&entries), None)?;
    if !ended.well() {
        return wrong(format!("git {}: {}", args.join(" "), decoded(&ended.errors).trim()));
    }
    // Only these: a look at the others would run the filters of the project once more.
    git(tree, &[&["--literal-pathspecs", "add", "--refresh", "--"], &known[..]].concat()).map(|_| ())
}

pub(crate) fn listed(folder: &Path, args: &[&str]) -> Found<Vec<String>> {
    let ended = git_list(Env::Place, folder, &[&MADE[..], args].concat(), None)?;
    if !ended.well() {
        return wrong(format!("git {}: {}", args.join(" "), decoded(&ended.errors).trim()));
    }
    Ok(ended.text().split('\0').filter(|name| !name.is_empty()).map(String::from).collect())
}

/// Ignored harness files, without links. An incomplete list is an error.
pub(crate) fn harness_files(root: &Path) -> Found<Vec<String>> {
    let args = ["ls-files", "--others", "--ignored", "--exclude-standard", "--directory", "-z", "--"];
    let mut entries = listed(root, &[&args[..], &HARNESS[..]].concat())?;
    entries.sort_unstable();
    let mut found = Vec::new();
    for entry in entries {
        let name = entry.trim_end_matches('/');
        match look::entry(&root.join(path(name)))? {
            None => return Err(Trouble::Late(format!("{name} went away while it was being copied"))),
            Some(entry) if entry.is_symlink() => {}
            Some(entry) if entry.is_file() => found.push(name.into()),
            Some(entry) if entry.is_dir() => walk(root, name, &mut found)?,
            Some(_) => return wrong(format!("{name} is not a regular file, and the harness needs it")),
        }
    }
    Ok(found)
}

fn walk(root: &Path, folder: &str, found: &mut Vec<String>) -> Found<()> {
    for (name, kind) in safe_fs::list(root, &Name::new(folder)?)? {
        let place = format!("{folder}/{name}");
        match kind {
            Kind::File => found.push(place),
            Kind::Link => {}
            Kind::Other if look::entry(&root.join(path(&place)))?.is_some_and(|found| found.is_dir()) => {
                if !NEVER.contains(&name.as_str()) {
                    walk(root, &place, found)?;
                }
            }
            Kind::Other => return wrong(format!("{place} is not a regular file, and the harness needs it")),
        }
    }
    Ok(())
}

/// A file of the harness with its mode and its time. One that somebody writes meanwhile is read again.
pub(crate) fn read(root: &Path, name: &str) -> Found<Part> {
    let file = Name::new(name)?;
    for last in [false, false, true] {
        match safe_fs::read(root, &file, None) {
            Err(Trouble::Late(_)) if !last => continue,
            said => {
                let found = look::entry(&root.join(path(name)))?;
                let (Some(bytes), Some(found)) = (said?, found) else { break };
                return Ok(Part { name: name.into(), bytes, mode: found.mode() & 0o7777, modified: found.modified().ok() });
            }
        }
    }
    Err(Trouble::Late(format!("{name} went away while it was being copied")))
}

/// Whether the tree has a file with these bytes, that runs if it has to.
fn same(tree: &Path, part: &Part) -> Found<bool> {
    let name = Name::new(&part.name)?;
    // A link, a folder or a larger file is another: it is written again, and then an error is one.
    let Ok(Some(bytes)) = safe_fs::read(tree, &name, Some(LIST)) else { return Ok(false) };
    let runs = look::entry(&tree.join(path(&part.name)))?.is_some_and(|found| found.mode() & 0o100 == part.mode & 0o100);
    Ok(bytes == part.bytes && runs)
}

/// Writes a new file in the place of the one that is there, and never through a link: neither a link nor another name of the same
/// file can take it out of `root`. A folder in its place is an error.
pub(crate) fn put(root: &Path, part: &Part) -> Found<()> {
    let name = Name::new(&part.name)?;
    let (parent, last) = folder_of(root, &name, true)?;
    let failed = |error: Errno| os_error(&error.into(), &root.join(path(name.as_str())));
    match unlinkat(&parent, &last, AtFlags::empty()) {
        Ok(()) | Err(Errno::NOENT) => {}
        Err(error) => return Err(failed(error)),
    }
    let flags = OFlags::WRONLY | OFlags::CREATE | OFlags::EXCL | OFlags::NOFOLLOW | OFlags::CLOEXEC;
    let mut file = File::from(openat(&parent, &last, flags, Mode::from_raw_mode(part.mode as _)).map_err(failed)?);
    let written = file.write_all(&part.bytes).and_then(|()| match part.modified {
        None => Ok(()),
        Some(at) => {
            file.set_permissions(PermissionsExt::from_mode(part.mode))?;
            file.set_times(FileTimes::new().set_modified(at))
        }
    });
    written.map_err(|error| os_error(&error, &root.join(path(name.as_str()))))
}
