//! What a folder is, the projects under one, and what `orders` and `create` read of a project too: a file and its mark (`files`), what
//! Git would run there (`git`), and the list of projects of the panel (`list`, `leave`).
//!
//! A project is not trusted, and its disk may not answer. So `looks` starts this same program again, as `worker`, in a group of its
//! own that is killed at its limit: only that one touches the folder.
//!
//! **Empty:** of commands: none is its own.

pub mod files;
mod folder;
pub mod git;
mod hide;
pub mod leave;
pub mod list;
pub mod looks;
mod notes;
mod patience;
mod place;
mod repository;
mod search;
mod told;
mod values;
pub mod worker;
pub mod workers;

/// The exit code of a command of this crate; None for any other.
pub fn serve(_command: &str, _args: &[String]) -> Option<u8> {
    None
}
