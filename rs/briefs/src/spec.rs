//! `spec-check`: the order for who checks a spec before a person approves it, with what a program can see of it.
use base::error::Found;
use base::json::Value;

use crate::approvals::{facts, or_none};
use crate::project::{Project, field, label, steering};

/// The text, and the feature that it is of.
pub fn check(root: &str, id: Option<&str>) -> Found<(String, Value)> {
    let project = Project::at(root)?;
    let feature = project.feature(id)?;
    let features = project.features()?.unwrap_or_default();
    let found = facts(&project, &feature, &features)?;
    let spec = &found.folder;
    let mut said = vec![
        format!("# Spec check — {}", label(&feature)),
        String::new(),
        "You check a spec before a human approves it. You did not write it and you do not edit it:".into(),
        "report what would otherwise cost a fix round during implementation or review.".into(),
        String::new(),
        "## Read".into(),
        String::new(),
        format!("- `{spec}/requirements.md`, `{spec}/design.md`, `{spec}/tasks.md`"),
    ];
    let files: Vec<String> = project.manifest()?.iter().flat_map(steering).map(|file| format!("`{file}`")).collect();
    if !files.is_empty() {
        said.push(format!("- {}", files.join(", ")));
    }
    if !found.mentions.is_empty() {
        said.push("- Only the parts that touch this spec, in the specs it names:".into());
    }
    for other in features.iter().filter(|one| found.mentions.contains(&field(one, "id"))) {
        let id = field(other, "id");
        said.push(match project.spec(other, Some("tasks.md"))? {
            Some(folder) => format!("  - {id} `{folder}/`"),
            None => format!("  - {id} has no spec yet: what this one says of it cannot be checked"),
        });
    }
    said.extend([String::new(), "## Found by the script".into(), String::new()]);
    said.extend(or_none(found.gaps.iter().map(|gap| format!("- {gap}")).collect()));
    let names: Vec<&str> = found.questions.iter().map(|[name, ..]| name.as_str()).collect();
    let names = if names.is_empty() { String::new() } else { format!(" ({})", names.join(", ")) };
    said.extend([
        String::new(),
        format!("Open questions: {}{names}. Answers in the design: {}.", found.questions.len(), found.answers),
    ]);
    said.push(
        "
## What to check

1. The design and the tasks do what the requirements say: values, limits, orders, error
   codes, names. Quote both sides of each contradiction.
2. What it shares with the specs above agrees: fields, error codes, permissions, states,
   the meaning of numbers that compare, and which feature creates each file, module or crate.
3. Each requirement can be tested as written, and a task tests it.
4. Every choice a human must make is an open question with a proposed default; nothing is
   left to decide in the middle of implementation.
5. Each phase fits one fresh worker (about 120–150k tokens: a handful of tasks over a bounded
   set of files) and keeps its own tests; mechanical phases carry `(light)`.

## Report

- Verdict: READY or FIX FIRST.
- Each finding, most severe first: `file:line` against `file:line` (or the requirement), what
  goes wrong, and the wording you propose.
No style opinions and no rewrites of what is fine. At most 60 lines."
            .into(),
    );
    Ok((said.join("\n"), feature))
}
