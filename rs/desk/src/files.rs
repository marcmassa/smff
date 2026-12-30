//! The files of a project, as `base::files` reads them: no link leaves the project and none is waited for. Here, what only the
//! panel asks: texts that are cut, and looks where a file that cannot be seen counts as one that is not there.
use std::io::Read;

use crate::error::{Found, wrong};
use crate::text::{cut, decoded, from_os, lines, squeezed};
use base::files as shared;
pub use shared::{
    ENTRIES, LIST, MANIFEST, Mark, blocked, entries, inside, join, load, mark_of, open, plain_path, read_bytes, real, word,
};

/// Bytes of a text.
pub const TEXT: u64 = 1_000_000;
/// Characters of a line of a text.
const LINE: usize = 600;

/// The last part of a path.
pub fn base_name(place: &str) -> &str {
    place.rsplit('/').next().unwrap_or(place)
}

/// `os.path.expanduser`, for the person of this process.
pub fn at_home(name: &str) -> String {
    match name.strip_prefix('~') {
        Some(rest) if rest.is_empty() || rest.starts_with('/') => {
            let home = std::env::home_dir().map(|home| from_os(home.as_os_str())).unwrap_or_default();
            format!("{}{rest}", home.trim_end_matches('/'))
        }
        _ => name.into(),
    }
}

pub fn prefix(place: &str, length: u64, folders: &[String]) -> Found<Vec<u8>> {
    let mut said = Vec::new();
    open(place, folders)?.take(length).read_to_end(&mut said)?;
    Ok(said)
}

/// A text that is no longer than `TEXT`.
pub fn check_size(said: Vec<u8>) -> Found<Vec<u8>> {
    if said.len() as u64 > TEXT { wrong("it is larger than 1 MB") } else { Ok(said) }
}

/// A text with its lines cut and without repeated spaces, so that no line takes long to look at.
pub fn text_of(place: &str, folders: &[String]) -> Found<String> {
    let said = read_bytes(place, TEXT, folders)?;
    let kept: Vec<String> = lines(&decoded(&said)).map(|line| squeezed(cut(line, LINE))).collect();
    Ok(kept.join("\n"))
}

pub fn mark(place: &str) -> Mark {
    shared::mark(place).unwrap_or_default()
}

pub fn is_file(place: &str) -> bool {
    shared::is_file(place).unwrap_or_default()
}

pub fn is_folder(place: &str) -> bool {
    shared::is_folder(place).unwrap_or_default()
}

/// Whether its disk answers.
pub fn responds(root: &str) -> bool {
    let own = root.to_string();
    crate::sync::within(root, 2, move || is_folder(&own)).is_ok()
}

pub fn is_link(place: &str) -> bool {
    shared::is_link(place).unwrap_or_default()
}

/// Even a link that leads nowhere is there.
pub fn is_there(place: &str) -> bool {
    shared::is_there(place).unwrap_or_default()
}
