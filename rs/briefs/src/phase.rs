//! The texts for a worker with a fresh context: one phase of a feature, or what to correct of the phase just finished.
use base::error::{Found, wrong};
use base::files::{is_folder, join, real};
use base::json::Value;
use base::text::{cut, from_os, lines, quoted, strip};
use kernel::impl_log;

use crate::digest;
use crate::project::{Project, field, label, steering};
use crate::tasks::{self, Phase};

const REQUIREMENT: usize = 900;
const SECTION: usize = 3000;
/// How to use the digest of a log.
pub const MAP_FIRST: &str = "Answer from it first; for more, read only the line range `[L<start>-<end>]` of the matching section \
     of the log; the whole log only if no section matches.";

/// Where the texts of a feature are, and where its code is.
pub struct Place<'a> {
    pub project: &'a Project,
    root: String,
    /// Only when it is not the project.
    elsewhere: Option<String>,
}

impl<'a> Place<'a> {
    pub fn of(project: &'a Project, workdir: Option<&str>) -> Found<Self> {
        let root = from_os(project.root().as_os_str());
        let work = workdir.map(real);
        if let (Some(work), Some(said)) = (&work, workdir)
            && !is_folder(work)?
        {
            return wrong(format!("--workdir {said} is not a folder"));
        }
        Ok(Self { project, elsewhere: work.filter(|work| *work != root), root })
    }

    pub fn work(&self) -> &str {
        self.elsewhere.as_deref().unwrap_or(&self.root)
    }

    /// A file of the project as the worker finds it: by its whole path when it works in another folder.
    fn shown(&self, relative: &str) -> String {
        if self.elsewhere.is_some() { join(&self.root, relative) } else { relative.into() }
    }

    fn said(&self) -> Vec<String> {
        let Some(work) = &self.elsewhere else { return Vec::new() };
        vec![
            format!("Work in `{work}`: the code of this feature is there. The spec and the steering stay in"),
            format!("`{}`; edit nothing there except the `[x]` marks of tasks.md.", self.root),
            String::new(),
        ]
    }

    fn steering(&self) -> Found<Option<String>> {
        let manifest = self.project.manifest()?;
        let files: Vec<String> = manifest.iter().flat_map(steering).map(|file| self.shown(&file)).collect();
        Ok((!files.is_empty()).then(|| format!("- Read before changing code: {}.", files.join(", "))))
    }
}

/// The folder of the spec of a feature and its phases, which are never none.
pub fn phases(project: &Project, feature: &Value) -> Found<(String, Vec<Phase>)> {
    let folder = project.spec_with_tasks(feature)?;
    let found = tasks::phases(&project.text(&format!("{folder}/tasks.md"))?.unwrap_or_default());
    if found.is_empty() { wrong(format!("{folder}/tasks.md has no tasks")) } else { Ok((folder, found)) }
}

/// The place of the phase that is asked for, by its number or a part of its title; or of the first that is open.
pub fn pick(found: &[Phase], wanted: Option<&str>) -> Found<usize> {
    let Some(wanted) = wanted else {
        return match found.iter().position(|phase| phase.tasks.iter().any(|task| !task.done)) {
            Some(at) => Ok(at),
            None => wrong("every task is checked: nothing left to brief"),
        };
    };
    if let Some(number) = wanted.parse::<usize>().ok().filter(|number| (1..=found.len()).contains(number)) {
        return Ok(number - 1);
    }
    let part = wanted.to_lowercase();
    let like: Vec<usize> = (0..found.len()).filter(|at| found[*at].title.to_lowercase().contains(&part)).collect();
    if let [one] = like[..] {
        return Ok(one);
    }
    let all: Vec<String> = found.iter().enumerate().map(|(at, phase)| format!("{}. {}", at + 1, phase.title)).collect();
    wrong(format!("--phase {} matches {} phases; phases: {}", quoted(wanted), like.len(), all.join("; ")))
}

/// What is under the first heading that has `wanted` in its title.
fn section(text: &str, wanted: &str) -> Option<String> {
    let mut level = None;
    let mut body = String::new();
    for line in lines(text) {
        let deep = line.len() - line.trim_start_matches('#').len();
        match (tasks::heading(line), level) {
            (Some(title), None) if title.to_lowercase().contains(wanted) => {
                level = Some(deep);
                continue;
            }
            (Some(_), Some(above)) if deep <= above => break,
            _ => (),
        }
        if level.is_some() {
            body.push_str(line.trim_end());
            body.push('\n');
        }
    }
    let body = strip(&body);
    let shown = cut(body, SECTION);
    let rest = if shown.len() < body.len() { "\n[truncated: read the section in the file]" } else { "" };
    (!body.is_empty()).then(|| format!("{}{rest}", shown.trim_end()))
}

fn cited(place: &Place, folder: &str, phase: &Phase) -> Found<Vec<String>> {
    let blocks = tasks::requirements(&place.project.text(&format!("{folder}/requirements.md"))?.unwrap_or_default());
    let open: Vec<_> = phase.tasks.iter().filter(|task| !task.done && !phase.delivers(task)).collect();
    let of = if open.is_empty() { phase.tasks.iter().collect() } else { open };
    let texts: Vec<&str> = of.iter().map(|task| task.text.as_str()).collect();
    let mut said = Vec::new();
    for number in tasks::cited(&texts.join(" ")) {
        said.push(match blocks.get(&number) {
            None => format!("R{number} — not found in requirements.md: stop and report it."),
            Some(block) if cut(block, REQUIREMENT).len() == block.len() => block.clone(),
            Some(block) => format!("{} […] (full text in requirements.md)", cut(block, REQUIREMENT).trim_end()),
        });
        said.push(String::new());
    }
    if said.is_empty() {
        said = vec!["None cited. Each task must still trace to a requirement: stop and report it.".into(), String::new()];
    }
    Ok(said)
}

/// What earlier work wrote in the log of the feature, by its lines.
fn recorded(place: &Place, log: &str, previous: Option<u64>) -> Vec<String> {
    let mut said = Vec::new();
    // Without a digest that is of this very log, the log itself says which lines to read.
    if let Ok(Some(digest)) = digest::fresh(place.project, log) {
        said.push(format!("- `{}` is a map of `{}`. {MAP_FIRST}", place.shown(&digest), place.shown(log)));
    }
    let choose = |sections: &[impl_log::Section]| impl_log::for_phase(sections, previous);
    said.extend(impl_log::pointers(place.project.root(), log, &choose, &|name| place.shown(name), "this phase"));
    said
}

/// The whole text of a phase.
pub fn brief(place: &Place, feature: &Value, folder: &str, found: &[Phase], at: usize) -> Found<String> {
    let phase = &found[at];
    let spec = place.shown(folder);
    let mut said = vec![
        format!("# Phase brief — {} — phase {}/{}: {}", label(feature), at + 1, found.len(), phase.title),
        String::new(),
        "You implement this phase and nothing else. This brief replaces reading the spec in full;".into(),
        format!("open `{spec}/design.md` only for the part a task needs."),
        String::new(),
    ];
    said.extend(place.said());
    said.extend(["## Tasks".into(), String::new()]);
    said.extend(phase.tasks.iter().map(|task| {
        let left = if !task.done && phase.delivers(task) { " (for `/done`: leave it)" } else { "" };
        format!("- [{}] {} — {}{left}", if task.done { 'x' } else { ' ' }, task.id, task.text)
    }));
    said.extend([String::new(), "## Requirements cited by the open tasks".into(), String::new()]);
    said.extend(cited(place, folder, phase)?);
    match place.project.text(&format!("{folder}/design.md"))? {
        None => said.extend([format!("`{spec}/design.md` is not there: stop and report it."), String::new()]),
        Some(design) => {
            if let Some(files) = section(&design, "affected files") {
                said.extend(["## Files the design names".into(), String::new(), files, String::new()]);
            }
        }
    }
    let log = impl_log::path(feature);
    said.extend(["## What earlier work recorded".into(), String::new()]);
    said.extend(recorded(place, &log, at.checked_sub(1).map(|before| impl_log::phase_number(before, &found[before].title))));
    said.extend([String::new(), "## Rules".into(), String::new()]);
    said.extend(place.steering()?);
    let most = impl_log::budget(place.project.root()).unwrap_or(impl_log::BUDGET);
    said.push(format!(
        "\
- Each requirement above ends with at least one test that fails if the behaviour breaks.
- Mark a task `[x]` in `{spec}/tasks.md` when it is done. Change nothing else in the spec.
- Run the tests of what you touched, not `./check.sh`: that is the delivery gate. One test
  process at a time: never parallel copies of the suite.
- Append one section for this phase to `{}`, headed `{}`, of at most {most} lines:
  `R<n>` → test lines, deviations with their reason, decisions, open items and what the next phase
  must know. No narrative, command output or code: the review and the next phase read it there.
- Do not change feature status, approve anything, or commit unless told to.
- A task that cannot be done as specified: stop and say why. Do not redesign.

## Report when done (short)

Tasks completed; `R<n>` → test names; files changed; deviations from the design and why;
anything the next phase must know. No narrative.",
        place.shown(&log),
        impl_log::phase_heading(at, &phase.title)
    ));
    Ok(said.join("\n"))
}

/// The text of what to correct after the phase `at`.
pub fn fix(place: &Place, feature: &Value, found: &[Phase], at: usize, findings: &[String]) -> Found<String> {
    let mut said = vec![
        format!("# Fix brief — {} — after phase {}/{}: {}", label(feature), at + 1, found.len(), found[at].title),
        String::new(),
        "The checks declared for the end of a phase fail. Fix what they report and nothing else:".into(),
        "do not start the next phase and do not change the spec.".into(),
        String::new(),
    ];
    said.extend(place.said());
    said.extend(["## What fails".into(), String::new(), "```".into()]);
    said.extend(findings.iter().cloned());
    said.extend(["```".into(), String::new(), "## Rules".into(), String::new()]);
    said.extend(place.steering()?);
    said.push(
        "\
- Run the failing command again in the work directory until it passes.
- Do not change feature status, approve anything, or commit unless told to.
- If the cause is in the spec or in the design of an earlier phase, stop and say why. Do not redesign.

## Report when done (short)

What failed, the cause, files changed, the command that now passes. No narrative."
            .into(),
    );
    Ok(said.join("\n"))
}

/// `phase-brief`.
pub fn phase_brief(root: &str, id: Option<&str>, wanted: Option<&str>, workdir: Option<&str>) -> Found<String> {
    let project = Project::at(root)?;
    let feature = project.to_build(id)?;
    let place = Place::of(&project, workdir)?;
    let (folder, found) = phases(&project, &feature)?;
    let at = pick(&found, wanted)?;
    brief(&place, &feature, &folder, &found, at)
}

/// Whether a phase is for a smaller model, by its title.
pub fn light(phase: &Phase) -> bool {
    phase.title.to_lowercase().contains("(light)")
}

/// The name of a feature for who runs its checks.
pub fn name(feature: &Value) -> String {
    field(feature, "name")
}
