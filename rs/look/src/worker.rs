//! The process that touches the folder. `looks` starts it, and it says lines of JSON. It ends with who started it, and at its limit.
use std::ffi::OsString;
use std::io::Write;
use std::os::unix::process::CommandExt;
use std::path::PathBuf;
use std::process::Command;
use std::sync::Arc;
use std::time::{Duration, Instant};

use base::error::{Found, Trouble, wrong};
use base::files::real;
use base::json::{Json, Value};
use base::text::{from_os, path};
use rustix::fs::{Access, access};
use rustix::process::{Pid, Signal, getpgrp, getpid, getppid, kill_process_group};

use crate::folder::look;
use crate::hide::{self, hidden};
use crate::place::{is_project, place, up};
use crate::search::{MOST, search};
use crate::values::{dict, text};
use crate::workers::Kind;

/// More than its limit, for when who started it does not kill it.
const MORE: Duration = Duration::from_secs(1);

/// What `looks` asks: the kind, the folder, the copy of SMFF, who started it, and whether its `PATH` is clean.
pub(crate) fn words(kind: Kind, named: &str, smff: &str) -> [OsString; 4] {
    let kind = if kind == Kind::Search { "search" } else { "folder" };
    [kind.into(), path(named).into(), path(smff).into(), std::process::id().to_string().into()]
}

/// The program gives to it the words after its hidden name, and ends with its code.
pub fn work(args: &[String]) -> u8 {
    match begin(args) {
        Ok(()) => 0,
        Err(error) => {
            say(&dict([("error", text(hidden(&error.why())))]));
            1
        }
    }
}

fn begin(args: &[String]) -> Found<()> {
    let [kind, named, smff, parent, clean @ ..] = args else { return wrong("what to look at is missing") };
    let Some(kind) = Kind::named(kind) else { return wrong("what to look at is not known") };
    let parent = parent.parse().ok().and_then(Pid::from_raw).ok_or_else(|| Trouble::Other("who asks is not known".into()))?;
    std::thread::spawn(move || watch(parent, Instant::now() + kind.limit() + MORE));
    if clean.is_empty() {
        let within = if kind == Kind::Folder { place(named).ok() } else { None };
        let error = Command::new(std::env::current_exe()?)
            .args(std::env::args_os().skip(1))
            .arg("clean")
            .env("PATH", git_path(within.as_deref()))
            .exec();
        return Err(error.into());
    }
    let answer = match kind {
        Kind::Search => search(named, smff, &MOST, Arc::new(|line: &Value| say(&hide::clean(line.clone()))))?,
        _ => look(named, smff)?,
    };
    say(&hide::clean(answer));
    Ok(())
}

fn watch(parent: Pid, until: Instant) {
    while getppid() == Some(parent) && Instant::now() < until {
        std::thread::sleep(Duration::from_millis(100));
    }
    stop()
}

/// It ends with all that it started.
fn stop() -> ! {
    if getpgrp() == getpid() {
        let _ = kill_process_group(getpgrp(), Signal::KILL);
    }
    std::process::exit(1)
}

/// A whole line at once: two threads say them. Without who hears, there is nothing to do.
fn say(line: &Value) {
    let said = line.to_json() + "\n";
    let mut out = std::io::stdout().lock();
    if out.write_all(said.as_bytes()).and_then(|()| out.flush()).is_err() {
        stop();
    }
}

/// The first folder of `PATH` whose `git` is of no project: neither in the folder that is looked at nor in one with SMFF.
fn git_path(looked: Option<&str>) -> PathBuf {
    let is_of_project = |place: &str| up(place).any(|one| Some(one) == looked || is_project(one).unwrap_or(true));
    // Where it is named and where its links lead, by the folder that has it.
    let is_free = |folder: &PathBuf| {
        let git = folder.join("git");
        let folder = from_os(folder.as_os_str());
        let target = real(&from_os(git.as_os_str()));
        folder.starts_with('/')
            && git.is_file()
            && access(&git, Access::EXEC_OK).is_ok()
            && ![&folder, &real(&folder)].into_iter().any(|one| is_of_project(one))
            && !up(&target).nth(1).is_some_and(is_of_project)
    };
    let given = std::env::var_os("PATH").unwrap_or_default();
    std::env::split_paths(&given).find(is_free).unwrap_or_else(|| "/dev/null".into())
}
