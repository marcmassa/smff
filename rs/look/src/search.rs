//! The projects under a folder. No link is followed and no other disk is entered. Each thing is told when it is known, so that a search
//! that is cut leaves what it found.
use std::collections::HashMap;
use std::fs::File;
use std::io::ErrorKind;
use std::sync::mpsc::{RecvTimeoutError, channel};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use base::error::Found;
use base::files::{MANIFEST, join, real};
use base::json::Value;
use base::text::{from_system, path, visible};
use rustix::fs::{AtFlags, Dir, FileType, Mode, OFlags, open, statat};

use crate::folder::{Is, Seen, marked, seen};
use crate::list::{listed, same};
use crate::patience::within;
use crate::place::{home, is_project, place, shut, usable};
use crate::repository::{Clone, known, related};
use crate::values::{Which, count, dict, maybe, text, which, which_of};
use crate::workers::locked;

/// Until it says again where it is.
const BEAT: Duration = Duration::from_secs(1);
/// Folders that were not searched, that are told.
const CLOSED: usize = 100;
const NOT_LOOKED_IN: [&str; 4] = ["node_modules", "__pycache__", "target", "venv"];

pub(crate) struct Most {
    pub seconds: u64,
    pub folders: usize,
    pub projects: usize,
}

pub(crate) const MOST: Most = Most { seconds: 20, folders: 100_000, projects: 100 };

/// Who hears each line. Two threads tell.
pub(crate) type Say = Arc<dyn Fn(&Value) + Send + Sync>;

/// What a search found until now.
#[derive(Default)]
pub(crate) struct Gathered {
    pub found: Vec<Value>,
    pub copies: Vec<Value>,
    pub closed: Vec<Value>,
    pub last: Option<Value>,
    pub seen: Option<Value>,
}

impl Gathered {
    pub fn add(&mut self, line: Value) {
        let rows = match line.get("to").and_then(Value::text) {
            Some("found") => &mut self.found,
            Some("copies") => &mut self.copies,
            Some("closed") => &mut self.closed,
            _ => {
                self.last = line.get("last").cloned();
                self.seen = line.get("seen").cloned();
                return;
            }
        };
        rows.extend(line.get("one").cloned());
    }

    /// `end` is `silent` for one that did not say its end.
    pub fn whole(self, why: Option<&str>, end: Option<&str>) -> Value {
        dict([
            ("why", maybe(why)),
            ("found", Value::List(self.found)),
            ("copies", Value::List(self.copies)),
            ("closed", Value::List(self.closed)),
            ("end", maybe(end)),
            ("last", self.last.unwrap_or(Value::Null)),
            ("seen", self.seen.unwrap_or(Value::Int(0))),
        ])
    }
}

struct Search {
    smff: String,
    say: Say,
    now: Arc<Mutex<(String, usize)>>,
    said: Gathered,
    found: Vec<Seen>,
    list: Vec<String>,
    /// Projects that are said to be the source of a copy, and whether each one is there.
    sources: HashMap<String, bool>,
    library: Option<String>,
}

pub(crate) fn search(named: &str, smff: &str, most: &Most, say: Say) -> Found<Value> {
    let top = match place(named) {
        Ok(real) | Err((Some(real), "home")) => real,
        Err((_, why)) => return Ok(Gathered::default().whole(Some(why), None)),
    };
    let list = listed()?;
    let known = known(list.clone());
    let is = which(&top)?;
    let now = Arc::new(Mutex::new((top.clone(), 0)));
    let (over, wait) = channel::<()>();
    let beat = {
        let (now, say) = (Arc::clone(&now), Arc::clone(&say));
        thread::spawn(move || {
            while wait.recv_timeout(BEAT) == Err(RecvTimeoutError::Timeout) {
                say(&progress(&now));
            }
        })
    };
    let library = home().ok().map(|home| join(&real(&home), "Library"));
    let smff = smff.to_string();
    let mut search =
        Search { smff, say, now, said: Gathered::default(), found: Vec::new(), list, sources: HashMap::new(), library };
    let end = search.walk(top, is, most);
    drop(over);
    let _ = beat.join();
    Ok(search.whole(known.answers(), end))
}

fn progress(now: &Mutex<(String, usize)>) -> Value {
    let (last, seen) = locked(now).clone();
    dict([("last", text(visible(&last, false))), ("seen", count(seen))])
}

impl Search {
    fn walk(&mut self, top: String, which: Which, most: &Most) -> Option<&'static str> {
        let (began, mut seen, mut left) = (Instant::now(), 0, vec![(top, which)]);
        while let Some((here, is)) = left.pop() {
            if began.elapsed() >= Duration::from_secs(most.seconds) {
                return Some("seconds");
            }
            if seen >= most.folders {
                return Some("folders");
            }
            if self.found.len() >= most.projects {
                return Some("projects");
            }
            seen += 1;
            *locked(&self.now) = (here.clone(), seen);
            match path(&join(&here, MANIFEST)).symlink_metadata() {
                Ok(_) => self.project(&here),
                Err(error) if error.kind() == ErrorKind::NotFound || error.kind() == ErrorKind::NotADirectory => {
                    match inner(&here, is) {
                        Ok(inner) => self.enter(&here, is.0, inner, &mut left),
                        Err(error) => self.shut(&here, &shut(error)),
                    }
                }
                // Whether it is a project is not known.
                Err(error) => self.shut(&here, &shut(error)),
            }
        }
        None
    }

    fn enter(&mut self, here: &str, disk: u64, inner: Vec<(String, std::io::Result<Which>)>, left: &mut Vec<(String, Which)>) {
        for (name, which) in inner {
            let folder = join(here, &name);
            if name.starts_with('.') || NOT_LOOKED_IN.contains(&name.as_str()) || self.library.as_ref() == Some(&folder) {
                continue;
            }
            match which {
                Err(error) => self.shut(&folder, &shut(error)),
                Ok((other, _)) if other != disk => (),
                Ok(_) if !usable(&folder) => self.shut(&folder, "text"),
                Ok(which) => left.push((folder, which)),
            }
        }
    }

    fn project(&mut self, here: &str) {
        (self.say)(&progress(&self.now));
        let one = seen(here, &self.smff, self.list.clone(), false);
        let of = match one.is {
            Is::Worktree => one.of.clone(),
            Is::Listed => None,
            _ => self.source(here),
        };
        if one.is == Is::Worktree || of.is_some() {
            self.tell("copies", copy(&one, of.as_deref()));
        } else if matches!(one.is, Is::Nothing | Is::Inside) {
            self.shut(here, one.why.as_deref().unwrap_or("it changed while it was searched"));
        } else {
            self.tell("found", one.value());
            self.found.push(one);
        }
    }

    /// The project of which this folder says that it is a copy, while that one is there and is another.
    fn source(&mut self, here: &str) -> Option<String> {
        let source = marked(here)?;
        let is_there = *self.sources.entry(source.clone()).or_insert_with(|| {
            let source = source.clone();
            within(move || is_project(&source).unwrap_or(false)).unwrap_or(false)
        });
        (is_there && !same(&source, here)).then_some(source)
    }

    fn tell(&mut self, to: &str, one: Value) {
        let line = dict([("to", text(to)), ("one", one)]);
        (self.say)(&line);
        self.said.add(line);
    }

    fn shut(&mut self, folder: &str, why: &str) {
        if self.said.closed.len() < CLOSED {
            self.tell("closed", dict([("folder", text(visible(folder, false))), ("why", text(why))]));
        }
    }

    /// The whole takes the place of what was told: which one of some clones is the project is known at the end.
    fn whole(mut self, known: Vec<Option<Clone>>, end: Option<&str>) -> Value {
        self.said.add(progress(&self.now));
        let found: Vec<(Clone, bool)> =
            self.found.iter().map(|one| ((one.folder.clone(), one.origin.clone()), one.is == Is::Listed)).collect();
        let known: Vec<Clone> = known.into_iter().flatten().collect();
        // Without an answer in time, each one stays as a project.
        let first = within(move || clones(&found, &known)).unwrap_or_default();
        self.said.found.clear();
        for one in &self.found {
            match first.get(&one.folder) {
                Some(of) => self.said.copies.push(copy(one, Some(of))),
                None => self.said.found.push(one.value()),
            }
        }
        self.said.whole(None, end)
    }
}

fn copy(one: &Seen, of: Option<&str>) -> Value {
    dict([
        ("folder", text(&one.folder)),
        ("shown", text(visible(&one.folder, false))),
        ("of", maybe(of)),
        ("command", maybe(one.command.as_deref().filter(|_| one.is == Is::Worktree))),
    ])
}

/// The folders in one, from the last to the first. An error when it is no longer the one that was seen: a link could be in its way.
fn inner(here: &str, which: Which) -> std::io::Result<Vec<(String, std::io::Result<Which>)>> {
    let flags = OFlags::RDONLY | OFlags::DIRECTORY | OFlags::NOFOLLOW | OFlags::NONBLOCK | OFlags::CLOEXEC;
    let folder = File::from(open(path(here), flags, Mode::empty())?);
    if which_of(&folder.metadata()?) != which {
        return Err(std::io::Error::other("it changed while it was searched"));
    }
    let mut found = Vec::new();
    for entry in Dir::read_from(&folder)? {
        let entry = entry?;
        let name = entry.file_name();
        if matches!(name.to_bytes(), b"." | b"..") || !matches!(entry.file_type(), FileType::Directory | FileType::Unknown) {
            continue;
        }
        let is = match statat(&folder, name, AtFlags::SYMLINK_NOFOLLOW).map_err(std::io::Error::from) {
            Ok(info) if FileType::from_raw_mode(info.st_mode) != FileType::Directory => continue,
            Ok(info) => Ok((info.st_dev as _, info.st_ino)),
            Err(error) if error.kind() == ErrorKind::NotFound => continue,
            Err(error) => Err(error),
        };
        found.push((from_system(name.to_bytes()), is));
    }
    found.sort_by(|one, other| other.0.cmp(&one.0));
    Ok(found)
}

/// Each folder that is another clone, with its project: one of each repository is the project. `found` says which ones are of the list.
fn clones(found: &[(Clone, bool)], known: &[Clone]) -> HashMap<String, String> {
    let ours: HashMap<&str, bool> = found.iter().map(|((folder, _), listed)| (folder.as_str(), *listed)).collect();
    let is_listed = |one: &Clone| ours.get(one.0.as_str()).copied().unwrap_or(true);
    let mut groups: Vec<Vec<&Clone>> = Vec::new();
    for one in found.iter().map(|(one, _)| one).chain(known.iter().filter(|one| !ours.contains_key(one.0.as_str()))) {
        let (near, mut others): (Vec<_>, Vec<_>) =
            groups.into_iter().partition(|group: &Vec<&Clone>| group.iter().any(|other| related(one, other)));
        others.push(near.into_iter().flatten().chain([one]).collect());
        groups = others;
    }
    let mut first = HashMap::new();
    for group in groups {
        let is_local = |one: &Clone| one.1.as_ref().is_some_and(|origin| origin.starts_with('/'));
        let Some(project) = group.iter().min_by_key(|one| (!is_listed(one), is_local(one), one.0.as_str())) else { continue };
        for one in group.iter().filter(|one| !is_listed(one) && one.0 != project.0) {
            first.insert(one.0.clone(), project.0.clone());
        }
    }
    first
}

#[cfg(test)]
#[path = "../tests/unit/search.rs"]
mod tests;
