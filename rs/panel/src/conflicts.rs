//! Why an inventory conflict is shown and which choices can be offered.
use super::{Entry, Inventory};
use crate::files::join;
use crate::record::record;
use crate::text::{path, visible};

record! {
    Conflict { path: String, shown: String, reason: String, take: bool, keep: bool }
}

pub(super) fn obstruction(root: &str, relative: &str) -> &'static str {
    let mut here = root.to_string();
    let mut parts = relative.split('/').peekable();
    while let Some(part) = parts.next() {
        here = join(&here, part);
        let Ok(meta) = path(&here).symlink_metadata() else { break };
        if meta.is_symlink() {
            return "symlink in path";
        }
        if parts.peek().is_some() && !meta.is_dir() {
            return "parent is not a directory";
        }
    }
    "not a regular file"
}

impl Conflict {
    pub(super) fn of(
        relative: &str,
        installed: &Inventory,
        new: Option<&Entry>,
        present: bool,
        blocked: Option<&str>,
        omitted: Option<&str>,
    ) -> Self {
        let old = installed.files.get(relative);
        let reason = match (blocked, omitted, new, present, old) {
            (Some(why), ..) => why.into(),
            (_, Some(module), ..) => format!("module {module} not selected"),
            (_, _, None, ..) => "no longer shipped, but changed locally".into(),
            (_, _, _, false, _) => "deleted locally".into(),
            (_, _, _, _, None) => "a file of the project occupies this path".into(),
            (_, _, _, _, Some(old)) if old.sha256.is_none() => {
                if old.accepted.is_some() { "changed after it was accepted" } else { "uncertain baseline (legacy adoption)" }
                    .into()
            }
            _ => "changed locally".into(),
        };
        Self {
            path: relative.into(),
            shown: visible(relative, false),
            reason,
            take: blocked.is_none() && new.is_some_and(|entry| entry.sha256.is_some()),
            keep: old.is_some() || installed.conflicts.contains(relative),
        }
    }
}
