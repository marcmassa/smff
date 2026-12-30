//! `brief`: what a session reads when it begins, in about one kilobyte. The files that it stands for grow with the project; it does not.
use std::collections::BTreeMap;
use std::time::Duration;

use base::error::{Found, wrong};
use base::files::plain_path;
use base::json::Value;
use base::text::{cut, path, strip};
use kernel::python::str_of;
use kernel::{look, pending};
use proofs::{Judge, judge};

use crate::project::{Project, field, label, short, status, steering};
use crate::{archive, digest, records, tasks};

const ORDER: [&str; 5] = ["in_progress", "spec_ready", "blocked", "pending", "done"];
const CURRENT: &str = "progress/current.md";
/// Characters of `current.md`, and how many features of a list.
const SHOWN: usize = 2000;
const WAITING: usize = 8;
const NEXT: usize = 3;
/// Bytes that a file may have, and whether every session loads it whole.
const BUDGETS: [(&str, u64, bool); 6] = [
    ("AGENTS.md", 8000, true),
    (CURRENT, 3000, true),
    ("progress/handoff.md", 8000, true),
    ("progress/progress.md", 20_000, false),
    ("progress/history.md", 20_000, false),
    ("progress/decisions.md", 20_000, false),
];
const ROLE: u64 = 3000;
const DESCRIPTION: usize = 160;
/// A session does not wait for Git more than this.
const GIT: Duration = Duration::from_secs(1);

fn counts(features: &[Value]) -> String {
    let mut found: BTreeMap<&str, usize> = BTreeMap::new();
    for feature in features {
        *found.entry(status(feature)).or_default() += 1;
    }
    let known = ORDER.iter().filter_map(|name| found.remove_entry(name)).collect::<Vec<_>>();
    let said: Vec<String> = known.into_iter().chain(found).map(|(name, count)| format!("{name} {count}")).collect();
    if said.is_empty() { "none".into() } else { said.join(", ") }
}

fn whole_check(manifest: &Value) -> Found<bool> {
    match manifest.get("verification").and_then(|asked| asked.get("require_full_before_done")) {
        None => Ok(false),
        Some(Value::Bool(asked)) => Ok(*asked),
        Some(_) => wrong("verification.require_full_before_done must be true or false"),
    }
}

/// What the feature lacks to be `done`. Who cannot say it says why: it is never silent.
fn to_finish(judge: &Found<Judge>, manifest: &Value, feature: &Value, building: bool, ticked: bool) -> Option<String> {
    let said = whole_check(manifest)
        .and_then(|full| proofs::to_finish(judge.as_ref().map_err(Clone::clone)?, feature, building, ticked, full));
    match said {
        Ok(said) if said.is_empty() => None,
        Ok(said) => Some(format!("  to finish: {said}")),
        Err(why) => Some(format!("  to finish: it cannot be known: {}", why.why())),
    }
}

/// The folder of a spec that has tasks, and they.
fn spec(project: &Project, feature: &Value) -> Found<Option<(String, String)>> {
    let Some(folder) = project.spec(feature, Some("tasks.md"))? else { return Ok(None) };
    Ok(project.text(&format!("{folder}/tasks.md"))?.map(|text| (folder, text)))
}

fn active(project: &Project, manifest: &Value, judge: &Found<Judge>, feature: &Value) -> Vec<String> {
    let sdd = feature.get("sdd") != Some(&Value::Bool(false));
    let title = ["title", "description"].iter().find_map(|key| feature.get(key).filter(|said| said.is_true())).map(str_of);
    let title = short(&title.unwrap_or_default(), 90);
    let mut said = vec![format!("active: {} [{}{}] — {title}", label(feature), status(feature), if sdd { ", sdd" } else { "" })];
    let (mut building, mut ticked) = (sdd, true);
    match spec(project, feature) {
        Err(why) => {
            ticked = false;
            said.push(format!("  spec: {}", why.why()));
        }
        Ok(None) if sdd => said.push(format!("  spec: {} has no tasks.md in specs/ or .kiro/specs/", label(feature))),
        Ok(None) => (),
        Ok(Some((folder, text))) => {
            let phases = tasks::phases(&text);
            let all: Vec<_> = phases.iter().flat_map(|phase| phase.tasks.iter().map(move |task| (phase, task))).collect();
            let open: Vec<_> = all.iter().filter(|(_, task)| !task.done).collect();
            building = all.is_empty() && sdd || open.iter().any(|(phase, task)| !phase.delivers(task));
            ticked = open.is_empty();
            let next = match open.first() {
                Some((_, task)) => format!("next: {} — {}", task.id, short(&task.text, 90)),
                None if all.is_empty() => "it has no tasks".into(),
                None => "all tasks checked".into(),
            };
            said.push(format!("  spec: {folder}/ · tasks {}/{} · {next}", all.len() - open.len(), all.len()));
            let changed = project.changed(feature, &folder).unwrap_or_else(|why| Some(why.why()));
            said.extend(changed.map(|why| format!("  approval: {why}")));
        }
    }
    said.extend(to_finish(judge, manifest, feature, building, ticked));
    match digest::line(project, manifest, &field(feature, "name")) {
        Ok(line) => said.extend(line),
        Err(why) => said.push(format!("  log: {}", why.why())),
    }
    if feature.get("pending_hook").is_some_and(Value::is_true) {
        said.push("  failed lifecycle hook pending: run workflow-recover before continuing".into());
    }
    said
}

/// The first of a list, and how many more there are and where.
fn some(all: Vec<String>, most: usize, rest: &str) -> String {
    let more = if all.len() > most { format!(" (+{} more{rest})", all.len() - most) } else { String::new() };
    format!("{}{more}", all[..all.len().min(most)].join(", "))
}

fn setup(project: &Project, manifest: Option<&Value>) -> Option<String> {
    let Some(manifest) = manifest else { return Some("manifest: .agents/agentic.json is missing".into()) };
    let is = |name| manifest.get(name).is_some_and(Value::is_true);
    match (is("subagents"), is("_template_subagents_examples")) {
        (false, true) => Some("init: FRESH — run /init before feature work".into()),
        (false, false) => None,
        (true, true) => Some("init: PARTIAL — scaffolds remain, finish /init".into()),
        (true, false) => match pending::left(project.root(), project.root(), None) {
            Ok(left) if left.is_empty() => None,
            Ok(left) => Some(format!("init: ADAPTING — left to write: {} (./.agents/bootstrap.sh init --pending)", left.len())),
            Err(why) => Some(format!("init: what is left to write cannot be known: {}", why.why())),
        },
    }
}

fn size(project: &Project, relative: &str) -> Found<Option<u64>> {
    if !plain_path(relative) {
        return wrong(format!("{relative} is no path of the project"));
    }
    let found = look::seen(&project.root().join(path(relative)))?;
    Ok(found.filter(|found| found.is_file()).map(|found| found.len()))
}

fn kilobytes(bytes: u64) -> f64 {
    bytes as f64 / 1000.0
}

/// A line for each text that is over its budget, and for each budget that cannot be used.
fn budgets(project: &Project, manifest: &Value) -> Vec<String> {
    let mut said = Vec::new();
    let mut budgets: BTreeMap<String, (u64, bool)> =
        BUDGETS.iter().map(|(name, most, whole)| (name.to_string(), (*most, *whole))).collect();
    let asked = manifest.get("context_budget").filter(|asked| **asked != Value::Null);
    if asked.is_some_and(|asked| asked.dict().is_none()) {
        said.push("  context_budget is not an object: the budgets of SMFF are used".into());
    }
    for (name, most) in asked.and_then(Value::dict).unwrap_or_default() {
        match most {
            Value::Int(most) if *most > 0 => budgets.entry(name.clone()).or_insert((0, false)).0 = *most as u64,
            _ => said.push(format!("  context_budget: that of {name} is no whole number above 0, and is not used")),
        }
    }
    for (name, (most, whole)) in budgets {
        let bytes = match size(project, &name) {
            Ok(Some(bytes)) if bytes > most => bytes,
            Ok(_) => continue,
            Err(why) => {
                said.push(format!("  context_budget: {}", why.why()));
                continue;
            }
        };
        let action = if name == CURRENT {
            "keep only the live state; move the rest to progress/history.md".into()
        } else if archive::log(&name).is_some() {
            format!("./.agents/bootstrap.sh archive-log {name}")
        } else {
            "move detail into docs/ and link it".into()
        };
        let cost = if whole { "loaded every session" } else { "read its tail only" };
        said.push(format!("  {name} is {:.1} KB (budget {:.0} KB, {cost}): {action}", kilobytes(bytes), kilobytes(most)));
    }
    for role in manifest.get("subagents").and_then(Value::list).unwrap_or_default().iter().filter(|role| role.dict().is_some()) {
        let name = field(role, "name");
        let card = role.get("role_file").filter(|card| card.is_true()).map(str_of);
        match card.map_or(Ok(None), |card| size(project, &card)) {
            Ok(Some(bytes)) if bytes > ROLE => said.push(format!(
                "  role {name} is {:.1} KB (budget {:.0} KB, loaded whenever the role acts): move identity to SOUL.md and conventions to steering/",
                kilobytes(bytes),
                kilobytes(ROLE)
            )),
            Ok(_) => (),
            Err(why) => said.push(format!("  role {name}: {}", why.why())),
        }
        let length = role.get("description").map_or(0, |said| str_of(said).chars().count());
        if length > DESCRIPTION {
            said.push(format!("  role {name} description is {length} characters (budget {DESCRIPTION}, listed in every session): one sentence on what it does and when to use it"));
        }
    }
    said
}

fn current(project: &Project) -> Vec<String> {
    let text = match project.text(CURRENT) {
        Ok(text) => text.unwrap_or_default(),
        Err(why) => return vec![format!("--- {} ---", why.why())],
    };
    let whole = strip(&text);
    if whole.is_empty() {
        return Vec::new();
    }
    let shown = cut(whole, SHOWN);
    let mut said = vec![format!("--- {CURRENT} ---"), shown.trim_end().into()];
    if shown.len() < whole.len() {
        said.push(format!("[truncated: {SHOWN} of {} characters shown; the rest is in {CURRENT}]", whole.chars().count()));
    }
    said
}

pub fn brief(root: &str, running: Option<&str>) -> Found<String> {
    let project = Project::at(root)?;
    let (features, manifest) = (project.features()?, project.manifest()?);
    let mut said = vec!["SMFF brief".to_string()];
    said.push(match &features {
        None => "features: feature_list.json not found".into(),
        Some(features) => format!("features: {} — {}", features.len(), counts(features)),
    });
    let features = features.unwrap_or_default();
    let nothing = Value::Dict(Vec::new());
    let settings = manifest.as_ref().unwrap_or(&nothing);
    if settings.get("team_policy").is_some_and(Value::is_true) {
        said.push(
            "team_policy: `team` was retired: stay on this version, or take `team_policy` out of .agents/agentic.json".into(),
        );
    }
    let of = |wanted: &'static str| features.iter().filter(move |feature| status(feature) == wanted);
    if of("in_progress").next().is_none() {
        said.push("active: none".into());
    } else {
        let judge = judge::of(project.root(), running.unwrap_or_default());
        said.extend(of("in_progress").flat_map(|feature| active(&project, settings, &judge, feature)));
    }
    said.extend(records::damaged(project.root(), GIT).into_iter().map(|why| format!("record: {why}")));
    for (wanted, title, rest) in [
        ("spec_ready", "awaiting human approval", ": ./.agents/bootstrap.sh approvals"),
        ("blocked", "blocked", " in feature_list.json"),
    ] {
        let named = |feature: &Value| match project.spec(feature, None) {
            Ok(Some(folder)) => format!("{} ({folder}/)", label(feature)),
            Ok(None) => label(feature),
            Err(why) => format!("{} (its spec cannot be found: {})", label(feature), why.why()),
        };
        let found: Vec<String> = of(wanted).map(named).collect();
        if !found.is_empty() {
            said.push(format!("{title}: {}", some(found, WAITING, rest)));
        }
    }
    let next: Vec<String> = of("pending").map(label).collect();
    if !next.is_empty() {
        said.push(format!("next pending: {}", some(next, NEXT, "")));
    }
    let read = steering(settings);
    if !read.is_empty() {
        said.push(format!("steering (read what applies before changing code): {}", read.join(", ")));
    }
    said.extend(setup(&project, manifest.as_ref()));
    said.extend(current(&project));
    let over = budgets(&project, settings);
    if !over.is_empty() {
        said.push("--- context budget exceeded ---".into());
        said.extend(over);
    }
    Ok(said.join("\n"))
}
