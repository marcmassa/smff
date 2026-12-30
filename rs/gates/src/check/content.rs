//! The sections that read what a project says of itself: its features, its roles and its steering.
use std::collections::BTreeSet;
use std::path::Path;

use base::error::{Found, wrong};
use base::json::Value;
use base::text::{from_os, path};
use kernel::python::str_of;
use kernel::spec_paths::{PRIMARY_BASE, gate_spec_dir, in_tree};
use kernel::workflow_store::parse_json;
use kernel::{look, optional, pending};

use super::run::{Run, is_there, objects, text};

const LIST: &str = "feature_list.json";
const ROLES: &str = ".agents/subagents";
const STATUSES: [&str; 5] = ["pending", "spec_ready", "in_progress", "done", "blocked"];
/// Those that need the three files of a spec. A blocked feature is free.
const WITH_SPEC: [&str; 3] = ["spec_ready", "in_progress", "done"];
/// The marks of what nobody has written yet.
const UNFINISHED: [&str; 2] = ["<!-- TODO", "<!-- smff:write"];

pub fn features(run: &Run) -> Found<()> {
    if !is_there(run.root, LIST)? {
        run.warn(&format!("{LIST} not found"));
        return Ok(());
    }
    let list = parse_json(&text(run.root, LIST)?, LIST)?;
    let Some(features) = list.get("features").and_then(Value::list) else {
        return wrong(format!("{LIST} has no list \"features\""));
    };
    let mut failures = Vec::new();
    for (at, feature) in features.iter().enumerate() {
        let id = feature.get("id").map_or_else(|| format!("feature {}", at + 1), str_of);
        let status = feature.get("status").map_or_else(|| "missing".into(), str_of);
        if feature.get("id").is_none() {
            failures.push(format!("{id}: it has no id"));
        }
        if !STATUSES.contains(&status.as_str()) {
            failures.push(format!("{id}: invalid status '{status}'"));
        }
        if feature.get("sdd").is_some_and(Value::is_true) && WITH_SPEC.contains(&status.as_str()) {
            match gate_spec_dir(feature, PRIMARY_BASE, &in_tree(run.root)) {
                Ok(folder) => {
                    for name in ["requirements.md", "design.md", "tasks.md"] {
                        match is_there(run.root, &format!("{folder}/{name}")) {
                            Ok(true) => (),
                            Ok(false) => failures.push(format!("{id}: sdd=true, status={status}, missing {folder}/{name}")),
                            Err(error) => failures.push(format!("{id}: {error}")),
                        }
                    }
                }
                Err(error) => failures.push(format!("{id}: {error}")),
            }
        }
    }
    run.all(&failures, &format!("{LIST} valid ({} features)", features.len()));
    let building: Vec<String> = features
        .iter()
        .filter(|feature| feature.get("status").and_then(Value::text) == Some("in_progress"))
        .map(|feature| ["id", "name"].map(|field| feature.get(field).map(str_of).unwrap_or_default()).join(" "))
        .collect();
    run.line(&if building.is_empty() {
        "     No features in progress".into()
    } else {
        format!("     {} feature(s) in progress: {}", building.len(), building.join(", "))
    });
    Ok(())
}

/// Always, also without a list: what the states ask for is theirs to say.
pub fn workflow(run: &Run) -> Found<()> {
    match run.command(&["workflow-check"], Vec::new())? {
        None => run.pass("Workflow state, approvals, and evidence are consistent"),
        Some(why) => run.fail(&format!("Workflow contract violations block this check ({why})")),
    }
    Ok(())
}

/// The folders and links to folders of one of the project, by name; none when it is not there.
fn folders(root: &Path, folder: &str) -> Found<BTreeSet<String>> {
    let mut found = BTreeSet::new();
    for name in names(root, folder)? {
        if look::seen(&root.join(folder).join(path(&name)))?.is_some_and(|found| found.is_dir()) {
            found.insert(name);
        }
    }
    Ok(found)
}

fn names(root: &Path, folder: &str) -> Found<BTreeSet<String>> {
    let place = root.join(folder);
    if look::entry(&place)?.is_none() {
        return Ok(BTreeSet::new());
    }
    let failed = |error: std::io::Error| kernel::python::os_error(&error, &place);
    place.read_dir().map_err(failed)?.map(|entry| Ok(from_os(&entry.map_err(failed)?.file_name()))).collect()
}

pub fn agents(run: &Run) -> Found<()> {
    let manifest = run.manifest()?;
    let roles = objects(&manifest, "subagents")?;
    let examples = objects(&manifest, "_template_subagents_examples")?;
    let declared: Vec<&str> = roles.iter().chain(examples).filter_map(|role| role.get("name")?.text()).collect();
    let mut found = false;
    for name in folders(run.root, ROLES)? {
        match is_there(run.root, &format!("{ROLES}/{name}/SUBAGENT.md")) {
            Ok(true) => {
                found = true;
                run.pass(&format!("Subagent {name} (SUBAGENT.md)"));
            }
            Ok(false) if declared.contains(&name.as_str()) => run.warn(&format!("Subagent {name}: missing SUBAGENT.md")),
            Ok(false) => (),
            Err(error) => run.fail(&error.to_string()),
        }
    }
    if !found {
        run.warn(&format!("No subagents defined in {ROLES}/"));
    }
    for role in roles {
        let Some(name) = role.get("name").and_then(Value::text) else {
            run.fail(&format!("a role of subagents in {} has no name", optional::MANIFEST));
            continue;
        };
        if name == "agent-template" {
            continue;
        }
        let soul = role.get("soul").map_or_else(|| format!("{ROLES}/{name}/SOUL.md"), str_of);
        match is_there(run.root, &soul) {
            Ok(true) => run.pass(&format!("Subagent {name} (SOUL.md)")),
            Ok(false) => run.fail(&format!("Subagent '{name}': missing SOUL.md ({soul})")),
            Err(error) => run.fail(&format!("Subagent '{name}': {error}")),
        }
    }
    Ok(())
}

pub fn orphans(run: &Run) -> Found<()> {
    let found = render::roles_in_no_list(&super::named(run.root))?;
    if found.is_empty() {
        run.pass("No orphaned canonical subagents");
        return Ok(());
    }
    run.warn(&format!("Canonical subagent(s) on disk but not in {}: {}", optional::MANIFEST, found.join(", ")));
    run.line(
        "     Run ./.agents/bootstrap.sh prune to clean up, or restore the entry in .agents/agentic.json. A role that you \
         changed stays: move it or delete it yourself.",
    );
    Ok(())
}

/// The gate of `/init`: the shape of the manifest, and in a new project what is left to write.
pub fn init(run: &Run) -> Found<()> {
    let found = render::shape(&super::named(run.root))?;
    if matches!(found.state, "FRESH" | "EMPTY") {
        run.info(&format!(
            "/init has not been run yet (state: {}). The agent should run /init to shape the manifest.",
            found.state
        ));
        return Ok(());
    }
    if found.errors.is_empty() {
        run.pass("/init completion gate: manifest is shaped correctly");
    } else {
        run.fail(&format!(
            "/init completion gate: state={}, the manifest is not correctly shaped. Run /init (or ./.agents/bootstrap.sh init \
             --validate) for details.",
            found.state
        ));
        found.errors.iter().for_each(|line| run.line(&format!("     ERROR: {line}")));
        found.warned.iter().for_each(|line| run.line(&format!("     WARN:  {line}")));
    }
    if found.state == "INITIALIZED" && pending::is_new(run.root, run.root)? {
        let places = pending::pending(run.root)?;
        if !places.is_empty() {
            run.fail("This project is not complete: something is left to write in it (./.agents/bootstrap.sh init --pending)");
            places.iter().for_each(|place| run.line(&format!("     {}:{}: {}", place.file, place.line, place.what)));
        }
    }
    Ok(())
}

pub fn steering(run: &Run) -> Found<()> {
    let manifest = run.manifest()?;
    let declared = objects(&manifest, "steering")?;
    let mut failures = Vec::new();
    for one in declared {
        let name = one.get("name").map_or_else(|| "?".into(), str_of);
        let file = one.get("file").and_then(Value::text).unwrap_or_default();
        if file.is_empty() {
            failures.push(format!("steering '{name}': it declares no file"));
            continue;
        }
        let said = match text(run.root, file) {
            Ok(said) => said,
            Err(error) => {
                failures.push(format!("steering '{name}': {error}"));
                continue;
            }
        };
        for mark in UNFINISHED.iter().filter(|mark| said.contains(**mark)) {
            failures.push(format!("steering '{name}': file '{file}' still contains '{mark}'"));
        }
        if said.lines().any(is_blank) {
            failures.push(format!("steering '{name}': file '{file}' still has an unfilled {{placeholder}} line"));
        }
        for lack in header(&said) {
            run.warn(&format!("steering '{name}': {lack}"));
        }
    }
    let examples = objects(&manifest, "_template_steering_examples")?;
    let is_example = |file: &str| examples.iter().any(|one| one.get("file").and_then(Value::text) == Some(file));
    let new = pending::is_new(run.root, run.root)?;
    for name in names(run.root, "steering")?.iter().filter(|name| name.ends_with(".md")) {
        let file = format!("steering/{name}");
        if declared.iter().any(|one| one.get("file").and_then(Value::text) == Some(&file)) {
            continue;
        }
        // An example that nobody has written: in a new project its marks say so.
        let example =
            is_example(&file) && (!new || text(run.root, &file).is_ok_and(|said| UNFINISHED.iter().any(|m| said.contains(m))));
        if !example {
            run.warn(&format!("file '{file}' in steering/ not declared in agentic.json#steering[]"));
        }
    }
    run.all(&failures, &format!("Steering validation completed: {} file(s)", declared.len()));
    Ok(())
}

/// A line of a list that is only `{words}`.
fn is_blank(line: &str) -> bool {
    let line = line.trim();
    let digits = line.trim_start_matches(|c: char| c.is_ascii_digit());
    let rest = line.strip_prefix('-').or_else(|| digits.strip_prefix('.').filter(|_| digits.len() < line.len()));
    rest.and_then(|rest| rest.trim_start().strip_prefix('{')?.strip_suffix('}'))
        .is_some_and(|words| !words.is_empty() && !words.contains(['{', '}']))
}

/// What the beginning of a steering file lacks.
fn header(said: &str) -> Vec<&'static str> {
    if !said.starts_with("---") {
        return vec!["missing YAML frontmatter (---)"];
    }
    let mut parts = said.split("---").skip(1);
    let (Some(header), Some(_)) = (parts.next(), parts.next()) else { return Vec::new() };
    let lacks = [("name:", "frontmatter missing 'name'"), ("description:", "frontmatter missing 'description'")];
    lacks.into_iter().filter(|(field, _)| !header.contains(field)).map(|(_, why)| why).collect()
}

#[cfg(test)]
#[path = "../../tests/unit/content.rs"]
mod tests;
