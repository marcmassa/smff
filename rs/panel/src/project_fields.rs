//! Fields of /data that can change without changing the project's stamp.
use crate::files::{is_file, join};
use crate::raw::Raw;

/// A failing result counts too, and one of some zones does not. The queue and the current worktree do not decide this.
pub fn checks(root: &str, raw: &Raw) -> Option<bool> {
    let main = raw.main.as_ref()?;
    let tip = &raw.branches.iter().find(|branch| &branch.name == main)?.tip;
    // A project of before has `factory` in a file of its own.
    let has = crate::catalogue::of_program(root, Some("factory"))? || is_file(&join(root, ".agents/lib/verify.py"));
    if tip.is_empty() || !has {
        return None;
    }
    Some(raw.verifications.results.iter().any(|one| &one.commit == tip && one.result != "zones"))
}
