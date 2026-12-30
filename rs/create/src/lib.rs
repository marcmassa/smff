//! `create`: a new project, from what a person says to one that is ready. Its contract is `create.md`.
//!
//! `place` says whether a folder serves, and `make` makes the project beside it and puts it there at once. What a project has is known
//! by its files (`files`, `look`, and `git` of the crate `look`), and what is left to write by its texts (`page`). `step` tells where it is, with the order
//! that comes next (`texts`). `change` signs the page, hands the project over and repairs it, and `finish` sets it up in a copy and puts
//! there what passed. Nothing of the project is run before it was looked at.
use std::io::{self, Write};
use std::os::unix::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::Mutex;

use base::error::{Found, Trouble, wrong};
use base::files::{is_folder, real};
use base::json::{Json, Value};
use base::text::{from_os, path, visible};
use kernel::inventory::INVENTORY;

mod change;
mod files;
mod finish;
mod look;
mod make;
mod page;
mod place;
mod step;
mod texts;
mod why;

use why::{Done, Stop};

const USAGE: &str = "usage: create --look=<folder>
       create --folder=<folder>  < what to build
       create --step=<folder>...
       create --step=<folder> --order
       create --agree=<folder> --digest=<digest> --by=<name>
       create --finish=<folder> --clis=<cli>[,<cli>]
       create --own=<folder>
       create --mend=<folder>";
/// The page is not the one that was read.
const CHANGED: u8 = 3;

fn text(said: impl Into<String>) -> Value {
    Value::Text(said.into())
}

/// One line of the answer, at once.
fn say(said: &str) -> Found<()> {
    static TURN: Mutex<()> = Mutex::new(());
    let _turn = TURN.lock();
    let mut out = io::stdout();
    out.write_all(said.as_bytes()).and_then(|()| out.flush()).map_err(Into::into)
}

fn complain(said: &str) {
    let _ = writeln!(io::stderr(), "{said}");
}

#[derive(Default)]
struct Asked<'a> {
    /// The option that says what to do.
    what: &'a str,
    folders: Vec<&'a str>,
    order: bool,
    digest: Option<&'a str>,
    by: Option<&'a str>,
    clis: Option<&'a str>,
    /// Each `--root`. The entry gives the first, the checkout of SMFF that serves the command. The panel adds its own project.
    roots: Vec<&'a str>,
}

impl<'a> Asked<'a> {
    /// None: that is not how it goes.
    fn read(args: &'a [String]) -> Option<Self> {
        let (mut asked, mut left) = (Self::default(), args.iter());
        while let Some(one) = left.next() {
            let (name, value) = one.split_once('=').map_or((one.as_str(), None), |(name, value)| (name, Some(value)));
            let mut value = || value.or_else(|| left.next().map(String::as_str).filter(|next| !next.starts_with('-')));
            match name {
                "--root" => asked.roots.push(value()?),
                "--digest" if asked.digest.is_none() => asked.digest = Some(value()?),
                "--by" if asked.by.is_none() => asked.by = Some(value()?),
                "--clis" if asked.clis.is_none() => asked.clis = Some(value()?),
                "--look" | "--folder" | "--step" | "--agree" | "--finish" | "--own" | "--mend" if asked.what.is_empty() => {
                    asked.what = name;
                    asked.folders.insert(0, value()?);
                }
                _ if one == "--order" && !asked.order => asked.order = true,
                _ if !one.starts_with('-') => asked.folders.push(one),
                _ => return None,
            }
        }
        let many = asked.what == "--step" && !asked.order;
        let agree = asked.what == "--agree";
        let good = asked.roots.len() < 3
            && (asked.folders.len() == 1 || many)
            && (asked.what == "--step" || !asked.order)
            && (asked.digest.is_some(), asked.by.is_some()) == (agree, agree)
            && asked.clis.is_some() == (asked.what == "--finish");
        (good && !asked.what.is_empty()).then_some(asked)
    }
}

/// The copy of SMFF that makes projects: one with its skeletons, and that was not installed.
fn source(root: &str) -> Done<PathBuf> {
    let found = path(&real(root));
    let is_there = kernel::look::seen(&found.join(".agents/skeletons"))?.is_some_and(|it| it.is_dir());
    if is_there && kernel::look::entry(&found.join(INVENTORY))?.is_none() { Ok(found) } else { Err(Stop::Refused("source")) }
}

/// This same command with a `PATH` of whole folders out of the projects, also through a link; None when it has it already. A process
/// cannot change its own, by which it finds Git. `listed`: also out of these, by their names, for their disks may not answer.
fn again(folders: &[&str], listed: &[String]) -> Found<Option<Command>> {
    let given = std::env::var_os("PATH").unwrap_or_default();
    let projects: Vec<PathBuf> = folders.iter().flat_map(|one| [path(one), path(&real(one))]).collect();
    let mut kept = Vec::new();
    for one in std::env::split_paths(&given).filter(|one| one.is_absolute()) {
        let names = [named(&one), real(&named(&one))].map(|name| path(&name.to_lowercase()));
        let mut within = listed.iter().any(|other| names.iter().any(|name| name.starts_with(path(&other.to_lowercase()))));
        for project in &projects {
            // One that cannot be looked at gives no program.
            within |= one.starts_with(project) || orders::copies::inside(&one, project).unwrap_or(true);
        }
        if !within {
            kept.push(one);
        }
    }
    let mut clean = std::env::join_paths(kept).map_err(|error| Trouble::Other(error.to_string()))?;
    if clean.is_empty() {
        clean = "/dev/null".into();
    }
    if clean == given {
        return Ok(None);
    }
    let mut command = Command::new(std::env::current_exe()?);
    command.args(std::env::args_os().skip(1)).env("PATH", clean);
    Ok(Some(command))
}

/// It is done: that nobody reads it is no failure.
fn done(root: &str, more: Option<(&str, Value)>) {
    let said = [("root", text(root))].into_iter().chain(more).map(|(name, value)| (name.into(), value));
    let _ = say(&(Value::Dict(said.collect()).to_json() + "\n"));
}

fn work(asked: &Asked) -> Done<()> {
    let folder = asked.folders[0];
    // Before anything of a project is read, and before this process leaves its folder. A list that cannot be used stops no creation.
    let is_new = matches!(asked.what, "--look" | "--folder");
    let listed = if is_new { ::look::list::listed().unwrap_or_default() } else { Vec::new() };
    if let Some(mut again) = again(&asked.folders, &listed)? {
        return Err(Trouble::from(again.exec()).into());
    }
    let smff = source(asked.roots.first().unwrap_or(&"."))?;
    let started = asked.roots.last().map(|one| real(one));
    let folders: Vec<String> = asked.folders.iter().map(|one| real(one)).collect();
    std::env::set_current_dir("/").map_err(Trouble::from)?; // where nobody has put a file for a command
    match asked.what {
        "--look" => say(&(place::asked(folder)?.to_json() + "\n"))?,
        "--folder" => {
            let root = make::make(&smff, folder, started.as_deref())?;
            done(&root, None);
        }
        "--agree" => {
            change::agree(&smff, &folders[0], asked.digest.unwrap_or_default(), asked.by.unwrap_or_default())?;
            done(&folders[0], None);
        }
        "--finish" => {
            finish::finish(&smff, &folders[0], asked.clis.unwrap_or_default())?;
            done(&folders[0], Some(("step", text("done"))));
        }
        "--own" => {
            let own = change::own(&smff, &folders[0])?;
            done(&folders[0], Some(("own", text(own))));
        }
        "--mend" => {
            let mended = change::mend(&smff, &folders[0])?;
            done(&folders[0], Some(("mended", Value::List(mended.into_iter().map(Value::Text).collect()))));
        }
        _ if asked.order => say(&step::order(&smff, &folders[0])?)?,
        _ => step::steps(&smff, &folders)?,
    }
    Ok(())
}

fn create(args: &[String]) -> u8 {
    let Some(asked) = Asked::read(args) else {
        complain(USAGE);
        return 2;
    };
    match work(&asked) {
        Ok(()) => 0,
        Err(Stop::Refused(word)) => {
            complain(&format!("create: {word}: {}", why::of(word)));
            if word == "changed" { CHANGED } else { 2 }
        }
        Err(Stop::Failed(Trouble::Stopped(_))) => 130,
        Err(Stop::Failed(error)) => {
            complain(&format!("create: {}", visible(&error.to_string(), true)));
            1
        }
    }
}

/// The exit code of a command of this crate; None for one that it does not have. `running` is the digest of the source of this
/// program. Only the build for tests calls it.
pub fn serve(command: &str, args: &[String], _running: Option<&str>) -> Option<Found<u8>> {
    (command == "create").then(|| Ok(create(args)))
}

/// A file or a folder as a text.
fn named(place: &Path) -> String {
    from_os(place.as_os_str())
}

fn folder(place: &str) -> Found<()> {
    if is_folder(place)? { Ok(()) } else { wrong(format!("{place} is not a folder")) }
}
