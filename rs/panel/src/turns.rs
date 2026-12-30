//! The turn of each project: a file of the person with a lock, that says what runs there and when each thing ended. The panel in
//! Python takes and reads the same files.
use std::fs::{DirBuilder, File, Permissions, TryLockError};
use std::io::{ErrorKind, Write};
use std::os::unix::fs::{DirBuilderExt, FileExt, MetadataExt, PermissionsExt};
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

use kernel::safe_fs::{Name, folder_of};
use rustix::fs::{AtFlags, Dir, Mode, OFlags, openat, statat};

use crate::files::{ENTRIES, real};
use crate::json::{Json, Value, parse_bytes};
use crate::text::{from_os, path, visible};
use crate::trouble::{Found, wrong};
use crate::values::{Said, dict, set};

/// Seconds that a confirmation serves, and that what ended is remembered.
pub(crate) const SERVES: f64 = 600.0;
/// Bytes of the file of a turn.
const LARGEST: u64 = 1_000_000;
/// What a peer can say of what it runs.
const SHOWN: [&str; 11] = ["id", "action", "project", "feature", "state", "why", "since", "seconds", "pid", "open", "recorded"];

/// By the clock of the wall: the other one stops while the machine sleeps.
pub(crate) fn moment() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0.0, |since| since.as_secs_f64())
}

/// Why nothing runs. `output`: what the person has to know besides.
pub(crate) fn no(why: &str) -> Value {
    dict!("why" => why)
}

/// What ran, by its digest, and when it ended.
pub(crate) type Ended = Vec<(String, Value)>;

/// The turn of a folder, while it or a process that got it lives.
pub(crate) struct Turn {
    pub file: File,
    pub ended: Ended,
}

pub(crate) fn write(file: &File, running: &Value, ended: &Ended) -> std::io::Result<()> {
    let said = dict!("running" => running.clone(), "ended" => Value::Dict(ended.clone())).to_json();
    file.write_all_at(said.as_bytes(), 0)?;
    file.set_len(said.len() as u64)
}

pub(crate) fn number(said: &Value) -> Option<f64> {
    match said {
        Value::Int(at) => Some(*at as f64),
        Value::Float(at) => Some(*at).filter(|at| at.is_finite()),
        _ => None,
    }
}

/// What ran and when it was cut, and what ended a while ago. None for one half written: it would forget what was done.
fn history(said: &[u8]) -> Option<(Option<String>, Option<f64>, Ended)> {
    if said.is_empty() {
        return Some((None, None, Vec::new()));
    }
    let said = parse_bytes(said)?;
    let running = said.get("running")?;
    let ran = if running == &Value::Null { None } else { Some(running.get("what")?.text()?.to_string()) };
    let ended = said.get("ended")?.dict()?;
    if !ended.iter().all(|(_, at)| number(at).is_some()) {
        return None;
    }
    let now = moment();
    let is_recent = |(_, at): &&(String, Value)| number(at).is_some_and(|at| (0.0..=SERVES).contains(&(now - at)));
    Some((ran, running.get("cut").and_then(number), ended.iter().filter(is_recent).cloned().collect()))
}

fn folder() -> std::io::Result<PathBuf> {
    let list = path(&crate::list::path());
    let base = list.parent().unwrap_or(Path::new("/"));
    let mut private = DirBuilder::new();
    private.mode(0o700).recursive(true).create(base)?;
    // The folder of the settings can be a link of the person; from there down, none is.
    let base = base.canonicalize()?;
    match private.recursive(false).create(base.join("turns")) {
        Err(error) if error.kind() != ErrorKind::AlreadyExists => Err(error),
        _ => Ok(base),
    }
}

/// The disk and the number of a folder, whatever its name; None when it is not there by this name.
pub(crate) fn which(folder: &str) -> Option<(u64, u64)> {
    let info = path(folder).symlink_metadata().ok().filter(|info| info.is_dir() && real(folder) == folder)?;
    Some((info.dev(), info.ino()))
}

fn opened(base: &Path, name: &str) -> Found<File> {
    let (parent, name) = folder_of(base, &Name::new(&format!("turns/{name}"))?, false)?;
    let how = OFlags::CREATE | OFlags::RDWR | OFlags::NOFOLLOW | OFlags::NONBLOCK | OFlags::CLOEXEC;
    let file = File::from(openat(&parent, &name, how, Mode::from_raw_mode(0o600)).map_err(std::io::Error::from)?);
    let (info, own) = (file.metadata()?, rustix::process::getuid().as_raw());
    let is_private = info.uid() == own && File::from(parent).metadata()?.uid() == own && info.mode() & 0o077 == 0;
    if !info.is_file() || info.nlink() != 1 || info.len() > LARGEST || !is_private {
        return wrong("it is not a turn");
    }
    Ok(file)
}

/// The turn of a project, or that of the list when `place` is None, for the action `what` that was confirmed at `made`.
pub(crate) fn take(project: &str, place: Option<(u64, u64)>, what: &str, made: f64) -> Result<Turn, Value> {
    if place.is_some() && which(project) != place {
        return Err(no("gone"));
    }
    let unusable = |_| no("turn");
    let base = folder().map_err(unusable)?;
    let (disk, inode) = place.or_else(|| which(&from_os(base.as_os_str()))).ok_or_else(|| no("turn"))?;
    let name = format!("{disk}-{inode}");
    let file = opened(&base, &name).map_err(|_| no("turn"))?;
    match file.try_lock() {
        Ok(()) => {}
        Err(TryLockError::WouldBlock) => return Err(no("busy")),
        Err(TryLockError::Error(_)) => return Err(no("turn")),
    }
    let Some((ran, cut, mut ended)) = history(&settled(&file).map_err(unusable)?) else {
        let place = visible(&from_os(base.join("turns").join(name).as_os_str()), false);
        return Err(dict!("why" => "damaged", "output" => place));
    };
    if let (Some(ran), Some(at)) = (ran, cut) {
        if ran == what && at >= made {
            return Err(no("cut"));
        }
        put(&mut ended, &ran, at);
    }
    if ended.iter().any(|(one, at)| one == what && number(at).is_some_and(|at| at >= made)) {
        return Err(no("done")); // it was confirmed for the project as it was
    }
    Ok(Turn { file, ended })
}

pub(crate) fn put(ended: &mut Ended, what: &str, at: f64) {
    ended.retain(|(one, _)| one != what);
    ended.push((what.into(), Value::Float(at)));
}

/// What a turn says, for who has it. What still says that it runs was cut, now for all that is known. The row stays.
fn settled(file: &File) -> std::io::Result<Vec<u8>> {
    let mut said = vec![0; file.metadata()?.len() as usize];
    file.read_exact_at(&mut said, 0)?;
    let (Some((Some(_), None, ended)), Some(mut row)) = (history(&said), running(&said)) else { return Ok(said) };
    for (name, value) in [("state", "lost".said()), ("why", "cut".said()), ("cut", Value::Float(moment()))] {
        set(&mut row, name, value);
    }
    write(file, &row, &ended)?;
    settled(file)
}

fn running(said: &[u8]) -> Option<Value> {
    parse_bytes(said).filter(|said| said.get("ended").and_then(Value::dict).is_some())?.get("running").cloned()
}

/// Nothing inside a value but the blockers, each with its four words.
fn summary(row: &Value) -> Option<Value> {
    let is_plain = |value: &Value| {
        !matches!(value, Value::List(_) | Value::Dict(_)) && !matches!(value, Value::Float(number) if !number.is_finite())
    };
    let is_blocker = |one: &Value| {
        let known = |(name, value): &(String, Value)| ["what", "who", "since", "why"].contains(&name.as_str()) && is_plain(value);
        one.dict().is_some_and(|fields| fields.iter().all(known))
    };
    let shown: Vec<_> = row.dict()?.iter().filter(|(name, _)| SHOWN.contains(&name.as_str())).cloned().collect();
    let is_known = |(name, value): &(String, Value)| match value {
        Value::List(all) if name == "open" => all.iter().all(is_blocker),
        value => is_plain(value),
    };
    shown.iter().all(is_known).then_some(Value::Dict(shown))
}

/// What a turn says that runs, when somebody has it, or what was cut there a while ago.
fn current(folder: &Dir, name: &std::ffi::CStr) -> Found<Option<Value>> {
    let parent = folder.fd().map_err(std::io::Error::from)?;
    let info = match statat(parent, name, AtFlags::SYMLINK_NOFOLLOW) {
        Err(rustix::io::Errno::NOENT) => return Ok(None),
        info => info.map_err(std::io::Error::from)?,
    };
    if !rustix::fs::FileType::from_raw_mode(info.st_mode).is_file() || info.st_nlink != 1 {
        return wrong("it is not a turn");
    }
    let how = OFlags::RDWR | OFlags::NOFOLLOW | OFlags::NONBLOCK | OFlags::CLOEXEC;
    let file = File::from(openat(parent, name, how, Mode::empty()).map_err(std::io::Error::from)?);
    let seen = file.metadata()?;
    if !seen.is_file() || seen.nlink() != 1 || seen.len() > LARGEST {
        return wrong("it is not a turn");
    }
    let mut said = Vec::new();
    std::io::Read::read_to_end(&mut std::io::Read::take(&file, LARGEST), &mut said)?;
    let row = match running(&said) {
        Some(Value::Null) => None,
        Some(row) if row.get("cut").is_some() => Some(row),
        row => match file.try_lock() {
            Ok(()) => running(&settled(&file)?).filter(|row| row.get("cut").is_some()),
            Err(TryLockError::Error(error)) => return Err(error.into()),
            Err(_) if row.as_ref().and_then(|row| row.get("id")?.text()).is_none() => return wrong("it is half written"),
            Err(_) => row,
        },
    };
    let is_old = |row: &Value| row.get("cut").and_then(number).is_some_and(|at| moment() - at > SERVES);
    let Some(row) = row.filter(|row| !is_old(row)) else { return Ok(None) };
    summary(&row).map_or_else(|| wrong("its summary is not known"), |row| Ok(Some(row)))
}

fn peers(mut say: impl FnMut(&Value)) -> Found<bool> {
    let list = path(&crate::list::path());
    let base = path(&real(&from_os(list.parent().unwrap_or(Path::new("/")).as_os_str())));
    let parent = match folder_of(&base, &Name::new("turns/any")?, false) {
        Err(crate::trouble::Trouble::Missing(_)) => return Ok(true),
        found => found?.0,
    };
    let mut is_whole = true;
    let folder = Dir::read_from(&parent).map_err(std::io::Error::from)?;
    let names = Dir::read_from(&parent).map_err(std::io::Error::from)?;
    for (at, entry) in
        names.filter(|entry| entry.as_ref().map_or(true, |one| !matches!(one.file_name().to_bytes(), b"." | b".."))).enumerate()
    {
        if at == ENTRIES {
            return Ok(false);
        }
        match entry.map_err(|error| std::io::Error::from(error).into()).and_then(|entry| current(&folder, entry.file_name())) {
            Ok(Some(row)) => say(&row),
            Ok(None) => {}
            Err(_) => is_whole = false,
        }
    }
    Ok(is_whole)
}

/// The worker that reads the turns of every panel: a line for each action that runs, and `{}` when all are known.
pub(crate) fn tell() -> u8 {
    let mut out = std::io::stdout().lock();
    let is_whole = peers(|row| drop(writeln!(out, "{}", row.to_json()))).unwrap_or(false);
    let _ = writeln!(out, "{}", if is_whole { "{}" } else { "null" });
    0
}

/// A new file for what a command says, that only the person reads: to read and to cut, and one that only adds. The one of before is
/// taken away and not written over: another may still write in it.
pub(crate) fn log(place: &str) -> Found<(File, File)> {
    let inner = place.strip_prefix('/').filter(|_| place.ends_with("/repeat.log"));
    let Some(inner) = inner else { return wrong("it is not the log of a verification") };
    let (parent, name) = folder_of(Path::new("/"), &Name::new(inner)?, true)?;
    let open = |how| openat(&parent, &name, how | OFlags::NOFOLLOW | OFlags::CLOEXEC, Mode::from_raw_mode(0o600));
    match rustix::fs::unlinkat(&parent, &name, AtFlags::empty()) {
        Ok(()) | Err(rustix::io::Errno::NOENT) => {}
        Err(error) => return Err(std::io::Error::from(error).into()),
    }
    let output = File::from(open(OFlags::RDWR | OFlags::CREATE | OFlags::EXCL).map_err(std::io::Error::from)?);
    let writer = File::from(open(OFlags::WRONLY | OFlags::APPEND).map_err(std::io::Error::from)?);
    let (one, other) = (output.metadata()?, writer.metadata()?);
    if (one.dev(), one.ino()) != (other.dev(), other.ino()) || File::from(parent).metadata()?.uid() != one.uid() {
        return wrong("it is not the file that was made");
    }
    output.set_permissions(Permissions::from_mode(0o600))?;
    Ok((output, writer))
}

#[cfg(test)]
#[path = "../tests/unit/turns.rs"]
mod tests;
