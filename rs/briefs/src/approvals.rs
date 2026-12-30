//! `approvals`: the specs that wait for the person, with what a reader would count by hand. It approves nothing.
use std::collections::BTreeSet;

use base::chars::is_word;
use base::error::{Found, wrong};
use base::json::Value;
use base::text::lines;
use kernel::workflow_store::FEATURE_LIST;

use crate::project::{Project, field, short, status};
use crate::tasks::{Phase, Task, cited, loose, phases, requirements, row};

/// More tasks than one worker does well in one phase.
const PHASE_TASKS: usize = 6;

/// What one spec has, and what it lacks.
pub struct Facts {
    /// Where the spec is.
    pub folder: String,
    pub requirements: usize,
    pub tasks: usize,
    phases: usize,
    light: usize,
    largest: usize,
    /// Name, question and proposal.
    pub questions: Vec<[String; 3]>,
    pub answers: usize,
    /// The other features that its texts name.
    pub mentions: Vec<String>,
    pub gaps: Vec<String>,
}

/// Whether a text has an id by itself, and not as a part of another word or name.
fn names(text: &str, id: &str) -> bool {
    let joins = |one: char| is_word(one) || one == '-';
    text.match_indices(id).any(|(at, _)| !text[..at].ends_with(joins) && !text[at + id.len()..].starts_with(joins))
}

pub fn facts(project: &Project, feature: &Value, features: &[Value]) -> Found<Facts> {
    let folder = project.spec_with_tasks(feature)?;
    let mut gaps = Vec::new();
    let mut read = |name: &str| -> Found<String> {
        let text = project.text(&format!("{folder}/{name}"))?;
        if text.is_none() {
            gaps.push(format!("{name} is not there"));
        }
        Ok(text.unwrap_or_default())
    };
    let (asked, design, tasks) = (read("requirements.md")?, read("design.md")?, read("tasks.md")?);
    let found = phases(&tasks);
    let all: Vec<&Task> = found.iter().flat_map(|phase| &phase.tasks).collect();
    let defined: BTreeSet<u64> = requirements(&asked).into_keys().collect();
    let covered: BTreeSet<u64> = all.iter().flat_map(|task| cited(&task.text)).collect();
    gaps.extend(defined.difference(&covered).map(|one| format!("R{one} has no task")));
    gaps.extend(covered.difference(&defined).map(|one| format!("R{one} is cited by a task but not defined")));
    gaps.extend(loose(&tasks).iter().map(|one| {
        format!("tasks.md line {} is an open checkbox without T<n>, which nobody is given: {}", one.line, short(&one.text, 90))
    }));
    let work = |phase: &Phase| phase.tasks.iter().filter(|task| !phase.delivers(task)).count();
    for phase in found.iter().filter(|phase| work(phase) > PHASE_TASKS) {
        gaps.push(format!("phase \"{}\" holds {} tasks (more than {PHASE_TASKS})", short(&phase.title, 60), work(phase)));
    }
    let question = |(name, cells): (String, Vec<&str>)| {
        let cell = |at: usize| cells.get(at).copied().unwrap_or_default().to_string();
        [name, cell(0), cell(1)]
    };
    let others = features.iter().filter_map(|other| other.get("id").and_then(Value::text));
    let own = feature.get("id").and_then(Value::text);
    let mentioned =
        |id: &&str| !id.is_empty() && Some(*id) != own && [&asked, &design, &tasks].iter().any(|text| names(text, id));
    Ok(Facts {
        requirements: defined.len(),
        tasks: all.len(),
        phases: found.len(),
        light: found.iter().filter(|phase| phase.title.to_lowercase().contains("(light)")).count(),
        largest: found.iter().map(work).max().unwrap_or_default(),
        questions: lines(&asked).chain(lines(&design)).filter_map(|line| row(line, 'Q')).map(question).collect(),
        answers: lines(&design).filter(|line| row(line, 'A').is_some()).count(),
        mentions: others.filter(mentioned).map(String::from).collect(),
        gaps,
        folder,
    })
}

pub fn or_none(lines: Vec<String>) -> Vec<String> {
    if lines.is_empty() { vec!["None.".into()] } else { lines }
}

fn chosen<'a>(features: &'a [Value], ids: &[String]) -> Found<Vec<&'a Value>> {
    if ids.is_empty() {
        return Ok(features.iter().filter(|feature| status(feature) == "spec_ready").collect());
    }
    let is = |feature: &Value, id: &String| ["id", "name"].iter().any(|key| feature.get(key).and_then(Value::text) == Some(id));
    if let Some(id) = ids.iter().find(|id| !features.iter().any(|feature| is(feature, id))) {
        return wrong(format!("no feature {id} in {FEATURE_LIST}"));
    }
    Ok(features.iter().filter(|feature| ids.iter().any(|id| is(feature, id))).collect())
}

/// The specs of these features, or every one that waits.
pub fn approvals(root: &str, ids: &[String], questions: bool) -> Found<String> {
    let project = Project::at(root)?;
    let Some(features) = project.features()? else { return wrong(format!("{FEATURE_LIST} not found")) };
    let chosen = chosen(&features, ids)?;
    if chosen.is_empty() {
        return Ok("No spec awaits approval.".into());
    }
    let waiting = if chosen.iter().all(|feature| status(feature) == "spec_ready") { " awaiting approval" } else { "" };
    let mut said = vec![
        format!("# Specs{waiting} ({})", chosen.len()),
        String::new(),
        "| Feature | Name | R | Tasks | Phases (light, largest) | Questions | Assumptions | Mentions |".into(),
        "|---|---|---|---|---|---|---|---|".into(),
    ];
    let (mut gaps, mut open) = (Vec::new(), Vec::new());
    for feature in chosen {
        let (id, found) = (field(feature, "id"), facts(&project, feature, &features)?);
        said.push(format!(
            "| {id} | {} | {} | {} | {} ({}, {}) | {} | {} | {} |",
            field(feature, "name"),
            found.requirements,
            found.tasks,
            found.phases,
            found.light,
            found.largest,
            found.questions.len(),
            found.answers,
            if found.mentions.is_empty() { "—".into() } else { found.mentions.join(", ") }
        ));
        gaps.extend(found.gaps.iter().map(|gap| format!("- {id}: {gap}")));
        open.extend(["".into(), format!("## {id} open questions"), "".into()]);
        open.extend(or_none(
            found
                .questions
                .iter()
                .map(|[name, text, proposal]| {
                    let proposal = if proposal.is_empty() { "—".into() } else { short(proposal, 120) };
                    format!("- {name} {} → default: {proposal}", short(text, 160))
                })
                .collect(),
        ));
    }
    said.extend(["".into(), "## Gaps found by the script".into(), "".into()]);
    said.extend(or_none(gaps));
    if questions {
        said.extend(open);
    }
    said.extend([
        "".into(),
        "Counted from the files. Shared contracts between the mentioned specs are not checked here:".into(),
        "that is `spec-check`, before spec_ready.".into(),
    ]);
    Ok(said.join("\n"))
}
