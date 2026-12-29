//! The checks of a project: `check.sh`, `on-edit`, `phase-checks`, `suggest-checks`. It declares who decides what runs, and has the simple answer.
//!
//! **Empty:** nothing of this is written yet, and Python serves it. A later part of the migration fills it.

/// The exit code of a command of this crate; None for any other.
pub fn serve(_command: &str, _args: &[String]) -> Option<u8> {
    None
}
