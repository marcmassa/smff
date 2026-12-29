//! The states of a feature: `workflow-*` and `spec-digest`. It declares two questions, that `factory` and `team` answer.
//!
//! **Empty:** nothing of this is written yet, and Python serves it. A later part of the migration fills it.

/// The exit code of a command of this crate; None for any other.
pub fn serve(_command: &str, _args: &[String]) -> Option<u8> {
    None
}
