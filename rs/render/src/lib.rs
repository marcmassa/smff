//! What each agent CLI reads, `init`, `detect`, `prune` and `clean`. Its contract is `setup.md`.
//!
//! A render has two halves. `adapters::plan` says all that a CLI would get, and writes nothing: `--check`, `clean` and
//! `init --apply` ask it the same. `render::render` looks at what is in the way of a plan, and only then writes it.
use std::io::{self, Write};
use std::sync::atomic::{AtomicU8, Ordering};

use base::error::{Found, Trouble, wrong};
use base::text::path;
pub use init::Shape;
use kernel::judge;

mod adapters;
mod apply;
mod check;
mod clean;
mod context;
mod disk;
pub mod door;
mod first;
mod init;
mod owned;
mod project;
mod record;
mod render;
mod roles;
mod scaffold;
mod stack;
mod template;

/// How much is said. It goes back to what it was with this value.
struct Quiet(u8);

static QUIET: AtomicU8 = AtomicU8::new(0);
/// Inside `init --apply` a render and a `clean` say only what moved or stayed: it is a report that an agent reads.
const SHORT: u8 = 1;
/// Inside an update, whose output is its own.
const WARNINGS: u8 = 2;
const NOTHING: u8 = 3;

impl Quiet {
    fn new(level: u8) -> Self {
        Self(QUIET.swap(level, Ordering::Relaxed))
    }
}

impl Drop for Quiet {
    fn drop(&mut self) {
        QUIET.store(self.0, Ordering::Relaxed);
    }
}

/// A line for the person. That nobody reads it any more does not stop a render.
fn say(line: &str) {
    let start = line.trim_start();
    let told = start.starts_with("moved: ")
        || start.starts_with("kept: ") && (line.contains(" (changed") || line.contains(" (it cannot"));
    let quiet = QUIET.load(Ordering::Relaxed);
    if quiet > SHORT || quiet == SHORT && !told {
        return;
    }
    let _ = writeln!(io::stdout(), "{}", base::text::visible(line, true));
}

fn warn(line: &str) {
    if QUIET.load(Ordering::Relaxed) == NOTHING {
        return;
    }
    let _ = writeln!(io::stderr(), "{}", base::text::visible(line, true));
}

/// The project of `--root`, and the other words.
fn options(args: &[String]) -> Found<(String, Vec<&str>)> {
    let (mut root, mut rest) = (String::from("."), Vec::new());
    let mut args = args.iter();
    while let Some(one) = args.next() {
        if let Some(place) = one.strip_prefix("--root=") {
            root = place.into();
        } else if one == "--root" {
            let Some(place) = args.next() else { return wrong("--root needs a folder") };
            root.clone_from(place);
        } else {
            rest.push(one.as_str());
        }
    }
    Ok((root, rest))
}

/// The project of `--root`, and the names that are not empty.
fn names(args: &[String]) -> Found<(String, Vec<&str>)> {
    let (root, rest) = options(args)?;
    Ok((root, rest.into_iter().filter(|name| !name.is_empty()).collect()))
}

/// The options that a command does not have are said, and change nothing.
fn alone(rest: &[&str]) {
    if !rest.is_empty() {
        warn(&format!("WARN: not used, for this command does not have it: {}", rest.join(" ")));
    }
}

/// What writes in a project does it in its turn, and never while an update of it is not finished (R10): then it says the same as the
/// gates, with their exit code.
fn turn(root: &str, work: impl FnOnce(&disk::Lock) -> Found<u8>) -> Found<u8> {
    let lock = disk::lock(root)?;
    match judge::whole(&path(&lock.place)) {
        Ok(()) => work(&lock),
        Err(error) => {
            warn(error.said());
            Ok(2)
        }
    }
}

fn one(cli: &str, args: &[String]) -> Found<u8> {
    let (root, mut rest) = options(args)?;
    let many = rest.len();
    rest.retain(|word| *word != "--check");
    alone(&rest);
    if rest.len() < many {
        return check::check(&root, &[cli]);
    }
    turn(&root, |lock| render::render(lock, cli).map(|()| 0))
}

fn orphans(args: &[String]) -> Found<u8> {
    let (root, rest) = options(args)?;
    alone(&rest);
    scaffold::orphans(&project::Project::open(&root)?)?.into_iter().for_each(say);
    Ok(0)
}

/// For `check.sh`: every CLI that is here, and whether any of them has drift or cannot be looked at. It says what it finds.
pub fn drift(root: &str) -> Found<(Vec<String>, bool)> {
    check::looked(root, &[], false)
}

/// For `check.sh`: the roles of SMFF that are in no list of the manifest.
pub fn roles_in_no_list(root: &str) -> Found<Vec<&'static str>> {
    scaffold::orphans(&project::Project::open(root)?)
}

/// For `check.sh`: what `init --validate` looks at.
pub fn shape(root: &str) -> Found<Shape> {
    init::shape(&project::Project::open(root)?, &[])
}

fn prune(args: &[String]) -> Found<u8> {
    let (root, rest) = options(args)?;
    alone(&rest);
    turn(&root, |lock| {
        let found = scaffold::prune(&project::Project::open(&lock.place)?)?;
        if found.0.is_empty() && found.1.is_empty() {
            say("No role of SMFF is out of the manifest: nothing to delete.");
        }
        scaffold::say_pruned(&found);
        Ok(0)
    })
}

/// The exit code of a command of this crate; None for one that it does not have. A refusal is 1, as its contract says. `running`
/// is the digest of the source of this program.
pub fn serve(command: &str, args: &[String], _running: Option<&str>) -> Option<Found<u8>> {
    let done = match command {
        "opencode" | "gemini-cli" | "claude-code" | "cursor" | "codex" | "antigravity" => one(command, args),
        "--check" => names(args).and_then(|(root, clis)| check::check(&root, &clis)),
        "clean" => names(args).and_then(|(root, words)| turn(&root, |lock| clean::clean(lock, &words))),
        "--all" => options(args).and_then(|(root, words)| turn(&root, |lock| first::all(lock, &words))),
        "init" => options(args).and_then(|(root, words)| init::init(&root, &words)),
        "detect" | "--detect" => options(args).and_then(|(root, words)| first::detect(&root, &words)),
        "prune" => prune(args),
        "--list-orphans" => orphans(args),
        _ => return None,
    };
    Some(match done {
        Err(error) if !matches!(error, Trouble::Stopped(_)) => {
            warn(&format!("ERROR: {error}"));
            Ok(1)
        }
        done => done,
    })
}
