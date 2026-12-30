//! Writes in a folder the files of a `git archive`. It takes only what one has: folders, files, links and the headers of long
//! names; anything else, or a path that leaves the folder, is an error.
use std::fs::{self, OpenOptions};
use std::io::Write;

use crate::files::{join, real};
use crate::text::{from_system, path};
use crate::trouble::{Found, wrong};

const BLOCK: usize = 512;

fn text(field: &[u8]) -> String {
    from_system(field.split(|&byte| byte == 0).next().unwrap_or_default())
}

fn octal(field: &[u8]) -> Option<usize> {
    let said = text(field);
    usize::from_str_radix(said.trim_matches(' '), 8).ok()
}

/// The names of an extended header: `<length> <name>=<value>\n`, one after another.
fn extended(mut said: &[u8], name: &mut Option<String>, link: &mut Option<String>) -> Option<()> {
    while !said.is_empty() {
        let space = said.iter().position(|&byte| byte == b' ')?;
        let long: usize = std::str::from_utf8(&said[..space]).ok()?.parse().ok()?;
        let line = said.get(space + 1..long.checked_sub(1)?)?;
        let equal = line.iter().position(|&byte| byte == b'=')?;
        match &line[..equal] {
            b"path" => *name = Some(from_system(&line[equal + 1..])),
            b"linkpath" => *link = Some(from_system(&line[equal + 1..])),
            _ => {}
        }
        said = &said[long..];
    }
    Some(())
}

/// Where a file goes. Its folder is made, and no link that was written before takes it to another place.
fn place(top: &str, name: &str) -> Found<String> {
    let name = name.trim_end_matches('/');
    if name.split('/').any(|part| matches!(part, "" | "." | "..")) || cfg!(windows) && name.contains(['\\', ':']) {
        return wrong(format!("the archive has an odd path: {name}"));
    }
    let there = join(top, name);
    let folder = there.rsplit_once('/').map_or(top, |(folder, _)| folder);
    fs::create_dir_all(path(folder))?;
    if real(folder) != folder { wrong(format!("the archive has a path through a link: {name}")) } else { Ok(there) }
}

#[cfg(unix)]
fn link(to: &str, there: &str) -> Found<()> {
    Ok(std::os::unix::fs::symlink(path(to), path(there))?)
}

#[cfg(not(unix))]
fn link(_: &str, _: &str) -> Found<()> {
    wrong("the archive has a link")
}

fn file(there: &str, said: &[u8], runs: bool) -> Found<()> {
    let mut how = OpenOptions::new();
    how.write(true).create_new(true);
    #[cfg(unix)]
    std::os::unix::fs::OpenOptionsExt::mode(&mut how, if runs { 0o755 } else { 0o644 });
    #[cfg(not(unix))]
    let _ = runs;
    Ok(how.open(path(there))?.write_all(said)?)
}

/// `top` is a real path of a folder that is there.
pub fn extract(archive: &[u8], top: &str) -> Found<()> {
    let (mut left, mut name, mut to) = (archive, None, None);
    while let Some((header, rest)) = left.split_at_checked(BLOCK).filter(|(header, _)| header.iter().any(|&byte| byte != 0)) {
        let size = octal(&header[124..136]);
        let Some((said, after)) = size.and_then(|size| Some((rest.get(..size)?, rest.get(size.next_multiple_of(BLOCK)..)?)))
        else {
            return wrong("the archive is cut");
        };
        left = after;
        let prefix = text(&header[345..500]);
        let own = join(&prefix, &text(&header[..100]));
        match header[156] {
            b'g' => continue,
            b'x' if extended(said, &mut name, &mut to).is_some() => continue,
            b'5' => fs::create_dir_all(path(&place(top, &name.take().unwrap_or(own))?))?,
            b'2' => {
                let (named, to) = (to.take(), place(top, &name.take().unwrap_or(own))?);
                link(&named.unwrap_or_else(|| text(&header[157..257])), &to)?;
            }
            b'0' | 0 => {
                let runs = octal(&header[100..108]).is_some_and(|mode| mode & 0o100 != 0);
                file(&place(top, &name.take().unwrap_or(own))?, said, runs)?;
            }
            _ => return wrong("the archive has something that is no file"),
        }
        to = None;
    }
    Ok(())
}

#[cfg(all(test, unix))]
#[path = "../tests/unit/tar.rs"]
mod tests;
