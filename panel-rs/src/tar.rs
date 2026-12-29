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
mod tests {
    use super::*;
    use crate::text::from_os;
    use std::process::Command;

    /// A folder of its own, that goes with it.
    struct Folder(String);

    impl Folder {
        fn new(name: &str) -> Self {
            let there = format!("{}/smff-tar-{name}-{}", real(&from_os(std::env::temp_dir().as_os_str())), std::process::id());
            fs::create_dir_all(&there).unwrap();
            Folder(there)
        }
    }

    impl Drop for Folder {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    /// A header with a name, a kind, a link and a size.
    fn header(name: &str, kind: u8, to: &str, size: usize) -> Vec<u8> {
        let mut found = vec![0; BLOCK];
        found[..name.len()].copy_from_slice(name.as_bytes());
        found[124..135].copy_from_slice(format!("{size:011o}").as_bytes());
        found[156] = kind;
        found[157..157 + to.len()].copy_from_slice(to.as_bytes());
        found
    }

    #[test]
    fn what_git_archives_is_written_as_it_was() {
        let (from, to) = (Folder::new("from"), Folder::new("to"));
        let long = format!("{}/{}", "a".repeat(120), "b".repeat(130));
        let script = format!(
            "cd '{}' && git init -q && mkdir -p '{}' && echo long > '{long}' && printf x > run && chmod +x run && ln -s '{long}' link && \
             git add -A && tree=$(git write-tree) && git archive --format=tar $tree > .git/a.tar",
            from.0,
            "a".repeat(120)
        );
        assert!(Command::new("sh").args(["-c", &script]).status().unwrap().success());
        extract(&fs::read(format!("{}/.git/a.tar", from.0)).unwrap(), &to.0).unwrap();
        assert_eq!(fs::read(format!("{}/{long}", to.0)).unwrap(), b"long\n");
        assert_eq!(fs::read(format!("{}/link", to.0)).unwrap(), b"long\n");
        let mode = std::os::unix::fs::MetadataExt::mode(&fs::metadata(format!("{}/run", to.0)).unwrap());
        assert_eq!(mode & 0o100, 0o100);
    }

    #[test]
    fn nothing_is_written_out_of_the_folder() {
        let to = Folder::new("out");
        for name in ["../x", "/x", "a/../../x", "a//b"] {
            assert!(extract(&header(name, b'0', "", 0), &to.0).is_err(), "{name}");
        }
        let through = [header("a", b'2', "/tmp", 0), header("a/smff-odd", b'0', "", 0)].concat();
        assert!(extract(&through, &to.0).is_err());
        assert!(extract(&header("b", b'0', "", 9), &to.0).is_err() && extract(&header("c", b'3', "", 0), &to.0).is_err());
        assert!(extract(&header("d", b'0', "", usize::pow(8, 11) - 1), &to.0).is_err());
    }
}
