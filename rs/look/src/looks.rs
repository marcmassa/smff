//! What the page and the command ask of folders. A text that is no path is refused before anything starts. This process asks no disk.
use std::ffi::OsString;
use std::io::{self, Write};
use std::path::PathBuf;
use std::process::Command;
use std::sync::Mutex;

use base::digest::sha256;
use base::error::{Found, wrong};
use base::json::{Json, Value, parse_bytes};
use base::text::visible;

use crate::folder::failed;
use crate::hide::hidden;
use crate::place::{WHY, written};
use crate::search::Gathered;
use crate::told::{beside, here, told};
use crate::values::{dict, rows, said, text};
use crate::worker::words;
use crate::workers::{Kind, Workers, locked};

/// Folders that are kept to be added.
const SEEN: usize = 1000;

/// What was seen of a folder and has to be the same when it is added.
fn mark(one: &Value) -> String {
    let seen = ["folder", "place", "programs", "hooks", "why"].map(|name| one.get(name).cloned().unwrap_or(Value::Null));
    sha256(Value::List(seen.into()).to_json().as_bytes())
}

/// How this program starts itself again as `worker::work`, and which copy of SMFF it is of.
pub struct Program {
    pub exe: PathBuf,
    pub words: Vec<OsString>,
    pub smff: String,
}

impl Program {
    /// Without the settings of the person for Git, and out of every project.
    fn worker(&self, kind: Kind, named: &str) -> Command {
        let mut command = Command::new(&self.exe);
        command.env_clear().current_dir("/").args(&self.words).args(words(kind, named, &self.smff));
        for name in ["PATH", "HOME", "XDG_CONFIG_HOME", "TMPDIR"] {
            command.envs(std::env::var_os(name).map(|value| (name, value)));
        }
        command
    }
}

/// How a worker ended.
enum Ended {
    Answer(Value),
    /// Its error.
    Error(String),
    /// Without its answer.
    Broken,
    Slow,
}

pub struct Looks {
    pub workers: Workers,
    program: Program,
    /// The folders that can be added, with their marks.
    seen: Mutex<Vec<(String, String)>>,
}

impl Looks {
    pub fn new(program: Program) -> Self {
        Self { workers: Workers::default(), program, seen: Mutex::default() }
    }

    /// The status and the answer for the page: of `{folder}`, or of `{search}` for the projects inside one.
    pub fn answer(&self, asked: &Value) -> (u16, Value) {
        let (status, answer) = self.answered(asked);
        let mut seen = locked(&self.seen);
        for one in rows(&answer, "found").iter().chain([&answer]).filter(|one| said(one, "can").is_some()) {
            let Some(folder) = said(one, "folder") else { continue };
            seen.retain(|(other, _)| other != folder);
            seen.push((folder.into(), mark(one)));
        }
        let old = seen.len().saturating_sub(SEEN);
        seen.drain(..old);
        (status, answer)
    }

    /// The folders that the page can ask to add.
    pub fn looked(&self) -> Vec<String> {
        locked(&self.seen).iter().map(|(folder, _)| folder.clone()).collect()
    }

    /// It looks again at a folder to add: `done` when it is in the list, `gone` when it is not as the page saw it.
    pub fn check(&self, folder: &str) -> Found<Result<(), &'static str>> {
        let is_seen = |now: &Value| locked(&self.seen).contains(&(folder.into(), mark(now)));
        Ok(match self.ask(Kind::Folder, folder, |_, _| Ok(())) {
            Ok(Ended::Answer(now)) if said(&now, "is") == Some("listed") => Err("done"),
            Ok(Ended::Answer(now)) if said(&now, "can").is_some() && is_seen(&now) => Ok(()),
            Ok(Ended::Error(why)) => return wrong(why),
            _ => Err("gone"),
        })
    }

    fn answered(&self, asked: &Value) -> (u16, Value) {
        let refused = |why: &str| (409, dict([("why", text(why))]));
        let Some([(what, Value::Text(named))]) = asked.dict() else { return refused("request") };
        let Some(kind) = Kind::named(what) else { return refused("request") };
        let name = match written(named) {
            Ok(name) => name,
            Err(why) if kind == Kind::Search => return (200, Gathered::default().whole(Some(why), Some("silent"))),
            Err(why) => return (200, failed(None, None, why)),
        };
        let mut rows = Gathered::default();
        let ended = match self.ask(kind, named, |line, _| {
            rows.add(line);
            Ok(())
        }) {
            Ok(ended) => ended,
            Err(why) => return refused(why),
        };
        let why = match ended {
            Ended::Answer(answer) => return (200, answer),
            Ended::Error(why) => format!("[FAIL] panel: {why}"),
            Ended::Broken => "system".into(),
            Ended::Slow => "slow".into(),
        };
        if kind == Kind::Folder {
            return (200, failed(None, Some(&hidden(&name)), &why));
        }
        // What it had found is worth more than how it ended.
        let why = Some(why.as_str()).filter(|why| *why != "slow" && rows.seen.is_none());
        (200, rows.whole(why, Some("silent")))
    }

    /// `line` gets those that come before the answer, as they were said too. An error is one of the words of `Workers::run`.
    fn ask(&self, kind: Kind, named: &str, mut line: impl FnMut(Value, &[u8]) -> io::Result<()>) -> Result<Ended, &'static str> {
        let mut last = None;
        let done = self.workers.run(kind, self.program.worker(kind, named), kind.limit(), |said| {
            let value = parse_bytes(said).ok_or(io::ErrorKind::InvalidData)?;
            if kind == Kind::Search && value.get("end").is_none() && value.get("error").is_none() {
                return line(value, said);
            }
            last = Some(value);
            Ok(())
        });
        let ended = match done {
            Err("incomplete") => false,
            done => done?,
        };
        Ok(match last {
            Some(value) => match said(&value, "error") {
                Some(error) => Ended::Error(visible(error, false)),
                None => Ended::Answer(value),
            },
            None if ended => Ended::Broken,
            None => Ended::Slow,
        })
    }

    /// `--look` and `--find`, in lines of JSON or for a person, who can name a folder from where the terminal is. The exit code, or an
    /// error to print. The program registers its signals in `workers.closing()`.
    pub fn command(&self, named: &str, search: bool, json: bool, out: &mut dyn Write, beyond: &mut dyn Write) -> Found<u8> {
        let kind = if search { Kind::Search } else { Kind::Folder };
        let named = if !json && written(named) == Err("relative") { here(named)? } else { named.to_string() };
        let mut found = Gathered::default();
        let ended = self.ask(kind, &named, |line, said| {
            if json {
                out.write_all(said)?;
                out.flush()?;
            }
            found.add(line);
            Ok(())
        });
        if let Some(signal) = self.workers.signal() {
            return Ok(128 + signal);
        }
        let ended = ended.or_else(wrong)?;
        let (answer, why) = match ended {
            Ended::Answer(answer) => (answer, None),
            Ended::Error(why) => return wrong(why),
            Ended::Broken => return wrong("what looks at the folder ended without an answer"),
            Ended::Slow if search => {
                (found.whole(None, Some("silent")), Some("the search was stopped: what it had found is above"))
            }
            Ended::Slow => {
                let name = written(&named).unwrap_or_default();
                (failed(None, Some(&hidden(&name)), "slow"), Some("the folder does not answer"))
            }
        };
        if json {
            writeln!(out, "{}", answer.to_json())?;
            return Ok(u8::from(why.is_some() && !search));
        }
        if let Some((_, what)) = WHY.iter().find(|(word, _)| said(&answer, "why") == Some(word)) {
            return wrong(format!("{}: {what}", hidden(&visible(&named, false))));
        }
        let lines = match why {
            _ if search => rows(&answer, "found").iter().filter_map(|one| said(one, "shown")).map(String::from).collect(),
            None => told(&answer),
            Some(_) => Vec::new(),
        };
        for line in lines {
            writeln!(out, "{line}")?;
        }
        for line in beside(&answer) {
            writeln!(beyond, "{line}")?;
        }
        why.map_or(Ok(0), wrong)
    }
}

#[cfg(test)]
#[path = "../tests/unit/looks.rs"]
mod tests;
