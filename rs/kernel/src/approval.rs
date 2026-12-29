//! `approval.py`: the digests that an approval of a spec is bound to.
use std::fs;
use std::path::Path;

use base::digest::sha256;
use base::error::Found;

use crate::python::os_error;

/// Of the bytes of `requirements.md` and `design.md`; the tasks are not in it.
pub fn spec_digest(requirements: &[u8], design: &[u8]) -> String {
    let mut framed = b"harness-sdd-spec-v1\0".to_vec();
    for content in [requirements, design] {
        framed.extend_from_slice(&(content.len() as u64).to_be_bytes());
        framed.extend_from_slice(content);
    }
    sha256(&framed)
}

pub fn digest_from_spec_dir(folder: &Path) -> Found<String> {
    let read = |name: &str| {
        let path = folder.join(name);
        fs::read(&path).map_err(|error| os_error(&error, &path))
    };
    Ok(spec_digest(&read("requirements.md")?, &read("design.md")?))
}

/// CHECKBOX_MARKER works on bytes. Only LF starts another line, and the optional mark consumes at most one byte.
fn marker(line: &[u8]) -> Option<std::ops::Range<usize>> {
    let space = |b: &u8| matches!(b, b' ' | b'\t');
    let mut at = line.iter().take_while(|b| space(b)).count();
    match line.get(at)? {
        b'-' | b'*' | b'+' => at += 1,
        b'0'..=b'9' => {
            at += line[at..].iter().take_while(|b| b.is_ascii_digit()).count();
            if !matches!(line.get(at), Some(b'.' | b')')) {
                return None;
            }
            at += 1;
        }
        _ => {}
    }
    at += line[at..].iter().take_while(|b| space(b)).count();
    if line.get(at)? != &b'[' {
        return None;
    }
    let start = at + 1;
    for end in [start + 1, start] {
        if line.get(end) == Some(&b']') && line.get(end + 1) != Some(&b'(') {
            return Some(start..end);
        }
    }
    None
}

/// Of tasks.md with its marks blank, so that only the progress is free to change.
pub fn task_structure_digest(tasks: &[u8]) -> String {
    let mut framed = b"harness-sdd-tasks-v1\0".to_vec();
    for line in tasks.split_inclusive(|&byte| byte == b'\n') {
        if let Some(mark) = marker(line) {
            framed.extend_from_slice(&line[..mark.start]);
            framed.push(b' ');
            framed.extend_from_slice(&line[mark.end..]);
        } else {
            framed.extend_from_slice(line);
        }
    }
    sha256(&framed)
}

#[cfg(test)]
#[path = "../tests/unit/approval.rs"]
mod tests;
