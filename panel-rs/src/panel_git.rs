//! Concurrency, cancellation and cache location for the panel's Git reads.
use std::path::PathBuf;
use std::process::Command;

use crate::error::{Found, wrong};
use crate::process::Commands;
pub use crate::process::LARGEST;

pub(crate) static COMMANDS: Commands = Commands::new(8);

pub fn stop() {
    COMMANDS.stop();
}

pub fn execute(command: Command, name: &str, seconds: u64) -> Found<(bool, Vec<u8>, Vec<u8>)> {
    COMMANDS.execute(command, name, seconds)
}

pub fn notes() -> Found<PathBuf> {
    let Some(cache) = std::env::var_os("XDG_CACHE_HOME")
        .filter(|s| !s.is_empty())
        .map(PathBuf::from)
        .or_else(|| std::env::home_dir().map(|path| path.join(".cache")))
    else {
        return wrong("cannot locate order notes");
    };
    Ok(cache.join("harness-verify/runs"))
}

pub fn run(root: &str, args: &[&str]) -> Found<Vec<u8>> {
    let paths = crate::bridge::listed_paths(root, &[])?;
    crate::git::run_with_path(&COMMANDS, &notes()?, root, args, Some(&paths))
}

pub fn change_status(root: &str) -> Found<Vec<u8>> {
    let paths = crate::bridge::listed_paths(root, &[])?;
    crate::git::change_status(&COMMANDS, &notes()?, root, &paths)
}
