//! What git says of a project: its branches, its worktrees and its history, and what its texts say.
pub use base::{chars, error, text};
pub use desk::files;
use desk::{bridge, order_guard, process, record, sync, trouble};

pub mod git;
pub mod history;
pub mod panel_git;
pub mod patterns;
pub mod refs;
