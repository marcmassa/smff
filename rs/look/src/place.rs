//! The folder that a person names, or why it cannot be one. The words of `WHY` are read by the page.
use std::io::ErrorKind;

use base::error::{Found, Trouble};
use base::files::{MANIFEST, is_file, is_there, join, real};
use base::text::{from_os, path, strip, utf8};
use rustix::fs::{Access, access};

use crate::values::{which, which_of};

pub(crate) const WHY: [(&str, &str); 9] = [
    ("empty", "paste the whole path"),
    ("text", "it is not valid text: paste the whole path"),
    ("relative", "begin with / or ~/"),
    ("windows", r"in WSL, C:\ is /mnt/c/"),
    ("gone", "it is not there: look at the name, or whether its disk is connected"),
    ("file", "it is a file: give its folder"),
    ("closed", "you may not read it or enter it"),
    ("root", "it is the whole disk: choose one inside"),
    ("home", "it is your home: search in it, or choose one inside"),
];

pub(crate) fn usable(name: &str) -> bool {
    !name.contains('\0') && utf8(name).is_some()
}

pub(crate) fn is_project(folder: &str) -> Found<bool> {
    is_file(&join(folder, MANIFEST))
}

pub(crate) fn home() -> Found<String> {
    let home = std::env::home_dir().filter(|home| home.is_absolute());
    home.map(|home| from_os(home.as_os_str())).ok_or_else(|| Trouble::Other("HOME is no whole path".into()))
}

/// The path that a text says, or a word of `WHY`. The disk is asked for nothing.
pub(crate) fn written(text: &str) -> Result<String, &'static str> {
    let mut name = strip(text);
    if name.len() > 1 && name.starts_with(['\'', '"']) && name.as_bytes().last() == name.as_bytes().first() {
        name = &name[1..name.len() - 1];
    }
    if strip(name).is_empty() {
        return Err("empty");
    }
    if !usable(name) {
        return Err("text");
    }
    let is_drive = matches!(name.as_bytes(), [letter, b':', rest @ ..]
        if letter.is_ascii_alphabetic() && matches!(rest, [] | [b'/' | b'\\', ..]));
    if name.starts_with(r"\\") || is_drive {
        return Err("windows");
    }
    if name.starts_with('/') {
        return Ok(name.into());
    }
    match name.strip_prefix('~').filter(|rest| rest.is_empty() || rest.starts_with('/')) {
        Some(rest) => home().map(|home| format!("{}{rest}", home.trim_end_matches('/'))).or(Err("relative")),
        None => Err("relative"),
    }
}

/// The real path, or what is known of it and a word of `WHY`.
pub(crate) fn place(text: &str) -> Result<String, (Option<String>, &'static str)> {
    let mut named = written(text).map_err(|why| (None, why))?;
    if text.starts_with(['/', '~']) {
        // Its name can end in a space.
        let whole = named.clone() + &text[text.trim_end_matches(base::chars::is_space).len()..];
        if is_there(&whole).unwrap_or(false) {
            named = whole;
        }
    }
    let real = real(&named);
    if !usable(&real) {
        return Err((None, "text"));
    }
    match look(&real) {
        Ok(None) => Ok(real),
        Ok(Some(why)) => Err((Some(real), why)),
        Err(error) if error.kind() == ErrorKind::PermissionDenied => Err((Some(real), "closed")),
        Err(_) => Err((Some(real), "gone")),
    }
}

fn look(real: &str) -> std::io::Result<Option<&'static str>> {
    let there = path(real);
    let info = there.metadata()?;
    if !info.is_dir() {
        return Ok(Some("file"));
    }
    there.read_dir()?;
    if access(&there, Access::EXEC_OK).is_err() {
        return Ok(Some("closed"));
    }
    let is = |other: &str| which(other).is_ok_and(|other| other == which_of(&info));
    Ok(if is("/") {
        Some("root")
    } else if home().is_ok_and(|home| is(&home)) {
        Some("home")
    } else {
        None
    })
}

/// Its folder first, and then each one above.
pub(crate) fn up(folder: &str) -> impl Iterator<Item = &str> {
    std::iter::successors(Some(folder), |here| {
        let (above, last) = here.rsplit_once('/')?;
        (!last.is_empty()).then_some(if above.is_empty() { "/" } else { above })
    })
}

/// A path without `.` nor `..`, by its words alone.
pub(crate) fn plain(name: &str) -> String {
    let mut parts: Vec<&str> = Vec::new();
    for part in name.split('/') {
        match part {
            "" | "." => (),
            ".." => {
                parts.pop();
            }
            part => parts.push(part),
        }
    }
    format!("/{}", parts.join("/"))
}

/// Why a folder was not searched: a word of `WHY`, or those of the system.
pub(crate) fn shut(error: std::io::Error) -> String {
    if error.kind() == ErrorKind::PermissionDenied { "closed".into() } else { Trouble::from(error).why() }
}
