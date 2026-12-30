//! Entry checks, before a command can change the project. See entry.md.
use std::io::{self, Write};
use std::path::{Path, PathBuf};

use base::error::{Found, Trouble, wrong};
use base::text::{path, quoted, utf8, visible};
use kernel::{inventory, judge, look, optional};

mod help;
mod modules;

fn root(command: &str, args: &[String]) -> Found<PathBuf> {
    let (mut place, mut project) = (None, None);
    let short = matches!(command, "verify" | "integrate" | "phase-checks" | "project-checks");
    let mut words = args.iter().map(String::as_str);
    while let Some(word) = words.next() {
        let (key, value) = word.split_once('=').map_or((word, None), |(key, value)| (key, Some(value)));
        let slot = if key == "--root" || short && key.len() > 2 && "--root".starts_with(key) {
            &mut place
        } else if key == "--project" && command == "report" {
            &mut project
        } else if word == "--" && matches!(command, "report" | "verify" | "integrate") {
            break;
        } else {
            continue;
        };
        let Some(folder) = value.or_else(|| words.next()).filter(|s| !s.is_empty()) else {
            return wrong(format!("{key} needs a folder"));
        };
        if slot.replace(folder).is_some() {
            return wrong(format!("give {key} only once"));
        }
    }
    Ok(path(project.or(place).unwrap_or(".")))
}

fn versions(error: Trouble, code: u8) -> Found<u8> {
    writeln!(io::stderr(), "[FAIL] versions: {}", visible(error.said(), false))?;
    Ok(code)
}

fn version(args: &[String]) -> Found<u8> {
    let here = root("version", args)?;
    match inventory::describe(&here, &here) {
        Ok(report) => {
            writeln!(io::stdout(), "{}", visible(&report, true))?;
            Ok(0)
        }
        Err(error) => versions(error, 1),
    }
}

enum Access {
    Read,
    ReadModule,
    Write,
}

// A folder, title or file can itself be named after a flag. Exclude such values before
// deciding that a normally writing command is only asking to read.
fn flag(command: &str, args: &[String], wanted: &str) -> bool {
    let mut words = args.iter().map(String::as_str);
    while let Some(word) = words.next() {
        if word == wanted {
            return true;
        }
        if word == "--" && command == "report" {
            break;
        }
        if word == "--root"
            || match command {
                "digest" => word == "--file",
                "init" => matches!(word, "--clis" | "--implementer" | "--add"),
                "review-brief" => matches!(word, "--feature-id" | "--workdir" | "--lens"),
                "trace" => matches!(word, "--feature-id" | "--workdir" | "--base"),
                "report" => word.starts_with("--") && !word.contains('=') && word != "--wait",
                _ => false,
            }
        {
            words.next();
        }
    }
    false
}

/// Core readers can inspect even a broken installation. A reader supplied by a module still
/// needs that module. Treat a new command as a writer until it declares otherwise.
fn access(command: &str, args: &[String]) -> Access {
    use Access::*;
    let has = |word| flag(command, args, word);
    match command {
        "brief" | "phase-brief" | "approvals" | "suggest-checks" | "detect" | "--detect" | "--check" | "--list-orphans"
        | "pre-commit" => Read,
        cli if help::cli(cli) && has("--check") => Read,
        "trace" if !has("--write") => Read,
        // A normal review-brief or spec-check can write to the activity log.
        "review-brief" if has("--lenses") => Read,
        "init" if !has("--apply") || has("--dry-run") => Read,
        "update-plan" => ReadModule,
        "update-remove" if !args.iter().any(|arg| arg.split('=').next() == Some("--plan")) => ReadModule,
        "digest" | "order" | "report" if has("--help") || has("-h") => ReadModule,
        "digest" if has("--check") => ReadModule,
        "report" if args.iter().take_while(|arg| *arg != "--").any(|arg| arg.split('=').next() == Some("--read-answer")) => {
            ReadModule
        }
        "changes" if !args.iter().any(|arg| matches!(arg.split('=').next(), Some("--save" | "--say" | "--solve" | "--ask"))) => {
            ReadModule
        }
        _ => Write,
    }
}

fn formats(root: &Path) -> Found<()> {
    inventory::check_manifest(root, root)?;
    inventory::load(root, root)?;
    Ok(())
}

fn retired(command: &str) -> Found<u8> {
    let remedy = if command.starts_with("workflow-") {
        "stay on the last version with team support if you still need it"
    } else {
        "run ./.agents/bootstrap.sh help to see the available commands"
    };
    writeln!(io::stderr(), "{} was retired. {remedy}.", quoted(command))?;
    Ok(1)
}

/// Some commands use a positional project instead of --root. The arguments of check-turn are
/// the command it starts, so an option there can never choose the project.
fn project(command: &str, args: &[String]) -> Found<PathBuf> {
    match (command, args) {
        ("proof-run", [_, place, ..]) => Ok(path(place)),
        ("check-turn", _) => Ok(".".into()),
        // The workflow and hook parsers take only the launcher's leading --root.
        ("run-hooks" | "sync-skills" | "pre-commit" | "spec-digest", _) => leading_root(command, args),
        _ if command.starts_with("workflow-") => leading_root(command, args),
        // The first is the SMFF that has the command. A second one is the project of the panel.
        ("create" | "panel", _) => leading_root(command, args),
        _ => root(command, args),
    }
}

fn leading_root(command: &str, args: &[String]) -> Found<PathBuf> {
    match args.first().map(String::as_str) {
        Some("--root") => root(command, &args[..args.len().min(2)]),
        Some(flag)
            if flag.starts_with("--root=")
                && (matches!(command, "spec-digest" | "create" | "panel") || command.starts_with("workflow-")) =>
        {
            root(command, &args[..1])
        }
        _ => Ok(".".into()),
    }
}

fn inspect(command: &str, args: &[String], running: Option<&str>, gate: Option<bool>) -> Found<Option<u8>> {
    if update::retired(command) {
        if gate == Some(true) {
            let here = project(command, args)?;
            if look::entry(&here.join(".agents/program/source"))?.is_some() {
                judge::of(&here, running.unwrap_or_default())?;
            }
        }
        return retired(command).map(Some);
    }
    let Some(gate) = gate else {
        if command == "--version" || utf8(command).is_none() {
            return wrong(format!("smff does not serve {}", quoted(command)));
        }
        return help::unknown(command).map(Some);
    };
    // The private worker, the steps of an order and hooks have their own protocols. A step runs in the folder of the order.
    // A failed proof end must still revoke the previous pass.
    if matches!(command, "help" | "--help" | "-h" | "version" | "on-agent" | "on-run-end" | "on-edit" | "check-worker" | "zones")
        || command == "order" && args.first().is_some_and(|word| matches!(word.as_str(), "--step=guard" | "--step=cli"))
        || command == "proof-run" && matches!(args, [verb, _, _, status, ..] if verb == "end" && status != "0")
    {
        return Ok(None);
    }
    let writing = match access(command, args) {
        Access::Read => return Ok(None),
        Access::ReadModule => false,
        Access::Write => true,
    };
    let here = project(command, args)?;
    // `check` and the two that it runs say all that is wrong with a project, not only the first: the modules and a manifest that
    // cannot be read are among it. A format that this program does not know stops them too.
    if matches!(command, "check" | "project-checks" | "workflow-check") {
        if look::entry(&here.join(optional::CATALOGUE))?.is_some() {
            modules::for_command(&here, command)?;
        }
        let unknown = optional::manifest(&here).ok().and_then(|_| formats(&here).err());
        return unknown.map(|error| versions(error, 2)).transpose();
    }
    if !modules::installed(&here, command)? {
        return Ok(None);
    }
    let catalogue = modules::for_command(&here, command)?;
    if !writing {
        return Ok(None);
    }
    if let Err(error) = formats(&here) {
        return versions(error, if gate { 2 } else { 1 }).map(Some);
    }
    if let Err(error) = modules::configured(&here, &catalogue) {
        writeln!(io::stderr(), "[FAIL] modules: {}", visible(error.said(), false))?;
        return Ok(Some(1));
    }
    Ok(None)
}

/// The dispatcher has checked the names against the routes. Only help and CLI diagnostics
/// need the full list. None sends the command to its handler, including the still-empty pieces.
pub fn before(
    command: &str,
    args: &[String],
    running: Option<&str>,
    names: impl Iterator<Item = (&'static str, bool)> + Clone,
) -> Option<u8> {
    let gate = names.clone().find(|row| row.0 == command).map(|row| row.1);
    if gate.is_none() || matches!(command, "help" | "--help" | "-h") {
        help::register(names.map(|row| row.0).filter(|name| !update::retired(name)));
    }
    inspect(command, args, running, gate).unwrap_or_else(|error| {
        let _ = writeln!(io::stderr(), "{}", visible(error.said(), false));
        Some(2)
    })
}

pub fn serve(command: &str, args: &[String], _running: Option<&str>) -> Option<Found<u8>> {
    match command {
        "help" | "--help" | "-h" => Some(help::show()),
        "version" => Some(version(args)),
        _ => None,
    }
}
