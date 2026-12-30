//! The shell of the gates: `check.sh`, the hooks, pre-commit and the limit of tokens. Of it, `zones` is written: which suites
//! a change needs. Python serves the rest until a later part of the migration.
use std::io::{self, Write};
use std::path::Path;

mod zones;

/// The exit code of a command of this crate; None for any other.
pub fn serve(command: &str, args: &[String]) -> Option<u8> {
    if command == "zones" { Some(zones(args)) } else { None }
}

fn zones(args: &[String]) -> u8 {
    match args {
        // Who asks runs every suite when this is not whole.
        [flag, root, base] if flag == "--root" => {
            u8::from(writeln!(io::stdout(), "{}", zones::answer(Path::new(root), base)).is_err())
        }
        _ => {
            let _ = writeln!(io::stderr(), "Usage: smff zones --root <folder> <commit>");
            2
        }
    }
}
