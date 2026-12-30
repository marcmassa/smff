//! `--finish`: the project is set up and checked in a copy with a clean Git, and only what passed goes to the project, each file only
//! if it is still what was seen. The record says before what each one will be, so a cut is ended by the same command.
use std::collections::BTreeSet;
use std::io::Read;
use std::os::fd::AsFd;
use std::path::Path;
use std::process::{Command, Stdio};
use std::thread::{self, sleep};
use std::time::Duration;

use base::error::{Found, Trouble, wrong};
use base::json::Value;
use base::text::{path, visible};
use kernel::pending::BRIEF;
use kernel::python::os_error;
use kernel::safe_fs::{self, Name};
use orders::turn::Turn;
use rustix::io::{FdFlags, fcntl_setfd};
use rustix::process::{Pid, Signal, kill_process};
use update::signals::Signals;

use crate::change::{Again, alone, remove, set};
use crate::files;
use crate::look::{GOES, NOTED, REST, Seen};
use crate::step::{Told, is, told};
use crate::text;
use crate::why::{Done, Stop};

const READY: &str = ".git/smff/ready";
/// Of a check that is running, and would be taken for that of the copy.
const OF_CHECKS: [&str; 4] = ["HARNESS_CHECK_SESSION", "HARNESS_CHECK_WAITED", "HARNESS_CHECK_LOG", "HARNESS_CHECK_LOG_DIR"];

/// The files of a list of the record; None for one that goes.
fn marks(record: &Value, group: &str) -> Seen {
    let all = record.get(group).and_then(Value::dict).unwrap_or_default();
    all.iter().map(|(name, mark)| (name.clone(), mark.text().map(str::to_owned))).collect()
}

fn mark_of<'a>(all: &'a Seen, name: &str) -> Option<&'a str> {
    all.get(name).and_then(Option::as_deref)
}

fn is_document(name: &str) -> bool {
    name == BRIEF || REST.contains(&name) || NOTED.contains(&name)
}

fn read(from: Option<impl Read>) -> std::io::Result<Vec<u8>> {
    let mut said = Vec::new();
    from.map_or(Ok(0), |mut from| from.read_to_end(&mut said)).map(|_| said)
}

struct Work<'a> {
    smff: &'a Path,
    root: &'a str,
    ready: String,
    turn: &'a Turn,
    signals: &'a Signals,
}

impl Work<'_> {
    /// Runs a command of this same program on the copy, and gives nothing: when it fails, what it said is why. It has the turn, so one
    /// that goes on alone keeps the folder taken.
    fn run(&self, words: &[&str]) -> Found<()> {
        let held = self.turn.as_fd().try_clone_to_owned()?;
        fcntl_setfd(&held, FdFlags::empty()).map_err(std::io::Error::from)?;
        let mut command = Command::new(std::env::current_exe()?);
        command.args([words[0], "--root", &self.ready]).args(&words[1..]).current_dir("/");
        for (name, _) in std::env::vars_os() {
            if name.to_str().is_some_and(|name| name.starts_with("GIT_") || OF_CHECKS.contains(&name)) {
                command.env_remove(name);
            }
        }
        let mut child = command.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped()).spawn()?;
        drop(held);
        let (out, errors) = (child.stdout.take(), child.stderr.take());
        let (ended, said) = thread::scope(|scope| -> Found<_> {
            let out = scope.spawn(|| read(out));
            let errors = scope.spawn(|| read(errors));
            let mut told = false;
            let ended = loop {
                if let Some(ended) = child.try_wait()? {
                    break ended;
                }
                if !told && self.signals.proceed().is_err() {
                    let _ = kill_process(Pid::from_child(&child), Signal::TERM); // it stops what it started
                    told = true;
                }
                sleep(Duration::from_millis(20));
            };
            let mut said = Vec::new();
            for one in [out, errors] {
                said.extend(one.join().map_err(|_| Trouble::Other("what a command said was lost".into()))??);
            }
            Ok((ended, said))
        })?;
        self.signals.proceed()?;
        if ended.success() {
            return Ok(());
        }
        let said = String::from_utf8_lossy(&said);
        let said = visible(said.trim(), true);
        wrong(if said.is_empty() { format!("{} ended with {ended}", words[0]) } else { said })
    }

    /// Why something is not what was looked at: something that nobody expects, or a change.
    fn changed(&self) -> Stop {
        match told(self.smff, self.root) {
            Ok(told) if told.said.get("strange").is_true() => Stop::Refused("strange"),
            Ok(_) => Stop::Refused("moved"),
            Err(error) => error.into(),
        }
    }

    /// Refuses when the project has another thing than this.
    fn same(&self, there: &Seen) -> Done<()> {
        let Told { said, seen, .. } = told(self.smff, self.root)?;
        if said.get("strange").is_true() {
            return Err(Stop::Refused("strange"));
        }
        let known =
            |all: &Seen| all.iter().filter(|(_, mark)| mark.is_some()).map(|(n, m)| (n.clone(), m.clone())).collect::<Seen>();
        if known(&seen) == known(there) { Ok(()) } else { Err(Stop::Refused("moved")) }
    }

    /// Copies a file of the project, which has to be the one that was looked at.
    fn copy(&self, name: &str, mark: &str) -> Done<()> {
        match files::get(self.root, name) {
            Some(found) if files::mark(&found) == mark => Ok(files::put(self.root, &format!("{READY}/{name}"), &found)?),
            _ => Err(self.changed()),
        }
    }

    /// Takes away each folder of Git of the copy, by whatever capitals, and makes a clean one: no setting nor hook acts there.
    fn clean_git(&self) -> Found<()> {
        let mut left = vec![path(&self.ready)];
        while let Some(here) = left.pop() {
            for one in here.read_dir().map_err(|error| os_error(&error, &here))? {
                let one = one?;
                if one.file_name().eq_ignore_ascii_case(".git") {
                    remove(&crate::named(&one.path()))?;
                } else if one.file_type()?.is_dir() {
                    left.push(one.path());
                }
            }
        }
        let begun = kernel::git_state::git(&path(&self.ready), &["init", "-q", "--template="], Some(b""))?;
        if begun.well() { Ok(()) } else { wrong(format!("git init failed in {READY}")) }
    }

    /// Sets up a copy and checks it. The record gets `checked`, the documents of the person there, and `will`, what each other file
    /// will be. Nothing of the project changes.
    fn set_up(&self, record: &mut Value, seen: &Seen, clis: &str) -> Done<()> {
        let (known, will) = (marks(record, "files"), marks(record, "will"));
        let begun = record.get("will").is_some();
        let mut end = known.clone();
        end.extend(will);
        let mine: Seen = seen
            .iter()
            .filter(|(name, mark)| mark.is_some() && ![known.get(*name), end.get(*name)].contains(&Some(*mark)))
            .map(|(name, mark)| (name.clone(), mark.clone()))
            .collect();
        if kernel::look::entry(&path(&self.ready))?.is_some_and(|found| !found.is_dir()) {
            return Err(Stop::Refused("lost")); // all that follows would be done where it leads
        }
        let mut fresh: Vec<&String> = seen.iter().filter(|(_, mark)| mark.is_some()).map(|(name, _)| name).collect();
        if begun {
            let made = files::marks(&self.ready);
            if end.iter().any(|(name, mark)| !is_document(name) && mark_of(&made, name) != mark.as_deref()) {
                return Err(Stop::Refused("lost"));
            }
            if mine == marks(record, "checked") {
                return Ok(());
            }
            // A repeat that failed can have left other documents there. `init` writes one, so those of SMFF stay.
            fresh.retain(|name| mine.contains_key(*name) || mark_of(&made, name) != mark_of(&end, name));
            for name in made.keys().filter(|name| !end.contains_key(*name)) {
                safe_fs::remove(&path(self.root), &Name::new(&format!("{READY}/{name}"))?)?;
            }
        } else {
            remove(&self.ready)?;
            fresh.retain(|name| *name != GOES);
        }
        for name in fresh {
            self.signals.proceed()?;
            self.copy(name, mark_of(seen, name).unwrap_or_default())?;
        }
        remove(&format!("{}/.harness/check-cache.json", self.ready))?;
        self.clean_git()?;
        if !begun {
            self.run(&["init", "--apply", "--clis", clis])?;
            render::door::conventions(&path(&self.ready))?;
        }
        for (name, mark) in &mine {
            // `init` can have changed one.
            if files::get(&self.ready, name).map(|found| files::mark(&found)) != *mark {
                self.copy(name, mark.as_deref().unwrap_or_default())?;
            }
        }
        self.run(&["check", "--quiet"])?;
        self.run(&["init", "--pending"])?;
        self.same(seen)?;
        let made = files::marks(&self.ready);
        // The roles are renamed, and the examples of hooks that no list has go.
        let goes = |name: &str| {
            name == GOES || name.starts_with(".agents/subagents/") || name.starts_with("hooks/on-") && name.ends_with(".sh")
        };
        let lost = known.keys().find(|name| !made.contains_key(*name) && !goes(name));
        let other = mine.iter().find(|(name, mark)| made.get(*name) != Some(*mark)).map(|(name, _)| name);
        let unknown = made.iter().find(|(_, mark)| mark.is_none()).map(|(name, _)| name);
        if let Some(name) = lost.or(other).or(unknown) {
            let why = "the setting up took out a file of SMFF, or changed a document";
            return Err(Trouble::Other(format!("{why}: {}", visible(name, false))).into());
        }
        let names: BTreeSet<&String> = known.keys().chain(made.keys()).filter(|name| !mine.contains_key(*name)).collect();
        let value = |mark: Option<&str>| mark.map_or(Value::Null, text);
        let will = names.into_iter().filter(|name| mark_of(&made, name) != mark_of(&known, name));
        let will = will.map(|name| (name.clone(), value(mark_of(&made, name)))).collect();
        set(record, "clis", text(clis));
        set(record, "checked", Value::Dict(mine.iter().map(|(name, mark)| (name.clone(), value(mark.as_deref()))).collect()));
        set(record, "will", Value::Dict(will));
        self.signals.proceed()?;
        Ok(files::save(self.root, record)?)
    }

    /// Puts in the project what the copy has. What is there already is skipped, and what is another is not written over.
    fn put(&self, record: &Value, seen: &Seen) -> Done<()> {
        for (name, mark) in marks(record, "will") {
            self.signals.proceed()?;
            let now = mark_of(seen, &name);
            if now == mark.as_deref() {
                continue;
            }
            let there = files::get(&self.ready, &name);
            let is = |found: Option<&files::Content>| found.map(files::mark);
            if is(files::get(self.root, &name).as_ref()).as_deref() != now || is(there.as_ref()) != mark {
                return Err(Stop::Refused("moved"));
            }
            if now.is_none() && kernel::look::entry(&path(self.root).join(path(&name)))?.is_some() {
                return Err(Trouble::Other(format!("{name}: take out what is in its place, and set it up again")).into());
            }
            match there {
                Some(there) => files::put(self.root, &name, &there)?,
                None => safe_fs::remove(&path(self.root), &Name::new(&name)?)?,
            }
        }
        Ok(())
    }
}

pub fn finish(smff: &Path, root: &str, clis: &str) -> Done<()> {
    alone(smff, root, Some("over"), |Told { said, mut record, seen }, turn, signals| {
        let work = Work { smff, root, ready: format!("{root}/{READY}"), turn, signals };
        if !is(&record, "over") {
            if said.get("strange").is_true() {
                return Err(Stop::Refused("strange"));
            }
            if said.get("step").text() != Some("finish") {
                return Err(Stop::Refused("step"));
            }
            if record.get("clis").is_some_and(|begun| begun.text() != Some(clis)) {
                return Err(Stop::Refused("clis"));
            }
            drop(Again::new(smff, root, &record)?);
            work.set_up(&mut record, &seen, clis)?;
            work.put(&record, &seen)?;
            let mut end = marks(&record, "files");
            end.extend(marks(&record, "will"));
            end.extend(marks(&record, "checked"));
            work.same(&end)?;
            if let Value::Dict(items) = &mut record {
                items.retain(|(name, _)| !matches!(name.as_str(), "checked" | "will" | "clis"));
            }
            set(&mut record, "over", Value::Bool(true));
            files::save(root, &record)?;
        }
        let _ = remove(&work.ready); // it is over: what is left of the copy is asked for by nobody
        Ok(())
    })
}
