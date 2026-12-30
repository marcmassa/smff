//! Evidence required before consulting or changing a kept result.
use std::collections::BTreeSet;
use std::path::{Path, PathBuf};

use base::digest::sha256;
use base::error::{Found, wrong};
use base::files::LIST;
use base::json::{Value, parse_bytes};
use base::text::{from_os, from_system, path, quoted};

use crate::git_run::failed;
use crate::git_state::{self, Env};
use crate::inventory::{self, INVENTORY};
use crate::look;
use crate::python::named;
use crate::safe_fs::{self, Name, resolved};

/// A Python record with no kind inherits the kind of its commit. If Git ignores the whole
/// installation there, that means Installation. An unknown kind cannot justify reuse.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Kind {
    Commit,
    Installation,
}

/// The project owns the records, even when a separate start supplied the candidate's program.
/// Readers take their project from this value so a successful check cannot authorize a different root.
#[derive(Clone, Debug)]
pub struct Judge {
    root: PathBuf,
    home: PathBuf,
    program: String,
    kind: Kind,
}

impl Judge {
    pub fn root(&self) -> &Path {
        &self.root
    }

    /// The project whose installation judges, which can be another worktree. A later look at the evidence asks there.
    pub fn home(&self) -> &Path {
        &self.home
    }

    pub fn program(&self) -> &str {
        &self.program
    }

    pub fn kind(&self) -> Kind {
        self.kind
    }

    /// The same evidence for another worktree, which can have no `source` or that of its branch: the installation of `root` judges
    /// there. Refuse one that is gone, that the repository does not list, or with a cut update. Its root is where a link leads.
    pub fn for_worktree(&self, worktree: &Path) -> Found<Judge> {
        let (here, there) = (resolved(&self.root)?, resolved(worktree)?);
        let refused = |why: &str| wrong(format!("{} is no worktree of {}: {why}", named(worktree), named(&self.root)));
        if !look::seen(&there)?.is_some_and(|found| found.is_dir()) {
            return refused("it is no folder");
        }
        whole(&there)?;
        if here != there {
            // The project can be a folder of its repository, and one that lost its .git be inside of the main one.
            let ([top, common, _], [other, its, own]) = (git_state::places(&here)?, git_state::places(&there)?);
            let part = here.strip_prefix(&top).ok();
            if its != common || part != there.strip_prefix(&other).ok() {
                return refused("it is of another repository, or another folder of this one");
            }
            // One that lies has a .git of its own.
            if part.is_none() || !git_state::kept(&other, &common, &own)? {
                return refused("its repository does not keep it");
            }
        }
        Ok(Judge { root: there, home: self.home.clone(), program: self.program.clone(), kind: self.kind })
    }
}

/// Refuse a cut update or a missing, unknown or mismatched source digest before doing any work.
/// The diagnostic must identify the project and the program it needs, with the recovery command.
pub fn of(root: &Path, running: &str) -> Found<Judge> {
    whole(root)?;
    let start = Start::of(root)?;
    if !start.checkout {
        inventory::load(root, root)?;
    }
    // A build without its source has an empty one.
    if running != start.source {
        return start.refuse(root, &format!("this one is {}", quoted(running)));
    }
    Ok(Judge { root: root.into(), home: root.into(), kind: start.kind(root)?, program: start.source })
}

/// Bind the records of project to the program named by the candidate's isolated start directory.
/// answered is the complete stdout of a successful program --version there. Refuse an incomplete
/// start, a cut update or anything except its exact version line, even if the caller's digest matches.
/// It does not look at the program that runs: only `factory` calls it.
pub fn of_candidate(project: &Path, start: &Path, answered: &[u8], kind: Kind) -> Found<Judge> {
    whole(project)?;
    whole(start)?;
    let found = Start::of(start)?;
    found.complete(start)?;
    if answered != format!("smff {}\n", found.source).as_bytes() {
        return found.refuse(start, "another one answered, or none");
    }
    if kind == Kind::Installation {
        let own = Start::of(project)?;
        if own.kind(project)? != kind {
            return wrong(format!("Git does not ignore all of SMFF in {}, so its installation judges no commit", named(project)));
        }
        if own.source != found.source {
            return own.refuse(project, &format!("the start has {}", found.source));
        }
    }
    Ok(Judge { root: project.into(), home: project.into(), program: found.source, kind })
}

const SOURCE: &str = ".agents/program/source";
const CHECKOUT: &str = "rs/smff/Cargo.toml";
/// What starts the program, with the inventory and each `.sh` of `.agents/lib/` that it names.
const STARTS: [&str; 4] = ["check.sh", ".agents/bootstrap.sh", ".agents/program/run.sh", SOURCE];

/// Refuses an update that was cut, or that nobody can know about. `update` writes its journal before the first change, so
/// a folder without one changed nothing. One that was undone gets another name. The gates ask it, and so does what renders.
pub fn whole(root: &Path) -> Found<()> {
    // Only .harness may be a link, as for all that use it.
    let harness = resolved(&root.join(".harness"))?;
    if look::entry(&harness)?.is_none() {
        return Ok(());
    }
    for (folder, kind) in safe_fs::list(&harness, &Name::new("backups")?)? {
        let undone = folder.rsplit_once(".restored-").is_some_and(|(_, number)| number.parse::<u64>().is_ok());
        if undone || kind == safe_fs::Kind::File {
            continue;
        }
        let journal = safe_fs::read(&harness, &Name::new(&format!("backups/{folder}/journal.json"))?, Some(LIST));
        let why = match journal.map(|said| said.map(|said| parse_bytes(&said))) {
            Ok(None) => continue,
            Ok(Some(journal)) => match journal.as_ref().and_then(|journal| journal.get("state")?.text()) {
                Some("complete" | "restored") => continue,
                Some("started") => "was cut and not finished".into(),
                _ => "may be half done: its journal has no state that an update writes".into(),
            },
            Err(why) => format!("may be half done: its journal cannot be used ({why})"),
        };
        let project = base::text::shown(&from_os(root.as_os_str())).unwrap_or_else(|| "<project>".into());
        return wrong(format!(
            "{}: the update {} {why}. In your SMFF checkout: ./.agents/bootstrap.sh update-restore {project}",
            named(root),
            quoted(&folder)
        ));
    }
    Ok(())
}

struct Start {
    source: String,
    uncommitted: bool,
    /// Of SMFF, which has the crate `smff` and no inventory.
    checkout: bool,
    inventory: Option<Value>,
}

impl Start {
    fn of(root: &Path) -> Found<Self> {
        let inventory = inventory::json(root, INVENTORY)?;
        let checkout = inventory.is_none() && look::seen(&root.join(CHECKOUT))?.is_some();
        let how = if checkout { "Build it: ./rs/build.sh" } else { "In your SMFF checkout, look at it with update-plan" };
        let refused = |why: &str| wrong(format!("{SOURCE} of {} {why}. {how}", named(root)));
        let Some(said) = look::read(&root.join(SOURCE), 4096)? else {
            return refused("is missing, and it says which program is needed");
        };
        let text = from_system(&said);
        let mut lines = text.split('\n');
        let source = lines.next().unwrap_or_default();
        if source.len() != 64 || !source.bytes().all(|byte| matches!(byte, b'0'..=b'9' | b'a'..=b'f')) {
            return refused("has no source digest");
        }
        // As the launcher: one that an update left as a conflict, or that somebody edited, is not what the project asks for.
        let installed = inventory.as_ref().and_then(|record| record.get("files")?.get(SOURCE)?.get("sha256")?.text());
        if !checkout && installed != Some(&sha256(&said)) {
            return refused("is not the one that SMFF installed");
        }
        let uncommitted = lines.next().is_some_and(|line| !line.trim().is_empty());
        Ok(Self { source: source.into(), uncommitted, checkout, inventory })
    }

    fn refuse<T>(&self, root: &Path, why: &str) -> Found<T> {
        let (needs, root) = (&self.source, named(root));
        let order = match (self.checkout, self.uncommitted) {
            (true, _) => "Build it: ./rs/build.sh".into(),
            (_, true) => format!(
                "Only the checkout that installed it can build it: ./rs/build.sh; after its commit, ./rs/build.sh {needs}"
            ),
            _ => format!("Use ./.agents/bootstrap.sh. If the program is not here, in your SMFF checkout: ./rs/build.sh {needs}"),
        };
        wrong(format!("{root} needs the program {needs}, and {why}. {order}"))
    }

    fn names(&self) -> Vec<&str> {
        let Some(record) = &self.inventory else { return STARTS.into() };
        let files = record.get("files").and_then(Value::dict).unwrap_or_default().iter().map(|(name, _)| name.as_str());
        let scripts = files.filter(|name| name.starts_with(".agents/lib/") && name.ends_with(".sh"));
        STARTS.into_iter().chain([INVENTORY]).chain(scripts).collect()
    }

    fn complete(&self, root: &Path) -> Found<()> {
        if !self.checkout && look::seen(&root.join(CHECKOUT))?.is_some() {
            return wrong(format!("{} has the start of a project and that of SMFF", named(root)));
        }
        let own: &[&str] = if self.checkout { &["rs/build.sh", "rs/source.sh", "rs/inputs"] } else { &[] };
        for file in self.names().into_iter().chain(own.iter().copied()) {
            if !look::entry(&root.join(path(file)))?.is_some_and(|found| found.is_file()) {
                return wrong(format!("{} has only a part of the start: {} is no file", named(root), quoted(file)));
            }
        }
        Ok(())
    }

    /// Installation: Git follows nothing of what starts the program, and ignores all that is here.
    fn kind(&self, root: &Path) -> Found<Kind> {
        if git_state::outside(root)? {
            return Ok(Kind::Commit);
        }
        let mut here = BTreeSet::new();
        for file in self.names() {
            here.extend(first_link(root, file)?);
        }
        let list = |more: &[&str], names: &[&str]| -> Found<BTreeSet<String>> {
            let ended = git_state::git_list(Env::All, root, &[&["ls-files", "-z"], more, &["--"], names].concat(), None)?;
            if !ended.well() {
                return failed(&format!("Git cannot say if it ignores SMFF in {}", named(root)), &ended);
            }
            Ok(ended.text().split('\0').filter(|name| !name.is_empty()).map(String::from).collect())
        };
        let names: Vec<_> = here.iter().map(String::as_str).collect();
        let ignored =
            list(&[], &self.names())?.is_empty() && list(&["--others", "--ignored", "--exclude-standard"], &names)? == here;
        Ok(if ignored { Kind::Installation } else { Kind::Commit })
    }
}

/// A file, or the first folder above it that is a link: Git sees nothing beyond one. None when it is not there.
fn first_link(root: &Path, file: &str) -> Found<Option<String>> {
    for (at, _) in file.match_indices('/').chain([(file.len(), "")]) {
        match look::entry(&root.join(path(&file[..at])))? {
            None => return Ok(None),
            Some(found) if found.is_symlink() => return Ok(Some(file[..at].into())),
            Some(_) => (),
        }
    }
    Ok(Some(file.into()))
}
