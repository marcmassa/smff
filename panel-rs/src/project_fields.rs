//! Fields of /data that can change without changing the project's stamp.
use crate::files::{is_file, join};
use crate::raw::Raw;

/// A failing result counts too. The queue and the current worktree do not decide this.
pub fn checks(root: &str, raw: &Raw) -> Option<bool> {
    let main = raw.main.as_ref()?;
    let tip = &raw.branches.iter().find(|branch| &branch.name == main)?.tip;
    if tip.is_empty() || !is_file(&join(root, ".agents/lib/verify.py")) {
        return None;
    }
    Some(raw.verifications.results.iter().any(|result| &result.commit == tip))
}
