//! What a process is, by the words that it was started with. Anyone can write the same words: they never show that a process is of an
//! order, only that it is one of ours that must go on, or that can be asked to end its order.
use std::path::{Path, PathBuf};

use base::error::Found;
use base::text::{from_system, path};

use crate::copies::ours;
use crate::processes::ps;

/// The words of a process, with a space between them. macOS shows an end of line as `\012`.
pub fn words(pid: i32) -> Found<String> {
    if let Ok(said) = std::fs::read(format!("/proc/{pid}/cmdline")) {
        let said = said.strip_suffix(b"\0").unwrap_or(&said);
        return Ok(from_system(&said.iter().map(|byte| if *byte == 0 { b' ' } else { *byte }).collect::<Vec<_>>()));
    }
    Ok(ps("en_US.UTF-8", &["-ww", "-o", "command=", "-p", &pid.to_string()])?.trim_end().replace("\\012", "\n"))
}

fn name(place: &str) -> &str {
    place.rsplit('/').next().unwrap_or(place)
}

fn python(place: &str) -> bool {
    let name = name(place);
    let version = name.strip_prefix("python").or_else(|| name.strip_prefix("Python"));
    version.is_some_and(|version| version.bytes().all(|byte| byte == b'.' || byte.is_ascii_digit()))
}

/// Whether it is the program in its store, where its name is its digest.
fn program(place: &str) -> bool {
    let name = name(place);
    let digest = name.len() == 64 && name.bytes().all(|byte| matches!(byte, b'0'..=b'9' | b'a'..=b'f'));
    digest && place.starts_with('/') && path(place).is_file()
}

/// Every way to cut a text in two by `mark`: a path can have spaces, and the mark too.
fn cuts<'a>(said: &'a str, mark: &'a str) -> impl Iterator<Item = (&'a str, &'a str)> {
    said.match_indices(mark).map(move |(at, _)| (&said[..at], &said[at + mark.len()..]))
}

/// `<first> /<second>`, where `is` holds for the first.
fn pair(said: &str, is: impl Fn(&str) -> bool) -> Option<(&str, &str)> {
    said.match_indices(" /").map(|(at, _)| (&said[..at], &said[at + 1..])).find(|(first, _)| is(first))
}

/// The last line of what `verify --start` gives to Bash, and the name of that shell.
const LAUNCHED: &str = "\nexec \"$2\" verify --root \"$3\" --drain\n verify ";
const LAUNCHER: &str = "/bin/bash -pc \n";
const SESSION: &str = " check-worker setsid ";

/// The folders for which these words verify the queue: all must be of the repository.
fn verifies(said: &str) -> Option<Vec<PathBuf>> {
    if let Some(said) = said.strip_suffix(" --drain") {
        for (left, root) in cuts(said, "/.agents/lib/verify.py --root ").filter(|(_, root)| root.starts_with('/')) {
            if let Some((_, home)) = pair(left, |first| first.starts_with('/') && python(first))
                && path(home).join(".agents/lib/verify.py").is_file()
            {
                return Some(vec![path(home), path(root)]);
            }
        }
    }
    // The hook too: what it starts has no session yet, and can have the only note of a commit.
    if let Some(said) = said.strip_suffix(" --drain").or_else(|| said.strip_suffix(" --queue --start"))
        && let Some((_, root)) = cuts(said, " verify --root ").find(|(first, root)| root.starts_with('/') && program(first))
    {
        return Some(vec![path(root)]);
    }
    // What starts it, which can have the only note of a commit: `<commit or nothing> <program> <root>`.
    let launched = cuts(said, SESSION).find(|(first, _)| program(first)).map_or(said, |(_, rest)| rest);
    let (_, rest) = launched.strip_prefix(LAUNCHER)?.rsplit_once(LAUNCHED)?;
    let (commit, rest) = rest.split_once(' ')?;
    let (_, root) = pair(rest, program)?;
    commit.bytes().all(|byte| byte.is_ascii_hexdigit()).then(|| vec![path(root)])
}

/// Whether a process verifies the queue of this repository, in either language, or is about to.
pub fn drains(pid: i32, common: &Path) -> Found<bool> {
    let Some(folders) = verifies(&words(pid)?) else { return Ok(false) };
    // One whose folder is gone can be of this repository: it alone goes on.
    Ok(folders.iter().all(|folder| !folder.is_dir() || ours(folder, common).unwrap_or(true)))
}

/// Whether a process follows an order, in either language, also if an update took orders.py. A record can lie.
pub fn follows(pid: i32) -> Found<bool> {
    let said = words(pid)?;
    let old = cuts(&said, "/.agents/lib/orders.py --").any(|(left, _)| {
        let private = |first: &str| cuts(first, " -IBS -c \"\"\"Private entry ").any(|(first, _)| python(first));
        pair(left, |first| python(first) || private(first))
            .is_some_and(|(_, home)| path(home).join(".agents/bootstrap.sh").is_file())
    });
    Ok(old || cuts(&said, " order").any(|(first, rest)| (rest.is_empty() || rest.starts_with(' ')) && program(first)))
}

#[cfg(test)]
#[path = "../tests/unit/words.rs"]
mod tests;
