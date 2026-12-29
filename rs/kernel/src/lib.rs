//! What every unit of SMFF shares: the files that a command writes, the records, the modules, what is installed, the events
//! and Git. Each file is one of `.agents/lib/` with its name; `candidate` is `git_candidate.py`.
//!
//! The Python finds its own checkout by the place of its file. A program has no such place, so who calls says it: `root` is
//! the project, and `framework` the folder whose `.agents/schemas/` is read, which for a project is the project itself.

pub mod approval;
pub mod candidate;
pub mod events;
mod git_run;
pub mod git_state;
pub mod impl_log;
pub mod inventory;
pub mod judge;
pub mod look;
pub mod optional;
pub mod pending;
pub mod python;
pub mod safe_fs;
pub mod spec_paths;
pub mod spec_text;
pub mod workflow_store;
