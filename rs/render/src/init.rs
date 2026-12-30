//! `init` and its words. `--plan`, `--pending` and `--validate` are what is asked before and after `--apply`: they write nothing.
use base::error::{Found, wrong};
use base::json::{Json, Value};
use kernel::pending;
use kernel::python::str_of;

use crate::project::{Project, folder, list};
use crate::roles::{DEFAULT, OF_EXAMPLES, leftovers};
use crate::stack::Stack;
use crate::{apply, first, say, warn};

const EXAMPLES: &str = "_template_subagents_examples";
const LIFECYCLE: &str = "_template_lifecycle";
/// What tells that a CLI is used here: what it reads, or what it puts in the environment. CODEX_HOME is a setting of the person,
/// also when another one runs.
const SIGNS: [(&str, &str, &str); 6] = [
    ("opencode", "opencode.json", "OPENCODE"),
    ("gemini-cli", "GEMINI.md", "GEMINI_CLI"),
    ("claude-code", ".claude/settings.json", "CLAUDECODE"),
    ("cursor", ".cursor/rules/harness-sdd.mdc", "CURSOR_TRACE_ID"),
    ("codex", ".codex", ""),
    ("antigravity", ".agents/hooks.json", "ANTIGRAVITY_AGENT"),
];
const GLOBS: [(&str, &str); 5] =
    [("python", "**/*.py"), ("typescript", "**/*.ts,**/*.tsx"), ("go", "**/*.go"), ("rust", "**/*.rs"), ("terraform", "**/*.tf")];
/// What is of others, or made, also where Git has it.
const NOT_THEIRS: [&str; 12] = [
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".terraform",
    "build",
    "dist",
    "vendor",
    ".vendor",
    ".virtualenvs",
    ".harness",
];

pub fn init(root: &str, rest: &[&str]) -> Found<u8> {
    match rest.split_first() {
        Some((&"--plan", rest)) => {
            crate::alone(rest);
            plan(&Project::open(root)?)
        }
        Some((&"--pending", rest)) => {
            crate::alone(rest);
            left(root)
        }
        // It writes nothing, so it asks nothing of an update.
        Some((&"--apply", rest)) if rest.contains(&"--dry-run") => apply::apply(&crate::disk::lock(root)?, rest),
        Some((&"--apply", rest)) => crate::turn(root, |lock| apply::apply(lock, rest)),
        _ => {
            if let Some(other) = rest.iter().find(|word| !matches!(**word, "--validate" | "--yes" | "-y")) {
                return wrong(format!("unknown init option: {other}"));
            }
            if rest.contains(&"--validate") { validate(&Project::open(root)?) } else { first::state(root) }
        }
    }
}

fn plan(project: &Project) -> Found<u8> {
    let mut files = checks::inputs::project_files(&project.root)?;
    files.retain(|file| !file.split('/').any(|part| NOT_THEIRS.contains(&part)));
    let stack = Stack::of(&project.root, &files);
    let used = |(_, place, name): &(&str, &str, &str)| {
        project.root.join(place).exists() || !name.is_empty() && std::env::var_os(name).is_some_and(|said| !said.is_empty())
    };
    let clis: Vec<&str> = SIGNS.iter().filter(|sign| used(sign)).map(|(cli, _, _)| *cli).collect();
    let rules = stack.detected(list(&project.manifest, "project_detect")?)?;
    let labels: Vec<String> = rules.iter().map(|rule| rule.get("label").map_or_else(|| "?".into(), str_of)).collect();
    let mut more = Vec::new();
    for example in list(&project.manifest, EXAMPLES)? {
        let when = example.get("applies_when").filter(|when| when.is_true());
        if let Some(name) = example.get("name").and_then(Value::text)
            && !DEFAULT.contains(&name)
            && when.is_some()
            && stack.meets(when)?
        {
            more.push(name);
        }
    }
    let or = |all: String, none: &str| if all.is_empty() { none.to_owned() } else { all };
    say(&format!(
        "init plan | stack: {} | CLIs seen: {} | optional roles matching: {}",
        or(labels.join(", "), "not detected (ask)"),
        or(clis.join(", "), "none (ask)"),
        or(more.join(", "), "none")
    ));
    let mut order = format!("proposed: ./.agents/bootstrap.sh init --apply --clis {}", or(clis.join(","), "<cli>"));
    for (label, globs) in labels.iter().filter_map(|label| GLOBS.iter().find(|(known, _)| known == label)) {
        order.push_str(&format!(" --implementer '{label}={globs}'"));
    }
    more.iter().for_each(|name| order.push_str(&format!(" --add {name}")));
    say(&order);
    say("Confirm with the human before running; adjust --clis, --implementer, --add to what they say.");
    Ok(0)
}

/// `<n> places`.
pub fn counted(places: usize) -> String {
    format!("{places} place{} to write", if places == 1 { "" } else { "s" })
}

/// What is still of the template and no exit code goes by. That it cannot be looked at is said too.
pub fn say_leftovers(project: &Project) {
    match leftovers(project) {
        Ok(found) => found.iter().for_each(|line| warn(&format!("WARN: {line}"))),
        Err(error) => warn(&format!("WARN: what is left of the template in the roles is not known: {error}")),
    }
}

fn left(root: &str) -> Found<u8> {
    let places = pending::pending(&base::text::path(&folder(root)?))?;
    for place in &places {
        say(&format!("{}:{}: {}", place.file, place.line, place.what));
    }
    match Project::open(root) {
        Ok(project) => say_leftovers(&project),
        Err(error) => warn(&format!("WARN: what is left of the template in the roles is not known: {error}")),
    }
    if places.is_empty() {
        say("init: nothing left to write");
        return Ok(0);
    }
    say(&format!("init: {}", counted(places.len())));
    Ok(1)
}

/// What is wrong in the shape of a manifest: its errors, and its warnings. `coming` are files that are about to be written.
pub struct Shape {
    pub state: &'static str,
    pub errors: Vec<String>,
    pub warned: Vec<String>,
}

pub fn shape(project: &Project, coming: &[&str]) -> Found<Shape> {
    let manifest = &project.manifest;
    let (roles, examples) = (list(manifest, "subagents")?, list(manifest, EXAMPLES)?);
    let (mut errors, mut warned) = (Vec::new(), Vec::new());
    let state = match (roles.is_empty(), examples.is_empty()) {
        (true, false) => "FRESH",
        (false, false) => "PARTIAL",
        (false, true) => "INITIALIZED",
        (true, true) => "EMPTY",
    };
    match state {
        "FRESH" => {
            errors.push("subagents[] is empty: init has not started. Run /init to shape the manifest to this project".into())
        }
        "EMPTY" => errors.push(format!("subagents[] and {EXAMPLES}[] are empty: the install is broken. Restore one of them")),
        "PARTIAL" => errors.push(format!(
            "subagents[] has {} roles and {} examples are left: take {EXAMPLES} out of .agents/agentic.json by hand",
            roles.len(),
            examples.len()
        )),
        _ => (),
    }
    if !roles.is_empty() && manifest.get(LIFECYCLE).is_some() {
        errors.push(format!("{LIFECYCLE} is still in .agents/agentic.json: take it out by hand"));
    }
    for (at, role) in roles.iter().enumerate() {
        let name = role.get("name").map_or_else(|| format!("<index {at}>"), str_of);
        let mut wrong = |what: String| errors.push(format!("subagents[{at}] ({name}): {what}"));
        if role.dict().is_none() {
            wrong("it is not an object".into());
            continue;
        }
        for field in ["name", "mode", "description", "role_file", "permission"] {
            if !role.get(field).is_some_and(Value::is_true) {
                wrong(format!("missing required field '{field}'"));
            }
        }
        for field in OF_EXAMPLES.iter().filter(|field| role.get(field).is_some()) {
            wrong(format!("it has '{field}', which only an example has: take it out"));
        }
        if let Some(mode) = role.get("mode")
            && !matches!(mode.text(), Some("primary" | "subagent"))
        {
            wrong(format!("mode '{}' is not 'primary' or 'subagent'", str_of(mode)));
        }
        if let Some(file) = role.get("role_file").filter(|file| file.is_true()) {
            let file = str_of(file);
            if !coming.contains(&file.as_str()) && !base::files::is_file(&base::files::join(&project.place, &file))? {
                wrong(format!("role_file '{file}' is not there"));
            }
        }
        let empty = Value::Dict(Vec::new());
        let permission = role.get("permission").unwrap_or(&empty);
        if permission.dict().is_none() {
            warned.push(format!("subagents[{at}] ({name}): permission is not an object, and says nothing of what it can edit"));
        } else if permission.get("edit").is_none() {
            wrong("permission has no 'edit'".into());
        } else if permission.get("edit").is_some_and(|edit| edit.dict().is_some() && !edit.to_json().contains("specs")) {
            warned.push(format!(
                "subagents[{at}] ({name}): permission has no rule for 'specs/**', and no role edits an approved spec"
            ));
        }
    }
    Ok(Shape { state, errors, warned })
}

fn validate(project: &Project) -> Found<u8> {
    let mut found = shape(project, &[])?;
    if found.state == "INITIALIZED" {
        match leftovers(project) {
            Ok(left) => found.warned.extend(left),
            Err(error) => found.warned.push(format!("what is left of the template in the roles is not known: {error}")),
        }
    }
    say("=== /init — VALIDATION (objective completion gate) ===\n");
    say(&format!("  State:     {}", found.state));
    say(&format!("  Active:    {} sub-agent(s)", list(&project.manifest, "subagents")?.len()));
    say(&format!("  Scaffolds: {} remaining\n", list(&project.manifest, EXAMPLES)?.len()));
    for (title, lines) in [("ERRORS", &found.errors), ("WARNINGS", &found.warned)] {
        if !lines.is_empty() {
            say(&format!("  {title} ({}):", lines.len()));
            lines.iter().for_each(|line| say(&format!("    - {line}")));
        }
    }
    let done = found.errors.is_empty();
    say(if done {
        "\n  RESULT: /init is COMPLETE."
    } else {
        "\n  RESULT: /init is NOT complete. Fix the errors above and run it again."
    });
    Ok(u8::from(!done))
}
