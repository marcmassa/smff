//! A new project is made beside its place and put there by one rename: so who looks sees all of it, or nothing. Only the folder that
//! this made is ever deleted.
use std::fs::{DirBuilder, File, Metadata};
use std::hash::{BuildHasher, RandomState};
use std::io::Read;
use std::os::unix::fs::{DirBuilderExt, MetadataExt};
use std::path::{Path, PathBuf};

use ::look::{git, list};
use base::error::{Found, Trouble, wrong};
use base::json::Value;
use base::text::{from_os, path, strip};
use kernel::look::entry;
use kernel::python::os_error;
use rustix::fs::{CWD, RenameFlags, renameat_with};
use rustix::io::Errno;
use update::signals::Signals;

use crate::place::{NEW, place};
use crate::why::{Done, Stop};
use crate::{files, named, text};

/// Bytes of what the person wants.
const WORDS: usize = 40_000;
pub const MODULES: &str = "factory,insight";

fn words() -> Done<String> {
    let mut said = Vec::new();
    std::io::stdin().take(WORDS as u64 + 1).read_to_end(&mut said).map_err(Trouble::from)?;
    match String::from_utf8(said) {
        Ok(said) if said.len() <= WORDS && !said.contains('\0') && !strip(&said).is_empty() => Ok(said),
        _ => Err(Stop::Refused("words")),
    }
}

fn same(one: &Metadata, other: &Metadata) -> bool {
    (one.dev(), one.ino()) == (other.dev(), other.ino())
}

/// The folder where it is made. Its lock says that somebody is at work there.
struct Beside {
    place: PathBuf,
    handle: File,
}

impl Beside {
    fn new(holder: &Path) -> Found<Self> {
        let place = holder.join(format!("{NEW}{:016x}", RandomState::new().hash_one(std::process::id())));
        DirBuilder::new().mode(0o700).create(&place).map_err(|error| os_error(&error, &place))?;
        let handle = File::open(&place).map_err(|error| os_error(&error, &place))?;
        let _ = handle.try_lock(); // a disk without locks goes on
        Ok(Self { place, handle })
    }

    /// Another folder that has its name by now is not touched.
    fn remove(&self) -> Found<()> {
        match entry(&self.place)? {
            None => Ok(()),
            Some(now) if same(&now, &self.handle.metadata()?) => {
                std::fs::remove_dir_all(&self.place).map_err(|error| os_error(&error, &self.place))
            }
            Some(_) => wrong("it is another folder now"),
        }
    }
}

fn fill(smff: &Path, made: &Path, words: String, signals: &Signals) -> Found<()> {
    update::export_to(smff, &named(made), MODULES)?;
    signals.proceed()?;
    let begun = kernel::git_state::git(made, &["init", "-q"], Some(b""))?;
    if !begun.well() {
        return wrong(format!("git init: {}", String::from_utf8_lossy(&begun.errors).trim()));
    }
    let root = named(made);
    let mut marks = Vec::new();
    for name in files::walk(&root).into_keys() {
        let Some(found) = files::get(&root, &name) else { return wrong(format!("{name} cannot be read once it was made")) };
        marks.push((name, text(files::mark(&found))));
    }
    let pairs = git::runs(&root).into_iter().map(|(name, value)| Value::List(vec![text(name), text(value)])).collect();
    let record = vec![
        ("version".into(), Value::Int(1)),
        ("words".into(), text(words)),
        ("files".into(), Value::Dict(marks)),
        ("git".into(), Value::List(pairs)),
    ];
    files::save(&root, &Value::Dict(record))?;
    rustix::fs::sync();
    signals.proceed()
}

/// Puts it in its place. A name that was free has to be free still: a folder that somebody made meanwhile is theirs, also an empty one.
fn put(made: &Path, said: &str, folder: &Path, empty: Option<&Metadata>) -> Done<()> {
    if let Some(why) = place(said).why {
        return Err(Stop::Refused(why));
    }
    let failed = |error: Errno| match error {
        Errno::EXIST | Errno::NOTEMPTY | Errno::NOTDIR | Errno::ISDIR => Stop::Refused("taken"),
        error => os_error(&error.into(), folder).into(),
    };
    let now = entry(folder)?;
    match (empty, &now) {
        (None, None) => match renameat_with(CWD, made, CWD, folder, RenameFlags::NOREPLACE) {
            // This disk cannot promise it. A plain rename still replaces nothing but an empty folder.
            Err(Errno::INVAL | Errno::NOTSUP | Errno::NOSYS) => rustix::fs::rename(made, folder).map_err(failed),
            done => done.map_err(failed),
        },
        (Some(before), Some(now)) if same(before, now) => rustix::fs::rename(made, folder).map_err(failed),
        _ => Err(Stop::Refused("taken")),
    }
}

/// Makes the project and gives its folder. `started`: the project of the panel.
pub fn make(smff: &Path, said: &str, started: Option<&str>) -> Done<String> {
    let found = place(said);
    let folder = match (found.folder, found.why) {
        (Some(folder), None) => folder,
        (_, why) => return Err(Stop::Refused(why.unwrap_or("name"))),
    };
    let there = path(&folder);
    let empty = entry(&there)?;
    let words = words()?;
    let (Some(holder), Some(name)) = (there.parent(), there.file_name()) else { return Err(Stop::Refused("name")) };
    // From here a signal is only noted, until what was made can be taken away.
    let signals = Signals::listen()?;
    let beside = Beside::new(holder)?;
    let made = beside.place.join(name);
    let done = fill(smff, &made, words, &signals).map_err(Stop::from).and_then(|()| put(&made, said, &there, empty.as_ref()));
    // Whatever failed, a signal that came is what is told.
    let done = done.map_err(|error| signals.proceed().map_or_else(Stop::from, |()| error));
    if let Err(error) = beside.remove() {
        let left = format!("{} could not be taken away: {error}", from_os(beside.place.as_os_str()));
        return match done {
            Ok(()) => wrong(format!("the project is in {folder}, but {left}"))?,
            Err(Stop::Failed(Trouble::Stopped(signal))) => wrong(format!("stopped by signal {signal}, and {left}"))?,
            Err(Stop::Refused(word)) => wrong(format!("{word}: {}; and {left}", crate::why::of(word)))?,
            Err(Stop::Failed(error)) => wrong(format!("{error}; and {left}"))?,
        };
    }
    done?;
    match list::add(&folder, started) {
        Ok(()) => Ok(folder),
        Err(error) => wrong(format!("the project is in {folder}, but it is not in the list of the panel: {error}"))?,
    }
}
