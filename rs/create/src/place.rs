//! Whether a new project can go to a folder: only to a name that nobody uses, or to an empty folder.
use std::fs::File;
use std::os::unix::ffi::OsStrExt;
use std::path::Path;
use std::process::Command;

use ::look::git;
use base::error::{Found, Trouble};
use base::files::{MANIFEST, is_file, join, real};
use base::json::Value;
use base::process::Commands;
use base::text::{path, strip, unseen, utf8};
use kernel::look::{entry, seen};
use rustix::fs::{Access, Mode, OFlags, access, open, statvfs};

use crate::{files, named, text};

/// How the folder of one that is being made begins. It is beside its place.
pub const NEW: &str = ".smff-new-";
const LONGEST: usize = 100;
/// Bytes that a disk needs.
const ROOM: u64 = 50_000_000;
const DISK: u64 = 5;

pub struct Place {
    /// Its whole path, without links but in its last name; None when the words are no path.
    pub folder: Option<String>,
    pub why: Option<&'static str>,
}

/// The path that a text says, or a word. The disk is asked for nothing.
fn written(said: &str) -> Result<String, &'static str> {
    let mut said = strip(said);
    for mark in ['"', '\''] {
        said = said.strip_prefix(mark).and_then(|rest| rest.strip_suffix(mark)).unwrap_or(said);
    }
    if strip(said).is_empty() {
        return Err("empty");
    }
    if said.contains('\0') || utf8(said).is_none() {
        return Err("text");
    }
    let disk = matches!(said.as_bytes(), [letter, b':', rest @ ..] if letter.is_ascii_alphabetic() && matches!(rest.first(), None | Some(b'/' | b'\\')));
    if disk || said.starts_with(r"\\") {
        return Err("windows");
    }
    match said.strip_prefix('~') {
        Some(rest) if rest.is_empty() || rest.starts_with('/') => {
            let home = std::env::home_dir().filter(|home| home.is_absolute()).ok_or("relative")?;
            Ok(named(&home) + rest)
        }
        _ if said.starts_with('/') => Ok(said.into()),
        _ => Err("relative"),
    }
}

/// Whether a name serves in every computer.
fn serves(name: &str) -> bool {
    let first = name.split('.').next().unwrap_or_default().to_ascii_lowercase();
    let port = |rest: &str| matches!(rest.chars().collect::<Vec<_>>()[..], ['1'..='9' | '¹' | '²' | '³']);
    let device = matches!(first.as_str(), "con" | "prn" | "aux" | "nul")
        || ["com", "lpt"].iter().any(|kind| first.strip_prefix(kind).is_some_and(port));
    !name.is_empty()
        && name.len() <= LONGEST
        && !name.starts_with(['.', '-', '~'])
        && !name.ends_with(['.', ' '])
        && !name.contains(|one: char| one.is_control() || r#"/\:*?"<>|"#.contains(one))
        && !device
        && unseen(name) == 0
}

fn taken(folder: &Path) -> Found<bool> {
    Ok(match entry(folder)? {
        None => false,
        Some(found) if found.is_dir() => folder.read_dir()?.next().is_some(),
        Some(_) => true,
    })
}

/// Whether a folder, or one above it, is of a repository, a project or SMFF.
fn used(holder: &Path) -> Found<bool> {
    for one in holder.ancestors() {
        let place = named(one);
        if entry(&one.join(".git"))?.is_some() || is_file(&join(&place, MANIFEST))? || git::is_repository(&place) {
            return Ok(true);
        }
    }
    Ok(false)
}

fn looked(holder: &Path, folder: &Path) -> Found<Option<&'static str>> {
    if !seen(holder)?.is_some_and(|found| found.is_dir()) {
        return Ok(Some("gone"));
    }
    if access(holder, Access::READ_OK | Access::WRITE_OK | Access::EXEC_OK).is_err() {
        return Ok(Some("closed"));
    }
    if entry(&folder.join(files::RECORD)).is_ok_and(|found| found.is_some()) {
        return Ok(Some("begun"));
    }
    if used(holder)? {
        return Ok(Some("inside"));
    }
    if taken(folder)? {
        return Ok(Some("taken"));
    }
    let disk = statvfs(holder).map_err(std::io::Error::from)?;
    Ok((disk.f_bavail.saturating_mul(disk.f_frsize) < ROOM).then_some("full"))
}

pub fn place(said: &str) -> Place {
    let refused = |why| Place { folder: None, why: Some(why) };
    let whole = match written(said) {
        // The spaces at its end are of its name, which cannot have them.
        Ok(found) => found + &said[said.trim_end_matches(base::chars::is_space).len()..],
        Err(why) => return refused(why),
    };
    let Some((holder, name)) = whole.trim_end_matches('/').rsplit_once('/') else { return refused("name") };
    if !serves(name) {
        return refused("name");
    }
    let holder = real(if holder.is_empty() { "/" } else { holder });
    let folder = join(&holder, name);
    let why = looked(&path(&holder), &path(&folder)).unwrap_or_else(|error| {
        // What cannot be looked at does not serve.
        Some(if matches!(error, Trouble::Missing(_)) { "gone" } else { "closed" })
    });
    Place { folder: Some(folder), why }
}

/// What can move or lose its files.
fn warn(holder: &Path) -> Option<&'static str> {
    #[cfg(target_os = "macos")]
    {
        let marked = |one: &Path| {
            let asked = rustix::fs::getxattr(one, "com.apple.icloud.desktop", &mut [0_u8; 256][..]);
            matches!(asked, Ok(_) | Err(rustix::io::Errno::RANGE))
        };
        if holder.iter().any(|part| part == "Mobile Documents") || holder.ancestors().any(marked) {
            return Some("icloud");
        }
    }
    let mut asked = Command::new("df");
    asked.args(["-l", "-P"]).arg(holder).current_dir("/");
    match Commands::new(1).execute(asked, "df", DISK) {
        Ok((_, said, _)) if said.split(|byte| *byte == b'\n').filter(|line| !line.is_empty()).count() < 2 => Some("network"),
        _ => None,
    }
}

/// The folders of creations that were cut: nobody has their lock.
fn left(holder: &Path) -> Found<Vec<String>> {
    let mut found = Vec::new();
    for one in holder.read_dir()? {
        let one = one?;
        if one.file_name().as_bytes().starts_with(NEW.as_bytes()) {
            let flags = OFlags::RDONLY | OFlags::DIRECTORY | OFlags::NOFOLLOW | OFlags::CLOEXEC;
            let Ok(folder) = open(one.path(), flags, Mode::empty()) else { continue };
            if File::from(folder).try_lock_shared().is_ok() {
                found.push(named(&one.path()));
            }
        }
    }
    found.sort();
    Ok(found)
}

/// The answer of `--look`.
pub fn asked(said: &str) -> Found<Value> {
    let Place { folder, why } = place(said);
    let holder = folder
        .as_deref()
        .filter(|_| !matches!(why, Some("gone" | "closed")))
        .and_then(|one| path(one).parent().map(Path::to_owned));
    let word = |word: Option<&str>| word.map_or(Value::Null, text);
    let (warn, left) = holder.map_or(Ok((None, Vec::new())), |holder| left(&holder).map(|left| (warn(&holder), left)))?;
    Ok(Value::Dict(vec![
        ("folder".into(), word(folder.as_deref())),
        ("why".into(), word(why)),
        ("warn".into(), word(warn)),
        ("left".into(), Value::List(left.into_iter().map(Value::Text).collect())),
    ]))
}
