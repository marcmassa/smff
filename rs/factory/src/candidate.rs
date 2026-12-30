//! Which program judges a commit. All that says it, or starts it, is the *start*: it comes from the commit alone or, where Git
//! ignores the whole of SMFF, from the installation of the folder that asks. Nothing of it comes from what a run of before left.
use std::collections::hash_map::RandomState;
use std::fs::{DirBuilder, remove_dir_all};
use std::hash::BuildHasher;
use std::os::unix::fs::{DirBuilderExt, MetadataExt};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::SystemTime;

use base::error::{Found, Trouble, wrong};
use base::files::LIST;
use base::json::{Value, parse_bytes};
use base::process::Commands;
use base::text::{decoded, path, quoted};
use kernel::git_state::{self, GIT_LOCATION, MADE};
use kernel::inventory::{self, INVENTORY};
use kernel::judge::{self, Judge, Kind};
use kernel::look;
use kernel::python::os_error;

use crate::tree::{put, spelled};

const BOOT: &str = ".agents/bootstrap.sh";
const RUN: &str = ".agents/program/run.sh";
const SOURCE: &str = ".agents/program/source";
const CHECK: &str = "check.sh";
/// The start, with each `.sh` of `.agents/lib/` that its inventory names.
pub(crate) const STARTS: [&str; 5] = [CHECK, BOOT, RUN, SOURCE, INVENTORY];
/// Only the checkout of SMFF has it.
const CHECKOUT: &str = "rs/smff/Cargo.toml";
const INPUTS: &str = "rs/inputs";
const DIGEST: &str = "rs/source.sh";
/// The folders of a start: a link in the place of one would take it out of the commit.
const FOLDERS: [&str; 4] = [".agents", ".agents/lib", ".agents/program", ".harness"];
/// With these, whoever calls could change what the launcher and the checks read or run. Bash also takes functions, as `BASH_FUNC_*`.
const LIES: [&str; 9] =
    ["ROOT_DIR", "BASH_ENV", "ENV", "SHELLOPTS", "BASHOPTS", "CDPATH", "GLOBIGNORE", "SMFF_ZONES", "SMFF_ZONES_FROM"];
const SECONDS: u64 = 60;

/// A file of the start, with the bytes that the tree has to have.
pub(crate) struct Part {
    pub name: String,
    pub bytes: Vec<u8>,
    pub mode: u32,
    /// Of a file of the installation, for its copy keeps its mode and its time. One of Git gets those of any checkout.
    pub modified: Option<SystemTime>,
}

pub(crate) struct Candidate {
    pub judge: Judge,
    pub start: Vec<Part>,
}

/// Preserve the origin for the queue. An unsuccessful launcher or an invalid
/// start belongs to this commit. I/O and other uncertain errors default to shared.
pub(crate) enum Failure {
    Invalid(Trouble),
    Program(Trouble),
    Shared(Trouble),
}

impl From<Trouble> for Failure {
    fn from(why: Trouble) -> Self {
        Self::Shared(why)
    }
}

impl From<Failure> for Trouble {
    fn from(failure: Failure) -> Self {
        match failure {
            Failure::Invalid(why) | Failure::Program(why) | Failure::Shared(why) => why,
        }
    }
}

fn invalid<T>(why: String) -> Result<T, Failure> {
    Err(Failure::Invalid(Trouble::Other(why)))
}

/// Whether a name of a project is of the start, wherever the file comes from.
pub(crate) fn starts(name: &str) -> bool {
    STARTS.contains(&name) || name.starts_with(".agents/lib/") && name.ends_with(".sh")
}

/// The environment for the launcher and the checks: without the place of a repository, which a hook of Git gives, and without `LIES`.
pub(crate) fn environment(command: &mut Command) {
    for (name, _) in std::env::vars_os() {
        if GIT_LOCATION.iter().chain(&LIES).any(|one| name == *one) || name.as_encoded_bytes().starts_with(b"BASH_FUNC_") {
            command.env_remove(name);
        }
    }
}

/// The program that judges `commit`, which answered by itself, and the start with which it did. The records are of `project`.
/// An error, before any record is read, if nobody can know which one it is or it is not in the store. It compiles nothing.
pub(crate) fn of(project: &Path, commit: &str) -> Result<Candidate, Failure> {
    let short = &commit[..commit.len().min(12)];
    let entries = listed(project, commit, &[CHECK, ".agents", ".harness", CHECKOUT, INPUTS, DIGEST])?;
    if let Some(bad) = entries.iter().find(|entry| FOLDERS.contains(&entry.name.as_str())) {
        return invalid(format!("the commit {short} has only a part of what starts SMFF: {} is no folder in it", bad.name));
    }
    let has = |name: &str| entries.iter().any(|entry| entry.name == name);
    let checkout = has(CHECKOUT);
    let found: Vec<_> = entries.iter().filter(|entry| starts(&entry.name)).collect();
    if checkout && (has(INVENTORY) || has(SOURCE)) {
        return invalid(format!(
            "the commit {short} has what starts a project and what starts the checkout of SMFF, so nobody knows its program"
        ));
    }
    let before = |lost: &str| {
        invalid(format!(
            "the commit {short} is of before the program of SMFF, or lacks a part of it ({lost}), so nothing can judge it"
        ))
    };
    let (kind, mut start) = if checkout {
        if let Some(lost) = [DIGEST, INPUTS, RUN].iter().find(|name| !has(name)) {
            return before(&format!("{lost} is not in it"));
        }
        let inputs = contents(project, commit, listed(project, commit, &[INPUTS])?)?.pop();
        let inputs = inputs.map(|part| decoded(&part.bytes).into_owned()).unwrap_or_default();
        let more: Vec<_> = ["rs"].into_iter().chain(inputs.lines().filter(|line| !line.is_empty())).collect();
        whole(short, &[CHECK, BOOT, RUN], &has)?;
        let mut all: Vec<Entry> = listed(project, commit, &more)?;
        all.extend(entries.iter().filter(|entry| starts(&entry.name)).cloned());
        all.sort_by(|a, b| a.name.cmp(&b.name));
        all.dedup_by(|a, b| a.name == b.name);
        (Kind::Commit, contents(project, commit, all)?)
    } else if found.is_empty() {
        if let Some(name) = programs(project, commit)? {
            return invalid(format!(
                "the commit {short} has {}, which its checks could run, so the installation of this computer cannot say that it judged it",
                quoted(&name)
            ));
        }
        let start = installed(project).map_err(|why| {
            Trouble::Other(format!("the commit {short} has nothing of SMFF, and no installation can judge it: {}", why.said()))
        })?;
        (Kind::Installation, start)
    } else {
        if has(BOOT) && has(CHECK) && !has(RUN) && !has(SOURCE) {
            return before(&format!("{RUN} and {SOURCE} are not in it"));
        }
        whole(short, &STARTS, &has)?;
        let start = contents(project, commit, found.into_iter().cloned().collect())?;
        let record = start.iter().find(|part| part.name == INVENTORY).and_then(|part| parse_bytes(&part.bytes));
        let Some(record) = record else { return invalid(format!("{INVENTORY} of the commit {short} is not valid JSON")) };
        whole(short, &scripts(&record), &has)?;
        (Kind::Commit, start)
    };
    let folder = Private::new()?;
    for part in &start {
        put(&folder.0, part)?;
    }
    if checkout {
        // Its digest is worked out by the script of the commit, over the files of the commit.
        let mut said = answered(&folder.0, DIGEST, &[], short, "its source cannot be listed")?;
        if said.last() != Some(&b'\n') {
            said.push(b'\n');
        }
        let source = Part { name: SOURCE.into(), bytes: said, mode: 0o666, modified: None };
        put(&folder.0, &source)?;
        start.push(source);
    }
    let build = if checkout { "In a worktree of that commit, build it: ./rs/build.sh" } else { "" };
    let answer = answered(&folder.0, BOOT, &["program", "--version"], short, build)?;
    Ok(Candidate { judge: judge::of_candidate(project, &folder.0, &answer, kind)?, start })
}

/// The first name of a commit that is, on a disk that ignores case too, of what SMFF runs.
fn programs(project: &Path, commit: &str) -> Found<Option<String>> {
    // Two letters have a capital that is that of another one.
    let folded = |name: &str| name.to_lowercase().to_uppercase().to_lowercase();
    let runs = |name: &str| {
        let name = folded(name);
        STARTS.contains(&name.as_str())
            || FOLDERS.contains(&name.as_str())
            || [".agents/lib/", ".agents/program/"].iter().any(|folder| name.starts_with(folder))
    };
    let ended = git_state::git(project, &[MADE[0], MADE[1], "ls-tree", "-r", "-z", "--name-only", "--full-tree", commit], None)?;
    if !ended.well() {
        return wrong(format!("Git cannot list the commit {commit}: {}", decoded(&ended.errors).trim()));
    }
    Ok(ended.text().split('\0').find(|name| runs(name)).map(String::from))
}

/// An error with the names that a commit lacks.
fn whole(short: &str, names: &[&str], has: &dyn Fn(&str) -> bool) -> Result<(), Failure> {
    let lost: Vec<_> = names.iter().filter(|name| !has(name)).copied().collect();
    if lost.is_empty() {
        return Ok(());
    }
    invalid(format!("the commit {short} has only a part of what starts SMFF. It lacks {}", lost.join(", ")))
}

/// Each `.sh` of `.agents/lib/` that an inventory names.
fn scripts(record: &Value) -> Vec<&str> {
    let files = record.get("files").and_then(Value::dict).unwrap_or_default().iter().map(|(name, _)| name.as_str());
    files.filter(|name| name.starts_with(".agents/lib/") && name.ends_with(".sh")).collect()
}

/// The start of the installation of a folder, as it is there now.
fn installed(project: &Path) -> Found<Vec<Part>> {
    let Some(record) = inventory::load(project, project)? else { return wrong(format!("{INVENTORY} is missing in it")) };
    let mut names = STARTS.to_vec();
    names.extend(scripts(&record));
    let part = |name: &str| {
        let place = project.join(path(name));
        let (Some(bytes), Some(found)) = (look::read(&place, LIST)?, look::seen(&place)?) else {
            return wrong(format!("{name} is missing in it"));
        };
        Ok(Part { name: name.into(), bytes, mode: found.mode() & 0o7777, modified: found.modified().ok() })
    };
    names.into_iter().map(part).collect()
}

#[derive(Clone)]
struct Entry {
    mode: String,
    object: String,
    size: u64,
    name: String,
}

/// The files that a commit has with these names, or below them.
fn listed(project: &Path, commit: &str, names: &[&str]) -> Found<Vec<Entry>> {
    let args = [&MADE[..], &["ls-tree", "-r", "-l", "-z", "--full-tree", commit, "--"], names].concat();
    let ended = git_state::git(project, &args, None)?;
    let failed = || Trouble::Other(format!("Git cannot list the commit {commit}: {}", decoded(&ended.errors).trim()));
    if !ended.well() {
        return Err(failed());
    }
    let entry = |line: &str| {
        let (about, name) = line.split_once('\t')?;
        let mut about = about.split_ascii_whitespace();
        let (mode, _, object, size) = (about.next()?, about.next()?, about.next()?, about.next()?);
        // A submodule has no size.
        Some(Entry { mode: mode.into(), object: object.into(), size: size.parse().unwrap_or(0), name: name.into() })
    };
    ended.text().split('\0').filter(|line| !line.is_empty()).map(|line| entry(line).ok_or_else(failed)).collect()
}

/// The bytes that Git keeps, with no filter nor attribute. An error for a link, a submodule or one that is too large.
fn contents(project: &Path, commit: &str, entries: Vec<Entry>) -> Result<Vec<Part>, Failure> {
    let mut asked = Vec::new();
    for entry in &entries {
        if !matches!(entry.mode.as_str(), "100644" | "100755") {
            return invalid(format!("{} is no plain file in the commit {commit}, and it starts SMFF", quoted(&entry.name)));
        }
        if entry.size > LIST {
            return invalid(format!("{} of the commit {commit} is larger than {LIST} bytes", quoted(&entry.name)));
        }
        asked.extend_from_slice(entry.object.as_bytes());
        asked.push(b'\n');
    }
    let ended = git_state::git(project, &[MADE[0], MADE[1], "cat-file", "--batch"], Some(&asked))?;
    let mut left = ended.out.as_slice();
    let mut parts = Vec::new();
    for entry in entries {
        let head = format!("{} blob {}\n", entry.object, entry.size);
        let size = entry.size as usize;
        let body = left.strip_prefix(head.as_bytes()).and_then(|rest| rest.split_at_checked(size));
        let Some((bytes, rest)) = body.and_then(|(bytes, rest)| Some((bytes, rest.strip_prefix(b"\n")?))) else {
            let why = decoded(&ended.errors);
            return Err(Trouble::Other(format!(
                "Git cannot read {} of the commit {commit}: {}",
                quoted(&entry.name),
                why.trim()
            ))
            .into());
        };
        left = rest;
        let mode = if entry.mode == "100755" { 0o777 } else { 0o666 };
        parts.push(Part { name: entry.name, bytes: bytes.into(), mode, modified: None });
    }
    Ok(parts)
}

/// What a script of the start prints. An error with all that it says if it fails, for the launcher says there how to have the program.
fn answered(start: &Path, script: &str, args: &[&str], short: &str, help: &str) -> Result<Vec<u8>, Failure> {
    let mut command = Command::new(start.join(script));
    command.args(args).current_dir(start);
    environment(&mut command);
    let name = format!("{script} of the commit {short}");
    let (well, out, errors) = Commands::new(1).execute(command, &name, SECONDS).map_err(|why| match why {
        Trouble::Missing(why) => Trouble::Other(format!("{name} cannot be run: {why}")),
        other => other,
    })?;
    if well {
        return Ok(out);
    }
    let said = [decoded(&errors).trim(), help].join("\n");
    let why =
        Trouble::Other(format!("the commit {short} is judged only by its own program, and it does not answer. {}", said.trim()));
    Err(if script == BOOT { Failure::Program(why) } else { Failure::Invalid(why) })
}

/// A folder of this process, new each time, that nobody else can look at. It goes away with all that it has.
struct Private(PathBuf);

impl Private {
    fn new() -> Found<Self> {
        let place = std::env::temp_dir().join(format!("smff-start-{:016x}", RandomState::new().hash_one(())));
        DirBuilder::new().mode(0o700).create(&place).map_err(|error| os_error(&error, &place))?;
        // The launcher compares the whole path of its root.
        Ok(Self(spelled(&place)))
    }
}

impl Drop for Private {
    fn drop(&mut self) {
        let _ = remove_dir_all(&self.0); // the system cleans its temporary folder
    }
}
