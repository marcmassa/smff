//! What `check.sh` looks at, the size limit before a commit, the runner of hooks and `sync-skills`; and `zones`: which suites a
//! change needs.
use std::io::{self, Write};
use std::path::Path;

use base::error::Found;

mod check;
mod pre_commit;
mod run_hooks;
mod skills;
mod zones;

/// `check`, `pre-commit`, `run-hooks` and `sync-skills`: None for one that is not written yet. `running` is the digest of the source
/// of this program. An error is printed there, and the exit code is 2.
pub fn serve(command: &str, args: &[String], running: Option<&str>) -> Option<Found<u8>> {
    match command {
        "check" => Some(check::main(args, running)),
        "pre-commit" => Some(pre_commit::run(args, running)),
        "run-hooks" => Some(run_hooks::run(args, running)),
        "sync-skills" => Some(skills::run(args, running)),
        _ => None,
    }
}

/// `zones`, which the program that ships has too.
pub fn zones(args: &[String]) -> u8 {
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
