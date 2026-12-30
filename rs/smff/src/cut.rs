//! While an update of a project is cut, only what ends it and what says what there is work in it (R10, E8 of `entry.md`). It is asked
//! here once, before any command. Those that write ask it again in their turn, for an update can begin meanwhile.
use std::io::{self, Write};

use base::text::path;
use kernel::judge;

use crate::entries::CLASSES;

const WORK: [&str; 5] = ["update-restore", "help", "--help", "-h", "version"];

fn has(args: &[String], flag: &str) -> bool {
    args.iter().any(|arg| arg.len() > 3 && flag.starts_with(arg.split('=').next().unwrap_or(arg)))
}

/// Whether an edit is told by a CLI that reads JSON.
pub fn replies(args: &[String]) -> bool {
    has(args, "--reply-json")
}

/// Steps of a run that began before, which have to end what it started; and `proof-run`, which first takes a pass away (`enter`).
/// An order can always be stopped (D10): the words that begin one do not go with `--stop`.
fn later(command: &str, args: &[String]) -> bool {
    matches!(command, "check-worker" | "proof-run")
        || command == "order" && args.first().is_some_and(|first| first.starts_with("--step="))
        || command == "order" && args.iter().any(|arg| arg == "--stop" || arg.starts_with("--stop="))
}

/// Every project that the words name. One that takes the last `--root` and one that takes the first are both right.
fn roots<'a>(command: &str, args: &'a [String]) -> Vec<&'a str> {
    let mut found = Vec::new();
    let mut args = args.iter().map(String::as_str).take_while(|word| *word != "--");
    while let Some(word) = args.next() {
        let (name, value) = word.split_once('=').map_or((word, None), |(name, value)| (name, Some(value)));
        if name == "--root" || matches!((command, name), ("order", "--folder") | ("report", "--project")) {
            found.extend(value.or_else(|| args.next()));
        }
    }
    if found.is_empty() { vec!["."] } else { found }
}

/// The exit code of a command that does not work now. A hook bothers nobody (E4).
pub fn refused(command: &str, args: &[String]) -> Option<u8> {
    if !CLASSES.iter().any(|(name, ..)| *name == command) || WORK.contains(&command) || later(command, args) {
        return None;
    }
    // The order that solves it is given in another folder, so it names the whole path.
    let place = |root| std::path::absolute(path(root)).unwrap_or_else(|_| path(root));
    let why = roots(command, args).into_iter().find_map(|root| judge::whole(&place(root)).err())?;
    if command == "on-agent" {
        return Some(0);
    }
    let _ = writeln!(io::stderr(), "{}", why.said());
    match command {
        "on-run-end" => Some(0),
        "on-edit" if replies(args) => {
            let _ = writeln!(io::stdout(), "{{}}");
            Some(0)
        }
        // By a CLI, as a hook: it is said, and it is no error.
        "on-edit" if has(args, "--hook-input") => Some(0),
        _ => Some(2),
    }
}
