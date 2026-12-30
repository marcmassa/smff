//! `--check`: what a render would change now. It writes nothing, and asks for no lock.
use base::error::Found;
use base::files::is_file;
use base::text::{decoded, path};
use kernel::look::{entry, seen};

use crate::adapters::{self, CLIS, Plan};
use crate::context::{self, Context};
use crate::owned::{CODEX_MARK, blocked, generated};
use crate::project::{Project, list};
use crate::record::Record;
use crate::{render, say, warn};

/// The commands call it, and no render makes it.
const RUNNER: &str = "hooks/run-hooks.sh";

/// Those CLIs, whole; or without names the ones that are here. One that fails does not stop the others.
pub fn check(root: &str, clis: &[&str]) -> Found<u8> {
    looked(root, clis, clis.is_empty()).map(|(_, bad)| u8::from(bad))
}

/// Which of those CLIs are here, and whether any of them has something to change. `lenient`: of opencode it is only said.
pub fn looked(root: &str, clis: &[&str], lenient: bool) -> Found<(Vec<String>, bool)> {
    let project = Project::open(root)?;
    let record = Record::load(&project);
    say("Checking adapter consistency (what a render would change)...");
    if !is_file(&base::files::join(&project.place, RUNNER))? {
        warn(&format!(
            "WARN: {RUNNER} is missing, so no hook of the project runs. SMFF installs it, and a render does not make it"
        ));
    }
    let context = context::build(&project)?;
    context.warned.iter().for_each(|line| warn(&format!("  {line}")));
    let (all, clis) = (clis.is_empty(), if clis.is_empty() { &CLIS[..] } else { clis });
    let (mut drift, mut failed, mut here) = (false, false, Vec::new());
    for cli in clis {
        let found = one(&project, &context, &record, cli, all);
        if !matches!(found, Ok(None)) {
            here.push((*cli).to_owned());
        }
        match found.map(Option::unwrap_or_default) {
            // Today a check without names does not look at it. Until it is decided that this one fails for it, it only says it.
            Ok(found) if lenient && *cli == "opencode" => {
                found.iter().for_each(|line| warn(&format!("  WARN: {line}")));
            }
            Ok(found) => {
                found.iter().for_each(|line| say(&format!("  {line}")));
                drift |= !found.is_empty();
            }
            Err(error) => {
                let only_said = lenient && *cli == "opencode";
                warn(&format!("{}: {cli}: {error}", if only_said { "WARN" } else { "ERROR" }));
                failed |= !only_said;
            }
        }
    }
    if drift {
        say("DRIFT detected — run ./.agents/bootstrap.sh <cli> to regenerate");
    }
    Ok((here, drift || failed))
}

fn one(project: &Project, context: &Context, record: &Record, cli: &str, only_here: bool) -> Found<Option<Vec<String>>> {
    if only_here && !(entry(&project.root.join(".agents/adapters").join(cli))?.is_some() && is_here(project, cli)?) {
        return Ok(None);
    }
    let plan = adapters::plan(project, context, cli, &record.of(cli))?;
    let left = render::left(project, &plan, &record.of(cli), &record.kept)?;
    if only_here && !is_ours(project, record, cli, &plan, &left)? {
        return Ok(None);
    }
    plan.warned.iter().for_each(|line| warn(&format!("  {line}")));
    let mut found = Vec::new();
    // The path is whole: who reads these lines takes it so.
    let mut add = |what: &str, name: &str, why: &str| found.push(format!("{what}: {}/{name}{why}", project.place));
    for (name, _) in &context.cards {
        add("MISSING", name, "");
    }
    for (name, content) in &plan.files {
        if let Some(why) = blocked(project, name)? {
            add("DRIFT", name, &format!(" (in the way: {why})"));
            continue;
        }
        match project.bytes(name) {
            Ok(Some(data)) if data == *content => {}
            Ok(Some(_)) => add("DRIFT", name, ""),
            Ok(None) => add("MISSING", name, ""),
            Err(error) => add("DRIFT", name, &format!(" (it cannot be read: {error})")),
        }
    }
    for (name, why) in &left {
        add("DRIFT", name, &format!(" ({why})"));
    }
    Ok(Some(found))
}

/// Whether a CLI has anything in its places.
fn is_here(project: &Project, cli: &str) -> Found<bool> {
    let there = |name: &str| -> Found<bool> { Ok(seen(&project.root.join(name))?.is_some()) };
    let folder = |name: &str| -> Found<bool> { Ok(seen(&project.root.join(name))?.is_some_and(|found| found.is_dir())) };
    // One that cannot be read may be ours.
    let says = |name: &str, words: &str| match project.bytes(name) {
        Ok(said) => said.is_some_and(|said| decoded(&said).contains(words)),
        Err(_) => true,
    };
    Ok(match cli {
        "opencode" => there("opencode.json")?,
        "gemini-cli" => there("GEMINI.md")? || folder(".gemini")?,
        "claude-code" => folder(".claude")?,
        "cursor" => {
            let command = |name: &String| name.starts_with("harness-") && name.ends_with(".md");
            there(".cursor/rules/harness-sdd.mdc")?
                || there(".cursor/hooks.json")?
                || folder(".cursor/commands")? && project.names(".cursor/commands").map_or(true, |all| all.iter().any(command))
        }
        "codex" => says(".codex/hooks.json", CODEX_MARK),
        "antigravity" => says(".agents/hooks.json", "bootstrap.sh on-edit"),
        _ => false,
    })
}

/// Whether a render was here. In a new project, places with only files of the team do not say so; in an old one they do, but not
/// after `clean` emptied them.
fn is_ours(project: &Project, record: &Record, cli: &str, plan: &Plan, left: &[(String, String)]) -> Found<bool> {
    let known = record.clis.get(cli);
    let targeted = list(&project.manifest, "target_clis")?.iter().any(|name| name.text() == Some(cli));
    if !project.new && (targeted || known.is_none_or(|files| !files.is_empty())) {
        return Ok(true);
    }
    let there = |name: &str| -> Found<bool> { Ok(seen(&project.root.join(path(name)))?.is_some_and(|found| found.is_file())) };
    for name in known.into_iter().flat_map(|files| files.keys()) {
        if there(name)? {
            return Ok(true);
        }
    }
    for (name, content) in &plan.files {
        if !there(name)? {
            continue;
        }
        if targeted {
            return Ok(true);
        }
        if record.kept.contains_key(name) || blocked(project, name)?.is_some() {
            continue;
        }
        // One that cannot be read may be ours: it is looked at, and that is said.
        if project.bytes(name).map_or(true, |data| data.is_some_and(|data| generated(name, &data, Some(content)))) {
            return Ok(true);
        }
    }
    Ok(left.iter().any(|(name, _)| !record.kept.contains_key(name)))
}
