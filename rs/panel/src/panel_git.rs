//! Concurrency, cancellation and cache location for the panel's Git reads.
use std::process::Command;

use crate::error::Found;
pub use crate::order_guard::notes;
use crate::process::COMMANDS;
pub use crate::process::LARGEST;

pub fn stop() {
    COMMANDS.stop();
}

pub fn execute(command: Command, name: &str, seconds: u64) -> Found<(bool, Vec<u8>, Vec<u8>)> {
    COMMANDS.execute(command, name, seconds)
}

pub fn run(root: &str, args: &[&str]) -> Found<Vec<u8>> {
    let paths = crate::bridge::listed_paths(root, &[])?;
    crate::git::run(&COMMANDS, &notes()?, root, args, Some(&paths))
}

pub fn change_status(root: &str) -> Found<Vec<u8>> {
    let paths = crate::bridge::listed_paths(root, &[])?;
    crate::git::change_status(&COMMANDS, &notes()?, root, &paths)
}
