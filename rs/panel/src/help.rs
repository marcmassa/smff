//! The agent CLIs of this computer, out of every project, and what each one can do. The page waits at most three seconds: a slow help
//! is read behind it.
use std::collections::{BTreeSet, HashMap};
use std::io::Read;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Condvar, Mutex};
use std::time::{Duration, Instant};

use orders::cli::Cli;
use orders::program::{Print, Programs};
use orders::record::May;

use crate::bridge::Excluded;
use crate::json::Value;
use crate::sync::locked;
use crate::text::{from_os, visible};
use crate::values::dict;

const CLIS: [Cli; 2] = [Cli::Claude, Cli::Codex];
/// Before one that did not answer is asked again: a computer with much work is no reason to leave it out for ever.
const PAUSE: Duration = Duration::from_secs(60);

/// The program that `env` looks for to run a script. An error for one that cannot be known, or that is in a project.
fn runtime(program: &Path, excluded: &Excluded) -> Result<Option<String>, ()> {
    let mut head = Vec::new();
    std::fs::File::open(program).and_then(|file| file.take(4096).read_to_end(&mut head)).map_err(drop)?;
    let Some(said) = head.strip_prefix(b"#!") else { return Ok(None) };
    let line = said.split(|byte| *byte == b'\n').next().filter(|line| line.len() < 4000).ok_or(())?;
    let line = std::str::from_utf8(line).map_err(drop)?;
    let mut words = line.split_whitespace();
    let is_safe =
        |place: &str| place.starts_with('/') && Path::new(place).canonicalize().is_ok_and(|real| !excluded.contains(&real));
    let first = words.next().filter(|first| is_safe(first)).ok_or(())?;
    if !Path::new(first).canonicalize().map_err(drop)?.ends_with("env") {
        return Ok(None);
    }
    let name = words.find(|word| !["-S", "--split-string", "--"].contains(word)).ok_or(())?;
    if name.starts_with('-') || name.contains(['=', '$', '\'', '"', '\\']) || name.contains('/') && !is_safe(name) {
        return Err(());
    }
    Ok(Some(name.to_string()).filter(|name| !name.contains('/')))
}

/// Where a CLI is, with the programs of a `PATH` that has none of a project. Without it, the folder that was left out for it.
pub fn find(cli: Cli, excluded: &Excluded) -> Result<(Programs, PathBuf), Option<String>> {
    let lost = |name: &str| {
        let all = std::env::var_os("PATH").unwrap_or_default();
        let mut all = std::env::split_paths(&all).filter(|folder| folder.is_absolute());
        let folder = all.find(|folder| folder.join(name).is_file())?;
        let real = folder.join(name).canonicalize().ok()?;
        excluded.contains(&real).then(|| visible(crate::text::cut(&from_os(folder.as_os_str()), 500), false))
    };
    let among = |more: &[&str]| {
        let programs = Programs::among(excluded.folders(), excluded.paths(more)).map_err(|_| None::<String>)?;
        let path = programs.found(cli.as_str()).ok().flatten().ok_or_else(|| lost(cli.as_str()))?;
        Ok::<_, Option<String>>((programs, path))
    };
    let (programs, path) = among(&[])?;
    let Some(name) = runtime(&path, excluded).map_err(|()| None)? else { return Ok((programs, path)) };
    let (programs, again) = among(&[&name])?;
    match programs.found(&name) {
        Ok(Some(_)) if again == path => Ok((programs, path)),
        _ => Err(lost(&name)),
    }
}

/// Which permissions it can be given, by its help, and what that does not have.
fn row(cli: Cli, why: Option<&str>, said: &str) -> Value {
    let all = [("read", May::Read, false), ("write", May::Write, false), ("new", May::Write, true)];
    let (mut may, mut lacks) = (Vec::new(), BTreeSet::new());
    for (name, given, new) in all {
        let lost = cli.lacks(cli.row(given, new), said);
        if lost.is_empty() {
            may.push(name);
        }
        lacks.extend(lost);
    }
    let old = || if said.is_empty() { Some("silent") } else { may.is_empty().then_some("old") };
    dict!("why" => why.or_else(old), "may" => may, "lacks" => lacks.into_iter().collect::<Vec<_>>(), "talk" => talk::lacks(cli, said))
}

struct Known {
    print: Option<Print>,
    said: Value,
    silent: Option<Instant>,
}

impl Known {
    fn holds(&self, print: &Option<Print>, now: Instant) -> bool {
        print.is_some() && self.print == *print && self.silent.is_none_or(|since| now.duration_since(since) < PAUSE)
    }
}

#[derive(Default)]
struct Looking {
    busy: bool,
    closed: bool,
    known: HashMap<&'static str, Known>,
}

#[derive(Default)]
pub struct Help {
    state: Mutex<Looking>,
    done: Condvar,
}

impl Help {
    fn look(&self, excluded: &Excluded) {
        for cli in CLIS {
            let found = find(cli, excluded);
            let print = found.as_ref().ok().and_then(|(_, path)| Print::of(path).ok());
            if locked(&self.state).known.get(cli.as_str()).is_some_and(|known| known.holds(&print, Instant::now())) {
                continue;
            }
            let (said, silent) = match &found {
                Ok((programs, path)) => {
                    let help = programs.help(path, cli.help(), &|| locked(&self.state).closed).unwrap_or_default();
                    (row(cli, None, &help), help.is_empty().then(Instant::now))
                }
                Err(_) => (row(cli, Some("absent"), ""), None),
            };
            locked(&self.state).known.insert(cli.as_str(), Known { print, said, silent });
        }
    }

    /// Ends the help that is read. What a dead disk holds is not waited for.
    pub fn stop(&self) {
        let mut state = locked(&self.state);
        state.closed = true;
        drop(self.done.wait_timeout_while(state, Duration::from_secs(5), |state| state.busy));
    }

    pub fn known(self: &Arc<Self>, excluded: Excluded) -> Value {
        let mut state = locked(&self.state);
        if !state.busy && !state.closed {
            let own = Arc::clone(self);
            let work = move || {
                let _ = crate::sync::guarded(|| own.look(&excluded));
                locked(&own.state).busy = false;
                own.done.notify_all();
            };
            state.busy = std::thread::Builder::new().name("cli-help".into()).spawn(work).is_ok();
        }
        let (state, _) =
            self.done.wait_timeout_while(state, Duration::from_secs(3), |s| s.busy).unwrap_or_else(|e| e.into_inner());
        let reading = || dict!("why" => "reading", "may" => Vec::<Value>::new(), "lacks" => Vec::<Value>::new());
        let one =
            |cli: Cli| (cli.as_str().into(), state.known.get(cli.as_str()).map_or_else(reading, |known| known.said.clone()));
        Value::Dict(CLIS.map(one).into())
    }
}

#[cfg(test)]
#[path = "../tests/unit/help.rs"]
mod tests;
