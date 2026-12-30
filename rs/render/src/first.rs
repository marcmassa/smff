//! The first steps in a project: what is here (`detect`), how far its setup is (`init` alone) and the render of all its CLIs (`--all`).
use std::env;

use base::error::{Found, Trouble, wrong};
use base::files::{LIST, MANIFEST, join, read_bytes};
use base::json::Value;
use base::text::{decoded, path};
use kernel::look::seen;
use kernel::pending::{self, BRIEF};
use kernel::python::str_of;

use crate::adapters::CLIS;
use crate::disk::Lock;
use crate::owned::CODEX_MARK;
use crate::project::{Project, folder, json, list, text};
use crate::stack::Stack;
use crate::{init, render, say, warn};

const CODEX: &str = ".codex/hooks.json";
/// What says that a CLI is here. The hooks file of Codex does only when SMFF wrote it.
const PLACES: [(&str, &[&str]); 6] = [
    ("opencode", &["opencode.json"]),
    ("gemini-cli", &["GEMINI.md", ".gemini"]),
    ("claude-code", &["CLAUDE.md", ".claude"]),
    ("cursor", &[".cursor/rules/harness-sdd.mdc", ".cursor/commands", ".cursor/hooks.json"]),
    ("codex", &[".codex/prompts", CODEX]),
    ("antigravity", &[".agents/hooks.json"]),
];
const HOSTS: [&str; 2] = ["CLAUDECODE", "CURSOR_TRACE_ID"];

pub fn detect(root: &str, words: &[&str]) -> Found<u8> {
    let (clis, rest): (Vec<&str>, Vec<&str>) = words.iter().partition(|word| **word == "--clis");
    crate::alone(&rest);
    if !clis.is_empty() {
        say(&json(&here(&folder(root)?)?)?);
        return Ok(0);
    }
    let project = Project::open(root)?;
    let stack = Stack::new(&project.root).detected(list(&project.manifest, "project_detect")?)?;
    let labels = stack.iter().map(|rule| rule.get("label").cloned().unwrap_or_else(|| text("?"))).collect();
    say("Available adapters:");
    CLIS.iter().for_each(|cli| say(&format!("  - {cli}")));
    say(&format!("\nProject stack:\n{}", json(&Value::List(labels))?));
    Ok(0)
}

fn here(place: &str) -> Found<Value> {
    let mut found = Vec::new();
    for (cli, places) in PLACES {
        let mut there = Vec::new();
        for name in places {
            if if *name == CODEX { ours(place)? } else { seen(&path(&join(place, name)))?.is_some() } {
                there.push(text(*name));
            }
        }
        let state = text(if there.is_empty() { "absent" } else { "present" });
        found.push((cli.into(), Value::Dict(vec![("generated_paths".into(), Value::List(there)), ("state".into(), state)])));
    }
    let set = |name: &str| text(if env::var_os(name).is_some_and(|said| !said.is_empty()) { "set" } else { "unset" });
    found.push(("host_hints".into(), Value::Dict(HOSTS.iter().map(|name| ((*name).into(), set(name))).collect())));
    Ok(Value::Dict(found))
}

fn ours(place: &str) -> Found<bool> {
    match read_bytes(&join(place, CODEX), LIST, &[place.to_owned()]) {
        Ok(said) => Ok(decoded(&said).contains(CODEX_MARK)),
        Err(Trouble::Missing(_)) => Ok(false),
        // A link of the team that leaves the project, or a folder: a render does not write one.
        Err(error) => {
            warn(&format!("WARN: {CODEX} is not counted as of SMFF: {error}"));
            Ok(false)
        }
    }
}

/// `init` alone: one line with the state, and one with the next step.
pub fn state(root: &str) -> Found<u8> {
    let project = Project::open(root)?;
    let shape = init::shape(&project, &[])?;
    let places = pending::left(&project.root, &project.root, None)?;
    let brief = places.iter().filter(|place| place.file == BRIEF).count();
    let (state, next) = match (shape.state, shape.errors.first()) {
        ("FRESH", _) if brief > 0 => ("FRESH", format!("write {BRIEF} with the person, {}: run /init", init::counted(brief))),
        ("FRESH", _) => {
            ("FRESH", "run /init. ./.agents/bootstrap.sh init --plan proposes the order, for the person to confirm".into())
        }
        ("INITIALIZED", Some(_)) => {
            let errors = shape.errors.len();
            ("INITIALIZED", format!("correct the manifest: ./.agents/bootstrap.sh init --validate lists its errors ({errors})"))
        }
        (state, Some(error)) => (state, error.clone()),
        (_, None) if !places.is_empty() => {
            ("ADAPTING", format!("{}: ./.agents/bootstrap.sh init --pending lists them", init::counted(places.len())))
        }
        (state, None) => {
            (state, "nothing of the setup is left. After a change in the manifest: ./.agents/bootstrap.sh --all".into())
        }
    };
    let names = |key: &str| -> Found<String> {
        let all = list(&project.manifest, key)?.iter();
        let all: Vec<String> = all.map(|one| one.get("name").map_or_else(|| str_of(one), str_of)).collect();
        Ok(if all.is_empty() { "none".into() } else { all.join(", ") })
    };
    say(&format!("init: {state} | sub-agents: {} | CLIs: {}", names("subagents")?, names("target_clis")?));
    say(&format!("next: {next}"));
    Ok(0)
}

/// Those of `target_clis`, all even if one fails, in one turn. It never asks.
pub fn all(lock: &Lock, words: &[&str]) -> Found<u8> {
    let rest: Vec<&str> = words.iter().copied().filter(|word| !matches!(*word, "--yes" | "-y" | "--force")).collect();
    crate::alone(&rest);
    let project = Project::open(&lock.place)?;
    let mut clis = Vec::new();
    for name in list(&project.manifest, "target_clis")? {
        let Some(name) = name.text() else { return wrong(format!("{MANIFEST}: target_clis has what is not a name")) };
        if !name.is_empty() && !clis.contains(&name) {
            clis.push(name);
        }
    }
    if clis.is_empty() {
        say(&format!("No target_clis in {MANIFEST}: only opencode is rendered. Write there the CLIs of this project."));
        clis.push("opencode");
    }
    let (mut rendered, mut failed) = (0, Vec::new());
    for cli in clis {
        if !project.root.join(".agents/adapters").join(path(cli)).is_dir() {
            say(&format!(
                "{cli}: SMFF has no adapter for it, so nothing was rendered. .agents/BOOTSTRAP.md says how to make one"
            ));
            continue;
        }
        rendered += 1;
        say(&format!("=== {cli} ==="));
        match render::render(lock, cli) {
            Ok(()) => {}
            Err(stopped @ Trouble::Stopped(_)) => return Err(stopped),
            Err(error) => {
                warn(&format!("ERROR: {cli}: {error}"));
                failed.push(cli);
            }
        }
    }
    if !failed.is_empty() {
        return wrong(format!("{} of {rendered} were not rendered: {}", failed.len(), failed.join(", ")));
    }
    if rendered == 0 {
        say("Nothing was rendered.");
    }
    Ok(0)
}
