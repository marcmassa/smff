//! `export`, `update-*` and `inventory-adopt`. Its contract is `update.md`.
//!
//! A release is a value (`release.rs`), made from this checkout or read from a folder, and so is what an update would do to a project
//! (`plan.rs`). `export` writes the first, `update-plan` only shows the second, and `update-apply` does it (`apply.rs`), with a journal
//! (`journal.rs`) by which `update-restore` undoes it (`undo.rs`).
use std::io::{self, Write};
use std::path::Path;

use base::error::{Found, Trouble, words, wrong};
use base::files::{is_folder, real};
use base::json::{Json, Value};
use base::text::{from_os, path, quoted, shown, visible};

/// The end of what cannot go on, and why.
macro_rules! refuse {
    ($($said:tt)*) => { base::error::wrong(format!($($said)*)) };
}

mod adopt;
mod answers;
mod apply;
mod begin;
mod beside;
mod build;
mod calls;
mod data;
mod journal;
mod look;
mod manifest;
mod modules;
mod notes;
mod place;
mod plan;
mod release;
mod removal;
mod rendered;
mod rerender;
pub mod signals;
mod source;
mod turn;
mod undo;
mod write;

pub use begin::TOGETHER;
pub use source::request as program_of;

/// Whether it is a command that a version all in Rust no longer has.
pub fn retired(command: &str) -> bool {
    calls::RETIRED.split(' ').any(|name| name == command)
}

use apply::Wish;
use release::Release;

/// The exit code when the project or the release is no longer as it was shown.
const CHANGED: u8 = 3;

const RENDER: &str = "--render";
const MODULES: &str = "--modules";

enum Answer {
    Done(Vec<String>),
    /// Only to be read: nothing was done.
    Shown(Vec<String>),
    /// Nothing was changed: it is no longer what was shown. It says so.
    Changed(String),
}

/// A line for each thing that the person has to know.
fn noted(notes: Vec<String>) -> impl Iterator<Item = String> {
    notes.into_iter().map(|note| format!("note: {note}"))
}

/// It is done, with what the person has to know. A name after another, as the Python prints them.
fn said_with(mut all: Vec<(String, Value)>, notes: Vec<String>) -> Answer {
    if !notes.is_empty() {
        all.push(("notes".into(), data::list(noted(notes))));
    }
    all.sort_by(|one, two| one.0.cmp(&two.0));
    Answer::Done(vec![Value::Dict(all).to_json()])
}

/// A word of an order that a person can copy.
fn word(said: &str) -> String {
    shown(said).unwrap_or_else(|| quoted(said))
}

fn place_of(root: &Path) -> String {
    word(&from_os(root.as_os_str()))
}

/// An order for the SMFF checkout on a project.
fn order(command: &str, root: &Path, paths: &[&str]) -> String {
    let paths: String = paths.iter().map(|path| format!(" {}", word(path))).collect();
    format!("./.agents/bootstrap.sh {command} {}{paths}", place_of(root))
}

/// A name with a line break stays in its line, so that no line is false.
fn say(lines: &[String]) -> Found<()> {
    let text: String = lines.iter().map(|line| visible(line, false) + "\n").collect();
    io::stdout().write_all(text.as_bytes()).map_err(|error| Trouble::Other(format!("cannot print: {}", words(&error))))
}

#[derive(Default)]
struct Asked<'a> {
    /// The words that are no option.
    words: Vec<&'a str>,
    root: Option<&'a str>,
    /// The other options that take a value, and those that take none.
    values: Vec<(&'a str, &'a str)>,
    flags: Vec<&'a str>,
}

impl<'a> Asked<'a> {
    /// None: an option that the command does not have, twice the same, or without its value.
    fn read(args: &'a [String], valued: &[&str], flags: &[&str]) -> Option<Self> {
        let mut asked = Self::default();
        let mut args = args.iter();
        while let Some(one) = args.next() {
            let (name, given) = one.split_once('=').map_or((one.as_str(), None), |(name, value)| (name, Some(value)));
            if one == "--" {
                asked.words.extend(args.by_ref().map(String::as_str));
            } else if !one.starts_with('-') {
                asked.words.push(one);
            } else if name == "--root" || valued.contains(&name) {
                let value = given.or_else(|| args.next().map(String::as_str))?;
                match name {
                    "--root" => asked.root = Some(value),
                    _ if asked.value(name).is_some() => return None,
                    _ => asked.values.push((name, value)),
                }
            } else if flags.contains(&one.as_str()) {
                asked.flags.push(one);
            } else {
                return None;
            }
        }
        Some(asked)
    }

    fn has(&self, flag: &str) -> bool {
        self.flags.contains(&flag)
    }

    fn value(&self, name: &str) -> Option<&'a str> {
        self.values.iter().find(|(known, _)| *known == name).map(|(_, value)| *value)
    }

    /// The SMFF checkout that is asked.
    fn smff(&self) -> Found<String> {
        folder(self.root.unwrap_or("."))
    }
}

fn folder(place: &str) -> Found<String> {
    let found = real(place);
    if is_folder(&found)? { Ok(found) } else { refuse!("project directory not found: {place}") }
}

fn export(asked: &Asked, smff: &Path) -> Found<Answer> {
    // Before the work, though it is looked at again just before the first file.
    place::destination(smff, asked.words[0])?;
    let built = build::build(smff, asked.value(MODULES))?;
    let done = place::install(&built.release, smff, asked.words[0])?;
    let mut lines = vec![format!("Exported portable template to {}", done.place)];
    lines.extend(done.readme.map(|name| format!("Kept as it was: {name}")));
    if done.lines > 0 {
        lines.push(format!("Added to .gitignore: {} lines", done.lines));
    }
    if let Some(chosen) = &built.chosen {
        lines.push(format!("Modules: {}", if chosen.is_empty() { "none, the core alone".into() } else { chosen.join(", ") }));
    }
    if !built.lost.is_empty() {
        lines.push(format!("Taken out of its manifest, because they need another module: {}", built.lost.join(", ")));
    }
    Ok(Answer::Done(lines))
}

/// For `create`: a new project with these modules, in a folder that is not there. It says nothing.
pub fn export_to(smff: &Path, dest: &str, modules: &str) -> Found<()> {
    place::install(&build::build(smff, Some(modules))?.release, smff, dest).map(drop)
}

fn release_of(asked: &Asked, smff: &Path) -> Found<Release> {
    match asked.value("--release") {
        Some(place) => Release::read(&path(&folder(place)?), smff),
        None => Ok(build::build(smff, None)?.release),
    }
}

fn wish(asked: &Asked) -> Wish {
    let named = |said: &str| if said == "none" { Vec::new() } else { said.split(',').map(String::from).collect() };
    Wish { render: asked.has(RENDER), modules: asked.value(MODULES).map(named) }
}

fn update_plan(asked: &Asked, smff: &Path, root: &Path) -> Found<Answer> {
    let release = release_of(asked, smff)?;
    let looked = apply::look(root, &release, smff, &wish(asked))?;
    let refused = looked.refusals.iter().map(|why| format!("update-apply will refuse this: {why}"));
    let notes: Vec<String> = noted(refused.chain(looked.notes).collect()).collect();
    Ok(Answer::Shown(if asked.has("--json") { vec![looked.plan.json(&notes)] } else { looked.plan.lines(&notes) }))
}

/// How a command is called, and its options with a value and without one.
fn known(command: &str) -> Option<(&'static str, &'static [&'static str], &'static [&'static str])> {
    Some(match command {
        "export" => ("<dest> [--modules <name>[,<name>...] | --modules none]", &[MODULES], &[]),
        "update-plan" => (
            "<project-dir> [--render] [--modules <name>[,<name>...] | --modules none] [--release <folder>] [--json]",
            &["--release", MODULES],
            &["--json", RENDER],
        ),
        "update-apply" => (
            "<project-dir> --plan <digest>, with the --render, --modules and --release of its plan",
            &["--release", "--plan", MODULES],
            &["--json", RENDER],
        ),
        "update-restore" => (
            "<project-dir> [--id <update>] [--through <update>] [--overwrite-edits]",
            &["--id", "--through"],
            &["--overwrite-edits", "--json"],
        ),
        "update-remove" => ("<project-dir> [--plan <digest>]", &["--plan"], &["--json"]),
        "update-keep" => ("<project-dir> <path>...", &[], &["--json"]),
        "update-accept" => (
            "<project-dir> <path>... [--release <folder>] [--current <digest or absent>]",
            &["--release", "--current"],
            &["--json"],
        ),
        "update-adopt" => ("<project-dir> [--release <folder>]", &["--release"], &["--json"]),
        "inventory-adopt" => ("<exported-release-dir>", &[], &["--json"]),
        _ => return None,
    })
}

fn run(command: &str, asked: &Asked) -> Found<Answer> {
    let smff = &path(&asked.smff()?);
    if command == "export" {
        return export(asked, smff);
    }
    let (root, plan) = (&path(&folder(asked.words[0])?), asked.value("--plan"));
    let mut paths = asked.words[1..].to_vec();
    paths.sort_unstable();
    paths.dedup();
    match command {
        "update-keep" | "update-accept" if paths.is_empty() => wrong("name at least one file"),
        "update-keep" => answers::keep(root, smff, &paths),
        "update-accept" => answers::accept(root, &release_of(asked, smff)?, smff, &paths, asked.value("--current")),
        "update-adopt" => adopt::adopt(root, &release_of(asked, smff)?, smff, true),
        "inventory-adopt" => adopt::adopt(smff, &Release::read(root, smff)?, smff, false),
        "update-plan" => update_plan(asked, smff, root),
        "update-restore" => undo::restore(root, asked.has("--overwrite-edits"), asked.value("--id"), asked.value("--through")),
        "update-remove" => match plan {
            Some(digest) => removal::remove(root, smff, digest),
            None => Ok(Answer::Shown(removal::Removal::look(root, smff)?.lines(root))),
        },
        _ => match plan {
            Some(digest) => apply::apply(root, &release_of(asked, smff)?, smff, digest, &wish(asked)),
            None => wrong("it needs --plan <digest>, from an update-plan that you have read"),
        },
    }
}

/// The exit code of a command of this crate; None for another. A refusal is 1, as its contract says.
pub fn serve(command: &str, args: &[String], _running: Option<&str>) -> Option<Found<u8>> {
    let (how, valued, flags) = known(command)?;
    let whole = |asked: &Asked| matches!(&asked.words[..], [one, more @ ..] if !one.is_empty() && (more.is_empty() || how.contains("<path>")));
    let Some(asked) = Asked::read(args, valued, flags).filter(whole) else {
        let _ = writeln!(io::stderr(), "Usage: ./.agents/bootstrap.sh {command} {how}");
        return Some(Ok(2 - u8::from(command == "export")));
    };
    let (why, code) = match run(command, &asked) {
        // It is done: that nobody reads it is no failure.
        Ok(Answer::Done(lines)) => return Some(say(&lines).or(Ok(())).map(|()| 0)),
        // What it changed was given back, and said.
        Err(Trouble::Stopped(signal)) => return Some(Ok(u8::try_from(128 + signal).unwrap_or(1))),
        Ok(Answer::Shown(lines)) => match say(&lines) {
            Ok(()) => return Some(Ok(0)),
            Err(error) => (error.to_string(), 1),
        },
        Ok(Answer::Changed(why)) => (why, CHANGED),
        Err(error) => (error.to_string(), 1),
    };
    let _ = writeln!(io::stderr(), "[FAIL] {command}: {}", visible(&why, true));
    Some(Ok(code))
}
