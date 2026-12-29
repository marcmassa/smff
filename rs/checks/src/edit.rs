//! `continuous.py on-edit`: what a command-line agent calls after each edit. It never bothers: it waits only a moment for a
//! turn, and one that is stopped leaves its files for the next edit.
use std::collections::{BTreeMap, BTreeSet};
use std::fs::{Metadata, OpenOptions};
use std::io::{self, Read, Write};
use std::path::{Path, PathBuf};

use base::error::{Found, Trouble, wrong};
use base::files::mark_of;
use base::json::{Value, parse_bytes};
use base::text::{from_os, path, quoted};
use kernel::git_state::common_folder;
use kernel::look;
use kernel::safe_fs::{self, Name as File};

use crate::phase::tasks::{self, resolved, state};
use crate::phase::{self, Options, Report, each, fire, of_stage};
use crate::quality::warn;
use crate::{Judge, Name, Planner, cache, inputs, judge, records, turns};

const STAMP: &str = ".harness/edit-stamp";
const PENDING: &str = ".harness/pending-edits.json";
const AT_ONCE: usize = 25;
/// The event of an edit has the whole text that was written.
const EVENT: u64 = 64 << 20;

/// The project in a worktree, and the files edited there, by their names in it.
type Edited = (PathBuf, BTreeSet<Name>);
/// What `tasks::worktrees` gives.
type Listed = BTreeMap<PathBuf, (PathBuf, String)>;

// Whether a folder between `tree` and the file has a repository or a worktree of its own.
fn plain(tree: &Path, file: &Path) -> Found<bool> {
    // Without its own name: the project itself can be the one that is named.
    let inside = file.strip_prefix(tree).ok().and_then(Path::parent).into_iter().flat_map(Path::ancestors);
    for folder in inside.filter(|folder| !folder.as_os_str().is_empty()) {
        if look::seen(&tree.join(folder).join(".git"))?.is_some() {
            return Ok(false);
        }
    }
    Ok(true)
}

// One that Git does not list is of another repository, or of this one and moved by hand: then nobody can judge there.
fn unlisted<'a>(root: &Path, file: &Path, mut tops: impl Iterator<Item = &'a PathBuf>) -> Found<()> {
    for folder in file.ancestors().skip(1) {
        let Some(found) = look::seen(&folder.join(".git"))? else { continue };
        if found.is_file()
            && !tops.any(|top| top == folder)
            && let Ok(common @ Some(_)) = common_folder(folder)
            && common == common_folder(root)?
        {
            return wrong(format!("{} is in a worktree that Git does not list", quoted(&from_os(file.as_os_str()))));
        }
        break;
    }
    Ok(())
}

/// Each file where it is: in `root`, or in the same project of another worktree. One of another repository, or outside of Git,
/// is left out. Only a file that is not plainly in `root` costs a question to Git. What cannot be known of one is a finding.
fn locate(root: &Path, files: &[Name], lost: &mut Vec<(Name, Trouble)>) -> Vec<Edited> {
    let mut trees: Vec<Edited> = vec![];
    let mut listed = None;
    for name in files {
        let (tree, relative) = match place(root, name, &mut listed) {
            Ok(Some(found)) => found,
            Ok(None) => continue,
            Err(e) => {
                lost.push((name.clone(), e));
                continue;
            }
        };
        match trees.iter_mut().find(|(other, _)| *other == tree) {
            Some((_, names)) => drop(names.insert(relative)),
            None => trees.push((tree, BTreeSet::from([relative]))),
        }
    }
    trees
}

fn place(root: &Path, name: &str, listed: &mut Option<Listed>) -> Found<Option<(PathBuf, Name)>> {
    let file = resolved(&root.join(path(name)));
    let tree = if file.starts_with(root) && plain(root, &file)? {
        root.to_owned()
    } else {
        if listed.is_none() {
            *listed = Some(tasks::worktrees(root)?);
        }
        let above = listed.iter().flatten().map(|(tree, _)| tree).filter(|tree| file != **tree && file.starts_with(tree));
        match above.max_by_key(|tree| tree.components().count()) {
            Some(tree) if plain(tree, &file)? => tree.clone(),
            _ => {
                unlisted(root, &file, listed.iter().flatten().map(|(_, (top, _))| top))?;
                return Ok(None);
            }
        }
    };
    let relative = from_os(file.strip_prefix(&tree).unwrap_or(&file).as_os_str());
    Ok(Some((tree, if relative.is_empty() { ".".into() } else { relative })))
}

/// The files of the project written after the stamp of the previous call, which is then moved. The first call only leaves it.
fn changed(home: &Judge) -> Found<Vec<Name>> {
    let root = home.root();
    let stamp = root.join(STAMP);
    let since = look::seen(&stamp);
    {
        let _guard = cache::lock(home)?;
        cache::touch(home)?;
    }
    if let Err(e) = safe_fs::replace(root, &File::new(STAMP)?, b"") {
        warn(format!("[WARN] could not save {STAMP}, so nobody knows what changed: {e}"));
        return Ok(vec![]);
    }
    let Some(since) = since?.map(|found| found.modified()).transpose()? else { return Ok(vec![]) };
    let newer = || {
        let mut found = vec![];
        for name in inputs::project_files(root)? {
            if look::seen(&root.join(path(&name)))?.map(|m| m.modified()).transpose()?.is_some_and(|at| at > since) {
                found.push(name);
            }
        }
        Ok(found)
    };
    let found = newer();
    if found.is_err() {
        // What could not be listed has to be asked again.
        OpenOptions::new().write(true).open(&stamp)?.set_modified(since)?;
    }
    found
}

fn full(tree: &Path, name: &str) -> Name {
    from_os(tree.join(path(name)).as_os_str())
}

/// The file that the event of a tool names. None when it names none, as a shell, or is broken: then any file may have changed.
fn event() -> Found<Option<Name>> {
    let broken = |why: &str| {
        warn(format!("[WARN] the event {why}: what changed since the last call is checked"));
        Ok(None)
    };
    let mut bytes = vec![];
    io::stdin().lock().take(EVENT + 1).read_to_end(&mut bytes)?;
    if bytes.len() as u64 > EVENT {
        return broken("is too large");
    }
    let Some(event @ Value::Dict(_)) = parse_bytes(&bytes) else { return broken("is not a JSON object") };
    let Some(input) = event.get("tool_input").filter(|input| input.is_true()) else { return Ok(None) };
    if input.dict().is_none() {
        return broken("has a tool_input that is no object");
    }
    match input.get("file_path").filter(|file| file.is_true()) {
        None => Ok(None),
        Some(Value::Text(file)) if named(file) => Ok(Some(file.clone())),
        Some(Value::Text(file)) => wrong(format!("{} is not the name of a file", quoted(file))),
        Some(_) => broken("has a file_path that is no text"),
    }
}

/// The checks of `edit` and the hooks on each file, in its worktree. Then the phases of a `tasks.md` that this edit completed.
/// What fails in another worktree or in a phase is a finding, and the rest goes on. An error in `root` is given at the end.
fn check(home: &Judge, planner: Planner, located: &[Edited], report: &mut Report) -> Found<bool> {
    let root = home.root();
    let mut left = AT_ONCE;
    let (own, others): (Vec<_>, Vec<_>) = located.iter().partition(|(tree, _)| tree == root);
    let (mut trees, mut passed) = (vec![], true);
    for (tree, names) in own.into_iter().chain(others) {
        if left == 0 {
            break;
        }
        let names: Vec<_> = names.iter().take(left).cloned().collect();
        left -= names.len();
        match if tree == root { Ok(home.clone()) } else { home.for_worktree(tree) } {
            Ok(place) => trees.push((place, names)),
            Err(e) => {
                report.said.push(format!("[FAIL] {e}"));
                passed = false;
            }
        }
    }
    let declared = of_stage(root, "edit")?;
    let mut wrong = None;
    for (place, names) in &trees {
        let tree = place.root();
        let code: Vec<_> = names.iter().filter(|name| tasks::folder(name).is_none()).cloned().collect();
        let files = |check: &_| {
            let paths = inputs::paths_of(check)?.unwrap_or_else(|| vec!["*".into()]);
            Ok(code.iter().filter(|name| inputs::matches(name, &paths)).cloned().collect::<Vec<_>>())
        };
        let mut wanted = vec![];
        for check in &declared {
            if (tree == root || check.get("worktrees").is_none_or(Value::is_true)) && !files(check)?.is_empty() {
                wanted.push(check.clone());
            }
        }
        let mut here = Report { now: true, waits: report.waits, ..Report::default() };
        let mut ended = vec![];
        if !wanted.is_empty() {
            ended.push(each(place, planner, &wanted, &files, &mut here));
        }
        report.waits = here.waits;
        for name in &code {
            ended.push(fire(root, "on_code_edit", ("HOOK_FILE", &full(tree, name))).map(|(good, said)| {
                here.said.extend((!good).then_some(said));
                good
            }));
        }
        for one in ended {
            match one {
                Ok(good) => passed &= good,
                Err(e @ Trouble::Stopped(_)) => return Err(e),
                Err(e) if tree == root && wrong.is_none() => wrong = Some(e),
                Err(e) => {
                    here.said.push(format!("[FAIL] {e}"));
                    passed = false;
                }
            }
        }
        if !here.said.is_empty() && tree != root {
            report.said.push(format!("in {}:", from_os(tree.as_os_str())));
        }
        report.said.append(&mut here.said);
    }
    let edited: Vec<_> = trees.iter().map(|(place, _)| place.root().to_owned()).collect();
    for (place, names) in &trees {
        for name in names.iter().filter(|name| tasks::folder(name).is_some()) {
            match complete(home, planner, place.root(), name, &edited, report) {
                Ok(good) => passed &= good,
                Err(e @ Trouble::Stopped(_)) => return Err(e),
                Err(e) => {
                    report.said.push(format!("[FAIL] {}: {e}", quoted(&full(place.root(), name))));
                    passed = false;
                }
            }
        }
    }
    wrong.map_or(Ok(passed), Err)
}

/// A phase whose checks did not all run was not said: the next edit finds it again.
fn complete(home: &Judge, planner: Planner, tree: &Path, name: &str, edited: &[PathBuf], report: &mut Report) -> Found<bool> {
    let root = home.root();
    let (feature, new) = tasks::finished(home, name, tree)?;
    if new.is_empty() {
        return Ok(true);
    }
    let mut run = || {
        let workdir = tasks::workdir(root, tree, &feature, edited)?;
        let (place, note) = if workdir == root {
            (home.clone(), String::new())
        } else {
            (home.for_worktree(&workdir)?, format!(" (checks run in {})", from_os(workdir.as_os_str())))
        };
        report.said.push(format!("phase complete in {feature}: {}{note}", new.join("; ")));
        phase::phase(&place, planner, Some(&feature), true, report)
    };
    let ended = run();
    if report.waits || ended.is_err() {
        tasks::again(home, &feature, &new)?;
    }
    ended
}

/// What a file is now. None when it is none, or cannot be seen.
fn mark(root: &Path, name: &str) -> Option<[i64; 4]> {
    look::seen(&root.join(path(name))).ok()?.filter(Metadata::is_file).map(|found| mark_of(&found))
}

// What another edit left meanwhile stays. This one settles only what was pending when it began, and is still what it looked at.
fn keep(home: &Judge, settled: &[(Name, Option<[i64; 4]>)], found: BTreeSet<Name>, before: bool) -> Found<()> {
    let root = home.root();
    if found.is_empty() && !before {
        return Ok(());
    }
    let _guard = cache::held(home, || Ok(()))?;
    let mut all = found;
    let settles = |name: &Name| settled.iter().any(|(one, at)| one == name && *at == mark(root, name));
    all.extend(pending(root).into_iter().filter(|name| !settles(name)));
    let all = Value::List(all.into_iter().map(Value::Text).collect());
    let write = || {
        cache::touch(home)?;
        records::write(root, &File::new(PENDING)?, &Value::Dict(vec![("files".into(), all)]), true)
    };
    if let Err(e) = write() {
        warn(format!("[WARN] could not save {PENDING}: {e}"));
    }
    Ok(())
}

/// The files that the hook found something in, or could not check.
pub(crate) fn pending(root: &Path) -> Vec<Name> {
    files_of(state(root, PENDING).ok().flatten())
}

fn files_of(record: Option<Vec<(String, Value)>>) -> Vec<Name> {
    let files = record.into_iter().flatten().find(|(key, _)| key == "files");
    let names = files.iter().filter_map(|(_, v)| v.list()).flatten().filter_map(Value::text);
    names.filter(|name| named(name)).map(String::from).collect()
}

// Half of a character that is no byte of a name would give the name of another file.
fn named(name: &str) -> bool {
    from_os(path(name).as_os_str()) == name
}

fn run(o: &Options, running: Option<&str>, planner: Planner) -> Found<bool> {
    let root = o.root()?;
    let home = judge::of(&root, running.unwrap_or_default())?;
    let mut files = o.files.clone();
    let named = if o.event { event()? } else { None };
    // Until here nothing was started, and the end of the event can never come.
    turns::listen()?;
    if o.changed || o.event && named.is_none() {
        files.extend(changed(&home)?);
    }
    files.extend(named);
    let before = state(&root, PENDING).unwrap_or_else(|e| {
        warn(format!("[WARN] what was found before is lost: {e}"));
        Some(vec![])
    });
    let some = before.is_some();
    let settled: Vec<_> = files_of(before).into_iter().map(|name| (name.clone(), mark(&root, &name))).collect();
    let there = |name: &&Name| look::seen(&root.join(path(name))).map_or(true, |found| found.is_some_and(|f| f.is_file()));
    files.extend(settled.iter().map(|(name, _)| name).filter(there).cloned());
    let mut lost = vec![];
    let located = locate(&root, &files, &mut lost);
    let mut report = Report { now: true, ..Report::default() };
    report.said.extend(lost.iter().map(|(name, e)| format!("[FAIL] {}: {e}", quoted(name))));
    let ended = check(&home, planner, &located, &mut report);
    // A program that was changed meanwhile settles nothing.
    cache::current(&home).inspect_err(|_| phase::tell(&report, true))?;
    let ended = ended.map(|passed| passed && lost.is_empty());
    let whole = |(tree, names): &Edited| -> Vec<Name> {
        let name = |name: &Name| if *tree == root { name.clone() } else { full(tree, name) };
        names.iter().map(name).collect()
    };
    let mut found = BTreeSet::new();
    if ended != Ok(true) || report.waits {
        found.extend(located.iter().flat_map(whole).chain(lost.into_iter().map(|(name, _)| name)));
    }
    keep(&home, &settled, found, some)?;
    phase::tell(&report, ended != Ok(false));
    ended
}

/// By hand: 0, 2 if something was found, 1 after an error, 128 + the signal that stopped it. With `--reply-json`, `{}` and 0 whatever happens.
pub(crate) fn main(args: &[String], running: Option<&str>, planner: Planner) -> Found<u8> {
    let reply = args.iter().any(|arg| arg.len() > 3 && "--reply-json".starts_with(arg.split('=').next().unwrap_or(arg)));
    let code = match phase::options(args) {
        Ok(o) if o.json || o.workdir.is_some() => wrong("unrecognized arguments: only phase-checks takes --json and --workdir"),
        Ok(o) => match run(&o, running, planner) {
            Ok(passed) => Ok(if passed { 0 } else { 2 }),
            Err(e @ Trouble::Stopped(_)) => Err(e),
            Err(e) => {
                warn(format!("[FAIL] continuous checks: {e}"));
                Ok(1)
            }
        },
        Err(e) => Err(e),
    };
    if !reply {
        return code;
    }
    if let Err(e) = code {
        warn(e.to_string());
    }
    let _ = writeln!(io::stdout(), "{{}}");
    Ok(0)
}
