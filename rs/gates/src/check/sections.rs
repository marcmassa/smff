//! The sections that look at what is there: modules, adapters, records, hooks and suites; and the one that runs the project checks.
use std::path::Path;

use base::error::{Found, wrong};
use base::json::Value;
use base::text::{decoded, path, quoted};
use kernel::python::str_of;
use kernel::{look, optional};

use super::run::{Run, is_there, logs, objects, runs};

/// Modules that went. A list that names one is still read, until an update takes it out.
const RETIRED: [&str; 1] = ["team"];
const SUITES: &str = "tests/run-suites.sh";
const RUNNER: &str = "hooks/run-hooks.sh";
const EVENTS: [&str; 11] = [
    "on_spec_created",
    "on_spec_approved",
    "on_implementation_start",
    "on_implementation_complete",
    "on_review_start",
    "on_review_complete",
    "on_feature_done",
    "on_check_pass",
    "on_code_edit",
    "on_phase_complete",
    "on_run_end",
];
const CODEX_HOOKS: &str = ".codex/hooks.json";
/// What each CLI has in the root of a project.
const PLACES: [(&str, &[&str]); 6] = [
    ("opencode", &["opencode.json"]),
    ("gemini-cli", &["GEMINI.md", ".gemini"]),
    ("claude-code", &["CLAUDE.md", ".claude"]),
    ("cursor", &[".cursor/rules/harness-sdd.mdc", ".cursor/commands", ".cursor/hooks.json"]),
    ("codex", &[".codex/prompts", CODEX_HOOKS]),
    ("antigravity", &[".agents/hooks.json"]),
];

/// A setting whose module is not here fails: what it asks for would not run.
pub fn modules(run: &Run) -> Found<()> {
    let (catalogue, manifest) = (optional::catalogue(run.root)?, optional::manifest(run.root)?);
    let mut failures = Vec::new();
    if let Some(said) = manifest.get("modules") {
        let gone = |name: &Value| name.text().is_some_and(|name| RETIRED.contains(&name) && catalogue.get(name).is_none());
        let names: Vec<Value> = said.list().unwrap_or_default().iter().filter(|name| !gone(name)).cloned().collect();
        for name in said.list().unwrap_or_default().iter().filter(|name| gone(name)) {
            run.warn(&format!(
                "modules: {} has the module {}, and this version no longer has it: take it out of \"modules\"",
                optional::MANIFEST,
                quoted(&str_of(name))
            ));
        }
        let names = if said.list().is_some() { &Value::List(names) } else { said };
        match optional::valid(names, &catalogue, &format!("\"modules\" in {}", optional::MANIFEST)) {
            Ok(names) => {
                for name in names {
                    if let Err(error) = optional::gate(run.root, &name, "\"modules\"") {
                        failures.push(format!("modules: {error}"));
                    }
                }
            }
            Err(error) => failures.push(format!("modules: {error}")),
        }
    }
    for name in catalogue.names() {
        let asked = optional::needs(run.root, name, run.root)?;
        if let Some(first) = asked.first()
            && let Err(error) = optional::gate(run.root, name, first)
        {
            failures.push(format!("modules: {error}"));
        }
        // Unlike a module that is not here, one in part is seldom meant.
        let part = optional::lacks(run.root, name)?;
        if !part.is_empty() {
            run.warn(&format!("modules: {} has only some of its files, so it is not installed{part}", quoted(name)));
        }
    }
    run.all(&failures, "Every setting that needs a module has it installed");
    Ok(())
}

pub fn project(run: &Run) -> Found<()> {
    let options = run.options;
    let mut more = vec!["--mode".into(), options.mode.into()];
    more.extend(options.fresh.then(|| "--fresh".into()));
    more.extend(options.full.then(|| "--full".into()));
    if let Some(place) = logs() {
        more.extend(["--log-dir".into(), place]);
    }
    if let Some(group) = &options.group {
        more.extend(["--group".into(), path(group).into_os_string()]);
    }
    if let Some(why) = run.command(&["project-checks"], more)? {
        run.fail(&format!("Mandatory project checks failed ({why})"));
    }
    Ok(())
}

/// Every CLI that is here, whichever it is.
pub fn adapters(run: &Run) -> Found<()> {
    let (here, bad) = render::drift(&super::named(run.root))?;
    if bad {
        run.fail("Generated adapter drift detected. Run ./.agents/bootstrap.sh <cli> to refresh.");
    } else if here.is_empty() {
        run.warn("No CLI adapter generated in repo root.");
        run.line("     Run ./.agents/bootstrap.sh <cli> to generate one.");
    } else {
        run.pass(&format!("Generated adapters are in sync with .agents/agentic.json ({})", here.join(", ")));
    }
    Ok(())
}

/// Files of a CLI that the project does not ask for.
pub fn hygiene(run: &Run) -> Found<()> {
    let manifest = run.manifest()?;
    let targets = match manifest.get("target_clis") {
        None | Some(Value::Null) => &[],
        Some(Value::List(names)) => names.as_slice(),
        Some(_) => return wrong(format!("target_clis in {} is not a list", optional::MANIFEST)),
    };
    if targets.is_empty() {
        run.pass("target_clis not declared: adapter hygiene is not enforced");
        return Ok(());
    }
    let left = left_to_the_team(run)?;
    let mut stray = false;
    for (cli, places) in PLACES {
        if targets.iter().any(|name| name.text() == Some(cli)) || left.iter().any(|name| name == cli) {
            continue;
        }
        for name in places {
            let place = run.root.join(name);
            if look::entry(&place)?.is_none() || *name == CODEX_HOOKS && !is_of_smff(&place)? {
                continue;
            }
            stray = true;
            run.warn(&format!(
                "generated adapter '{name}' belongs to '{cli}' which is not in target_clis: run ./.agents/bootstrap.sh clean"
            ));
        }
    }
    if !stray {
        run.pass("no stray generated adapters");
    }
    Ok(())
}

fn is_of_smff(place: &Path) -> Found<bool> {
    Ok(look::read(place, base::files::LIST)?
        .is_some_and(|said| decoded(&said).contains("AUTOGENERATED FROM .agents/agentic.json")))
}

/// The CLIs whose places `clean` emptied. A record that is not whole is not believed, as when a render reads it.
fn left_to_the_team(run: &Run) -> Found<Vec<String>> {
    const RECORD: &str = ".harness/generated.json";
    if !is_there(run.root, RECORD)? {
        return Ok(Vec::new());
    }
    let said = look::read(&run.root.join(RECORD), base::files::LIST)?.unwrap_or_default();
    let Some(record) = base::json::parse_bytes(&said).filter(|record| record.get("clis").is_some_and(|all| all.dict().is_some()))
    else {
        run.warn(&format!("{RECORD} cannot be used: which CLIs were left to the team is not known"));
        return Ok(Vec::new());
    };
    let clis = record.get("clis").and_then(Value::dict).unwrap_or_default();
    Ok(clis.iter().filter(|(_, files)| files.dict().is_some_and(|files| files.is_empty())).map(|(cli, _)| cli.clone()).collect())
}

pub fn progress(run: &Run) -> Found<()> {
    for name in ["current", "progress", "backlog", "decisions", "handoff"] {
        run.wanted(&format!("progress/{name}.md"));
    }
    Ok(())
}

pub fn infrastructure(run: &Run) -> Found<()> {
    for name in [
        "DESIGN.md",
        "specs/README.md",
        "specs/templates/requirements.md",
        "specs/templates/design.md",
        "specs/templates/tasks.md",
        ".agents/BOOTSTRAP.md",
    ] {
        run.wanted(name);
    }
    // Every command of the pages starts with it.
    if !runs(&run.root.join(super::LAUNCHER)) {
        run.fail(&format!("{} is not executable", super::LAUNCHER));
    }
    match run.manifest() {
        Ok(_) => run.pass(&format!("{} is there, and is valid JSON", optional::MANIFEST)),
        Err(error) => run.fail(&error.to_string()),
    }
    Ok(())
}

pub fn hooks(run: &Run) -> Found<()> {
    let manifest = run.manifest()?;
    let hooks = objects(&manifest, "hooks")?;
    let mut failures = Vec::new();
    match is_there(run.root, RUNNER) {
        Ok(true) if runs(&run.root.join(RUNNER)) => (),
        Ok(true) => failures.push(format!("{RUNNER} is not executable")),
        Ok(false) => failures.push(format!("{RUNNER} not found")),
        Err(error) => failures.push(error.to_string()),
    }
    for hook in hooks {
        let event = hook.get("event").map_or_else(|| "?".into(), str_of);
        if let Err(error) = script(run.root, hook.get("script").and_then(Value::text).unwrap_or_default()) {
            failures.push(format!("hook of {event}: {error}"));
        }
        if !EVENTS.contains(&event.as_str()) {
            run.warn(&format!("hook event '{event}' is not a standard SDD event (custom?)"));
        }
    }
    run.all(&failures, &format!("Hooks validation completed: {} registered", hooks.len()));
    Ok(())
}

/// G7: an executable file inside the project, also after its links.
fn script(root: &Path, name: &str) -> Found<()> {
    let said = quoted(name);
    if name.is_empty() {
        return wrong("it declares no script");
    }
    if name.starts_with('/') || name.split('/').any(|part| part == "..") {
        return wrong(format!("the script {said} is outside the project"));
    }
    if !is_there(root, name)? {
        return wrong(format!("the script {said} is not found"));
    }
    let place = root.join(path(name)).canonicalize()?;
    if !place.starts_with(root) {
        return wrong(format!("the script {said} is a link to outside the project"));
    }
    if place.metadata()?.len() == 0 {
        return wrong(format!("the script {said} is empty"));
    }
    if runs(&place) { Ok(()) } else { wrong(format!("the script {said} is not executable")) }
}

/// The suites of SMFF, or those that a project has with the same name. They run with any option but `--group`.
pub fn suites(run: &Run) -> Found<()> {
    if is_there(run.root, SUITES)? {
        if let Some(why) = run.ran(vec!["bash".into(), run.root.join(SUITES).into()])? {
            run.fail(&format!("{SUITES} failed ({why})"));
        }
    } else if look::seen(&run.root.join("rs/smff/Cargo.toml"))?.is_some()
        && look::entry(&run.root.join(kernel::inventory::INVENTORY))?.is_none()
    {
        run.fail(&format!("{SUITES} is missing, and this is the checkout of SMFF"));
    } else {
        run.skip("framework suites (optional): this project does not carry them");
    }
    Ok(())
}
