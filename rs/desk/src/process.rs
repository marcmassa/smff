//! The processes that the panel starts: this same program, and commands that also read something of it within the same time.
use std::io::Write;
use std::process::{Command, Stdio};
use std::sync::mpsc::channel;
use std::thread;
use std::time::{Duration, Instant};

use base::error::{Found, Trouble};
pub use base::process::{Commands, LARGEST};

/// Before the words that only this program says to itself.
pub const WORD: &str = "--worker";

/// This same program, out of every project.
pub fn again(what: &str) -> std::io::Result<Command> {
    let mut command = Command::new(std::env::current_exe()?);
    command.current_dir("/").args(["panel", WORD, what]);
    Ok(command)
}

/// Those that read of a project. The panel stops them when it ends.
pub static COMMANDS: Commands = Commands::new(8);

/// What `Commands::execute` gives. It is an error too if the command ended without reading all of `input`.
pub fn execute_with_input(
    commands: &Commands,
    command: Command,
    name: &str,
    seconds: u64,
    input: Option<Vec<u8>>,
) -> Found<(bool, Vec<u8>, Vec<u8>)> {
    let Some(bytes) = input else { return commands.execute(command, name, seconds) };
    let (reads, mut writes) = std::io::pipe()?;
    let (tell, hear) = channel();
    // A helper that never reads must still be subject to the deadline.
    thread::spawn(move || {
        let _ = tell.send(writes.write_all(&bytes));
    });
    let until = Instant::now() + Duration::from_secs(seconds);
    let found = commands.execute_from(command, Stdio::from(reads), name, seconds)?;
    let late = |_| Trouble::Late(format!("{name} took more than {seconds} seconds"));
    // One that has ended closed its side, unless what it started outside its group has it.
    hear.recv_timeout(until.saturating_duration_since(Instant::now()).max(Duration::from_millis(100))).map_err(late)??;
    Ok(found)
}

#[cfg(test)]
#[path = "../tests/unit/process.rs"]
mod tests;
