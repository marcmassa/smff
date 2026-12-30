//! Expand globs one directory at a time without ever entering a link or the digest tree.
use std::collections::BTreeSet;
use std::ffi::OsStr;
use std::io;
use std::os::unix::ffi::OsStrExt;
use std::path::Path;

use base::error::{Found, Trouble, wrong};
use base::text::{from_os, path, utf8};
use kernel::safe_fs::{self, Name};
use rustix::fs::{self, AtFlags, Dir, FileType};

fn generated(name: &str) -> bool {
    name.split('/').next().is_some_and(|s| s.eq_ignore_ascii_case("progress"))
        && name.split('/').nth(1).is_some_and(|s| s.eq_ignore_ascii_case("digest"))
}

pub(super) fn target(source: &Name) -> Found<Name> {
    let relative = source.as_str();
    if generated(relative)
        || relative.chars().any(|c| c.is_control() || c.is_whitespace() && c != ' ')
        || utf8(relative).is_none()
    {
        return wrong(format!("invalid digest source: {relative}"));
    }
    let rest = relative.strip_prefix("progress/").unwrap_or(relative);
    Name::new(&format!("progress/digest/{rest}"))
}

pub(super) fn named(root: &Path, word: &str) -> Found<Name> {
    let file = path(word);
    if file.is_relative() {
        return Name::new(word);
    }
    // Only resolve the project itself. Resolving the file would make a link look like an ordinary source.
    let root_real = root.canonicalize()?;
    let relative = file
        .strip_prefix(std::path::absolute(root)?)
        .or_else(|_| file.strip_prefix(root_real))
        .map_err(|_| Trouble::Other(format!("{word} must be inside the project")))?;
    Name::new(&from_os(relative.as_os_str()))
}

fn in_class(set: &str, ch: char) -> bool {
    let mut chars = set.strip_prefix('!').unwrap_or(set).chars();
    let mut hit = false;
    while let Some(first) = chars.next() {
        if let Some(tail) = chars.as_str().strip_prefix('-')
            && let Some(last) = tail.chars().next()
        {
            hit |= (first..=last).contains(&ch);
            chars = tail[last.len_utf8()..].chars();
        } else {
            hit |= first == ch;
        }
    }
    hit != set.starts_with('!')
}

fn token(pattern: &str, ch: char) -> Option<&str> {
    if let Some(rest) = pattern.strip_prefix('[')
        && let Some((set, after)) = rest.split_once(']')
        && !set.is_empty()
    {
        return in_class(set, ch).then_some(after);
    }
    pattern.strip_prefix('?').or_else(|| pattern.strip_prefix(ch))
}

// Only the most recent star can need another character. Never backtrack through combinations of stars.
fn matches(mut pattern: &str, mut name: &str) -> bool {
    let mut star = None;
    while let Some(ch) = name.chars().next() {
        if let Some(p) = pattern.strip_prefix('*') {
            pattern = p;
            star = Some((pattern, name));
        } else if let Some(p) = token(pattern, ch) {
            pattern = p;
            name = &name[ch.len_utf8()..];
        } else if let Some((p, start)) = star {
            let Some(first) = start.chars().next() else { return false };
            pattern = p;
            name = &start[first.len_utf8()..];
            star = Some((pattern, name));
        } else {
            return false;
        }
    }
    pattern.trim_matches('*').is_empty()
}

pub(super) fn find(root: &Path, globs: &[Name]) -> Found<Vec<Name>> {
    let mut found = BTreeSet::new();
    for glob in globs {
        let parts = glob.parts().collect::<Vec<_>>();
        let mut stack = vec![(String::new(), 0)];
        let mut visited = BTreeSet::new();
        while let Some((prefix, at)) = stack.pop() {
            if !visited.insert((prefix.clone(), at)) {
                continue;
            }
            let recursive = parts[at] == "**";
            let last = at + 1 == parts.len();
            if recursive && !last {
                stack.push((prefix.clone(), at + 1));
            }
            let pattern = Name::new(&format!("{prefix}{}", parts[at]))?;
            let (folder, _) = safe_fs::folder_of(root, &pattern, false)?;
            for entry in Dir::read_from(&folder).map_err(io::Error::from)? {
                let entry = entry.map_err(io::Error::from)?;
                let raw = OsStr::from_bytes(entry.file_name().to_bytes());
                let name = from_os(raw);
                if matches!(name.as_str(), "." | "..") || !matches(parts[at], &name) {
                    continue;
                }
                let relative = format!("{prefix}{name}");
                if generated(&relative) {
                    continue;
                }
                let stat = fs::statat(&folder, raw, AtFlags::SYMLINK_NOFOLLOW).map_err(io::Error::from)?;
                match FileType::from_raw_mode(stat.st_mode) {
                    FileType::RegularFile if last => {
                        found.insert(Name::new(&relative)?);
                    }
                    FileType::Directory if recursive || !last => {
                        stack.push((format!("{relative}/"), if recursive { at } else { at + 1 }))
                    }
                    _ => (),
                }
            }
        }
    }
    Ok(found.into_iter().collect())
}
