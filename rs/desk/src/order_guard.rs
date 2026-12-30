//! The notes of the orders, for a page that looks at any project: the folder of Git can be a link, and its settings are not looked at.
use std::collections::HashSet;
use std::path::{Path, PathBuf};

use base::error::Found;
use base::order_guard::{self as shared, pointer};
pub use shared::{notes, pending};

fn common(git: &Path) -> Found<PathBuf> {
    let mut common = if git.is_dir() { git.to_owned() } else { pointer(git, "gitdir: ")? };
    let file = common.join("commondir");
    if file.try_exists()? {
        common = pointer(&file, "")?;
    }
    Ok(base::text::path(&base::files::real(&base::text::from_os(common.as_os_str()))))
}

pub fn copies(root: &str) -> Found<HashSet<PathBuf>> {
    shared::copies(root, common)
}

pub fn check(dir: &Path, root: &str, records: &[String]) -> Found<()> {
    shared::check_listed(dir, root, records, shared::listed(dir)?, common, Err)
}
