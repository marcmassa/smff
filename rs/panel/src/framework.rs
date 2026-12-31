//! Whether the framework of a project is what the main line of the checkout exports.
//!
//! The checkout exports each commit of its main line once, with `git archive` and its own `export`, into a shared cache:
//! an export changes files, and its list is code. Each project is compared with that release by the rules of `update-plan`:
//! a file to add, replace or remove is behind; a conflict is changed by the project; one whose record has no digest is not
//! known. Only the files of the checkout run. Of a project nothing runs and nothing is written, and its files have a limit.
use std::collections::{BTreeSet, HashMap};
use std::fs;
use std::hash::{DefaultHasher, Hash, Hasher};
use std::process::Command;
use std::sync::{Arc, atomic::AtomicBool};
#[path = "release.rs"]
mod release;
use release::Made;

use crate::catalogue::catalogue;
use crate::files::{MANIFEST, is_folder, is_link, is_there, join, load, mark_of, read_bytes, real};
use crate::inventory::{Action, INVENTORY, plan};
use crate::json::Value;
use crate::newer::History;
use crate::panel_git::{execute, run};
use crate::record::record;
use crate::refs::{Id, main_line, repository, tips};
use crate::text::{clean, decoded, from_os, path};
use crate::trouble::{Found, Trouble, wrong};

/// Bytes of a file of a project that is compared.
const LARGEST: u64 = 20_000_000;
/// Paths that are named for each count.
const LISTED: usize = 100;
/// Bytes of the journal of an update.
const JOURNAL: u64 = 1_000_000;
/// Seconds that an export can last.
const EXPORT: u64 = 300;

record! {
    Names { behind: Vec<String>, changed: Vec<String>, unknown: Vec<String> }
}

record! {
    /// How far a project is from the last release. `state`: origin, current, behind, ahead, not known or no record; `behind`, `changed`
    /// and `unknown`: how many files; `version`: of the record; `commit`: of the release; `why`: what could not be read.
    State {
        state: String,
        newer: Option<bool>,
        behind: Option<usize>,
        changed: Option<usize>,
        unknown: Option<usize>,
        files: Option<Names>,
        version: Option<String>,
        commit: Option<Id>,
        why: Option<String>,
    }
}

impl State {
    fn new(state: &str) -> Self {
        State {
            state: state.into(),
            newer: None,
            behind: None,
            changed: None,
            unknown: None,
            files: None,
            version: None,
            commit: None,
            why: None,
        }
    }

    fn unknown(why: String) -> Self {
        State { why: Some(why), ..State::new("not known") }
    }
}

/// The record of the installation of a project, after the files that `plan` reads are known to be regular files of a size that
/// can be read. None without a record.
fn record(root: &str) -> Found<Option<Value>> {
    let home = [root.to_string()];
    if is_there(&join(root, MANIFEST)) {
        load(&join(root, MANIFEST), &home)?;
    }
    let backups = join(root, ".harness/backups");
    if is_folder(&backups) && !is_link(&backups) {
        for name in fs::read_dir(path(&backups))?.flatten().map(|entry| from_os(&entry.file_name())) {
            let journal = format!("{backups}/{name}/journal.json");
            if is_there(&journal) {
                read_bytes(&journal, JOURNAL, &home)?;
            }
        }
    }
    match load(&join(root, INVENTORY), &home) {
        Err(Trouble::Missing(_)) => Ok(None),
        said => said.map(Some),
    }
}

/// What tells that the files of a project changed. An error for one that is too large to compare.
fn marks(root: &str, paths: &BTreeSet<&str>) -> Found<u64> {
    let mut hash = DefaultHasher::new();
    for relative in paths {
        let Ok(said) = fs::symlink_metadata(path(&join(root, relative))) else {
            false.hash(&mut hash);
            continue;
        };
        if said.len() > LARGEST {
            return wrong(format!("{} is larger than {} MB", clean(relative), LARGEST / 1_000_000));
        }
        (said.file_type(), mark_of(&said)).hash(&mut hash);
        #[cfg(unix)]
        std::os::unix::fs::MetadataExt::mode(&said).hash(&mut hash);
    }
    Ok(hash.finish())
}

/// The release of the main line of a checkout, and how far each project is from it.
pub struct Origin {
    checkout: String,
    main: &'static str,
    common: String,
    made: Option<Made>,
    pub(crate) stopped: Arc<AtomicBool>,
    /// What was compared last of each project, and what came of it.
    known: HashMap<String, ((Id, u64, bool), State)>,
    history: History,
    mine: HashMap<String, bool>,
}

impl Origin {
    /// A checkout of SMFF: a repository with a main line, every module and no record of an installation of its own. None for
    /// any other folder.
    pub fn of(checkout: &str) -> Option<Self> {
        let checkout = real(checkout);
        let found = repository(&checkout).ok()?.filter(|found| !found.nested)?;
        let main = main_line(&tips(&checkout).ok()?)?;
        let whole = catalogue(&checkout).ok()?.iter().flat_map(|module| &module.paths).all(|path| {
            let place = join(&checkout, path);
            if path.ends_with('/') { is_folder(&place) } else { is_there(&place) }
        });
        let is_origin = whole && !is_there(&join(&checkout, INVENTORY));
        let (known, mine) = Default::default();
        is_origin.then_some(Origin {
            checkout,
            main,
            common: found.common,
            made: None,
            stopped: Arc::default(),
            known,
            history: History::default(),
            mine,
        })
    }

    fn export(&self, commit: &Id, folder: &str) -> Found<()> {
        let (source, release) = (join(folder, "source"), join(folder, "release"));
        fs::create_dir(path(&source))?;
        crate::tar::extract(&run(&self.checkout, &["archive", "--format=tar", commit])?, &source)?;
        let bootstrap = join(&source, ".agents/bootstrap.sh");
        if crate::files::blocked(&source, ".agents/bootstrap.sh") {
            return wrong("the checkout has no regular export command");
        }
        // Git has not the digest that `rs/build.sh` writes, and the entry finds the program of that version by it.
        if is_there(&join(&source, "rs/inputs")) {
            fs::write(path(&join(&source, ".agents/program/source")), update::program_of(&path(&source))?)?;
        }
        let mut command = Command::new(path(&bootstrap));
        command.env("PATH", crate::bridge::listed_paths(&self.checkout, &[])?);
        command.current_dir(path(&source));
        command.arg("export").arg(path(&release)).env_remove("ROOT_DIR");
        let (well, mut said, more) = execute(command, "the export of the framework", EXPORT)?;
        if !well {
            said.extend(more);
            let said = decoded(&said).into_owned();
            let from = said.char_indices().rev().nth(499).map_or(0, |(place, _)| place);
            return wrong(format!("could not export the framework release: {}", &said[from..]));
        }
        Ok(())
    }

    /// Check the tip and seal before using an export, even if another panel made it.
    pub fn renew(&mut self) -> Found<()> {
        let tips = tips(&self.checkout)?;
        let Some((_, commit)) = tips.into_iter().find(|(name, _)| name == self.main) else {
            return wrong("the checkout has no main line");
        };
        if !self.made.as_mut().is_some_and(|made| made.stands(&commit)) {
            self.made = Some(Made::new(commit.clone(), &self.checkout, &self.stopped, self.made.as_ref(), |folder| {
                self.export(&commit, folder)
            }));
        }
        Ok(())
    }

    pub fn state(&mut self, root: &str) -> State {
        if !crate::files::responds(root) {
            return State::unknown("it does not answer".into());
        }
        let root = real(root);
        self.compared(&root).unwrap_or_else(|trouble| State::unknown(trouble.why()))
    }

    pub(crate) fn release(&mut self) -> Found<(Id, String, Vec<String>)> {
        self.renew()?;
        let Some(made) = &self.made else { return wrong("there is no release") };
        let paths = made.paths.as_ref().map_err(|why| Trouble::Other(why.clone()))?;
        Ok((made.commit.clone(), made.release(), paths.clone()))
    }

    /// The files of a release that was given, if it is still that of the main line and nobody touched it. Nothing is exported here.
    pub(crate) fn standing(&mut self, release: &str) -> Result<Vec<String>, &'static str> {
        let tips = tips(&self.checkout).map_err(|_| "release")?;
        let (_, commit) = tips.into_iter().find(|(name, _)| name == self.main).ok_or("release")?;
        let made = self.made.as_mut().ok_or("release")?;
        if made.commit != commit || made.release() != release {
            return Err("moved");
        }
        if made.stands(&commit) { made.paths.clone().map_err(|_| "release") } else { Err("release") }
    }

    pub(crate) fn checkout(&self) -> &str {
        &self.checkout
    }

    pub(crate) fn own(&mut self, root: &str) -> Found<bool> {
        if !self.mine.contains_key(root) {
            let mine = repository(root)?.is_some_and(|found| found.common == self.common);
            self.mine.insert(root.into(), mine);
        }
        Ok(self.mine[root])
    }

    pub(crate) fn readable(root: &str, paths: &[String]) -> Found<Option<(Value, u64)>> {
        let Some(record) = record(root)? else { return Ok(None) };
        let files = record.get("files").and_then(Value::dict).unwrap_or_default();
        let mut all: BTreeSet<&str> =
            files.iter().map(|(name, _)| name.as_str()).chain(paths.iter().map(String::as_str)).collect();
        all.extend([MANIFEST, INVENTORY]);
        let stamp = marks(root, &all)?;
        Ok(Some((record, stamp)))
    }

    fn compared(&mut self, root: &str) -> Found<State> {
        if self.own(root)? {
            return Ok(State::new("origin"));
        }
        if self.made.is_none() {
            self.renew()?;
        }
        let Some(made) = &self.made else { return wrong("there is no release") };
        let paths = made.paths.as_ref().map_err(|why| Trouble::Other(why.clone()))?;
        let Some((record, stamp)) = Self::readable(root, paths)? else {
            return Ok(State { commit: Some(made.commit.clone()), ..State::new("no record") });
        };
        let files = record.get("files").and_then(Value::dict).unwrap_or_default();
        let shallow = is_there(&join(&self.common, "shallow"));
        let key = (made.commit.clone(), stamp, shallow);
        if let Some((_, state)) = self.known.get(root).filter(|(before, _)| *before == key) {
            return Ok(state.clone());
        }
        let mut names = Names { behind: Vec::new(), changed: Vec::new(), unknown: Vec::new() };
        let release = made.release();
        let mut check = Vec::new();
        for (relative, action) in plan(root, &release, &self.checkout)? {
            let entry = files.iter().rev().find(|(name, _)| *name == relative).map(|(_, entry)| entry);
            let is_theirs = entry.and_then(|entry| entry.get("sha256")) == Some(&Value::Null);
            let list = match action {
                Action::Leave => continue,
                Action::Add => &mut names.behind,
                Action::Replace | Action::Remove => {
                    // One that was accepted is of the project.
                    if !is_theirs {
                        check.push(relative.clone());
                    }
                    &mut names.behind
                }
                Action::Conflict if is_theirs => &mut names.unknown,
                Action::Conflict => &mut names.changed,
            };
            list.push(clean(&relative));
        }
        let [behind, changed, unknown] = [&names.behind, &names.changed, &names.unknown].map(Vec::len);
        [&mut names.behind, &mut names.changed, &mut names.unknown].into_iter().for_each(|names| names.truncate(LISTED));
        let newer = self.history.ahead(&self.checkout, &made.commit, shallow, root, &release, &check)?;
        let state = State {
            newer,
            behind: Some(behind),
            changed: Some(changed),
            unknown: Some(unknown),
            files: Some(names),
            version: record.get("framework_version").and_then(Value::text).map(clean),
            commit: Some(made.commit.clone()),
            ..State::new(match newer {
                Some(true) => "ahead",
                None => "not known",
                Some(false) if behind > 0 => "behind",
                Some(false) if unknown > 0 => "not known",
                Some(false) => "current",
            })
        };
        self.known.insert(root.into(), (key, state.clone()));
        Ok(state)
    }
}

/// What is said of every project when the panel was not started from a checkout.
pub const NO_ORIGIN: &str = "{\"state\": \"not known\", \"why\": \"the panel was not started from a checkout of SMFF\"}";
