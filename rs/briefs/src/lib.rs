//! What an agent reads to begin: the briefs, `next-phase`, `spec-check`, `approvals`, `trace`, `archive-log`.
//!
//! **Empty:** nothing of this is written yet, and Python serves it. A later part of the migration fills it.

/// The exit code of a command of this crate; None for any other.
pub fn serve(_command: &str, _args: &[String]) -> Option<u8> {
    None
}
