//! `review-brief`: the order for who reviews a feature that another built, and the lenses of `.agents/reviews/`.
use base::chars::is_word;
use base::error::{Found, wrong};
use base::files::{entries, is_folder, join, real};
use base::json::Value;
use base::text::{from_os, strip};
use kernel::impl_log;

use crate::digest;
use crate::phase::MAP_FIRST;
use crate::project::{Project, label, short, steering};
use crate::tasks::requirements;

const LENSES: &str = ".agents/reviews";

struct Lens {
    name: String,
    use_when: String,
    body: String,
}

/// One file: its front matter, if it has one, and its text.
fn lens(stem: &str, text: &str) -> Lens {
    let text = text.replace("\r\n", "\n");
    let parts = text
        .strip_prefix("---\n")
        .and_then(|rest| rest.split_once("\n---").filter(|(_, body)| body.is_empty() || body.starts_with('\n')));
    let (front, body) = parts.unwrap_or(("", &text));
    let of = |wanted: &str| {
        let mut fields = front.lines().filter_map(|line| line.split_once(':')).filter(|(name, _)| name.chars().all(is_word));
        fields.find(|(name, _)| *name == wanted).map(|(_, value)| strip(value).to_string()).filter(|value| !value.is_empty())
    };
    Lens {
        name: of("name").unwrap_or_else(|| stem.into()),
        use_when: of("use_when").unwrap_or_default(),
        body: strip(body).into(),
    }
}

/// Those of SMFF and of the project. Of two with one name, the last.
fn lenses(project: &Project) -> Found<Vec<Lens>> {
    let root = from_os(project.root().as_os_str());
    let mut found: Vec<Lens> = Vec::new();
    if !is_folder(&join(&root, LENSES))? {
        return Ok(found);
    }
    for name in entries(&root, LENSES, std::slice::from_ref(&root))?.keys() {
        let Some(stem) = name.strip_suffix(".md") else { continue };
        let Some(text) = project.text(&format!("{LENSES}/{name}"))? else { continue };
        let one = lens(stem, &text);
        match found.iter_mut().find(|other| other.name == one.name) {
            Some(other) => *other = one,
            None => found.push(one),
        }
    }
    Ok(found)
}

/// `--lenses`.
pub fn list(root: &str) -> Found<String> {
    let all: Vec<String> = lenses(&Project::at(root)?)?.iter().map(|one| format!("{} — {}", one.name, one.use_when)).collect();
    Ok(if all.is_empty() { "no review lenses".into() } else { all.join("\n") })
}

/// The folder where the reviewer may break things: never the project itself.
fn copy(project: &Project, said: &str) -> Found<String> {
    let work = real(said);
    if !is_folder(&work)? {
        return wrong(format!("--workdir {said} is not a folder"));
    }
    if work == from_os(project.root().as_os_str()) {
        return wrong(
            "--workdir is the project, and the reviewer breaks things there: make a copy with `./.agents/bootstrap.sh review-copy`",
        );
    }
    Ok(work)
}

/// The text, and the feature that it is of.
pub fn brief(root: &str, id: Option<&str>, workdir: Option<&str>, wanted: &[&str]) -> Found<(String, Value)> {
    let project = Project::at(root)?;
    let feature = project.feature(id)?;
    let spec = project.spec_with_tasks(&feature)?;
    let mut said = vec![
        format!("# Review brief — {}", label(&feature)),
        String::new(),
        "You are the independent reviewer. You did not write this and you do not fix it:".into(),
        "you look for real defects and report them.".into(),
        String::new(),
    ];
    if let Some(work) = workdir.map(|work| copy(&project, work)).transpose()? {
        said.extend([
            format!("Work only inside `{work}`, a copy made for you. Build, add throwaway tests and break"),
            "things there freely. Do not touch the original repository, the network or git history.".into(),
            String::new(),
        ]);
    }
    said.extend(["## Read first".into(), String::new()]);
    said.push(format!("- `{spec}/requirements.md`, `{spec}/design.md`, `{spec}/tasks.md`"));
    let asked = project.text(&format!("{spec}/requirements.md"))?;
    let design = project.bytes(&format!("{spec}/design.md"))?.is_some();
    for (name, there) in [("requirements.md", asked.is_some()), ("design.md", design)] {
        if !there {
            said.push(format!("- `{spec}/{name}` is not there: stop and report it."));
        }
    }
    let log = impl_log::path(&feature);
    // Without a digest that is of this very log, the log itself says which lines to read.
    if let Ok(Some(digest)) = digest::fresh(&project, &log) {
        said.push(format!("- `{digest}`: a map of `{log}`, with the requirement-to-test names, declared deviations and"));
        said.push(format!("  review rounds. {MAP_FIRST}"));
    }
    said.extend(impl_log::pointers(
        project.root(),
        &log,
        &|sections| impl_log::for_review(sections),
        &|name| name.into(),
        "a review",
    ));
    let files: Vec<String> = project.manifest()?.iter().flat_map(steering).map(|file| format!("`{file}`")).collect();
    if !files.is_empty() {
        said.push(format!("- {}", files.join(", ")));
    }
    let blocks = requirements(&asked.unwrap_or_default());
    said.extend([String::new(), format!("## Requirements ({})", blocks.len()), String::new()]);
    said.extend(blocks.values().map(|block| {
        let first = block.lines().next().unwrap_or_default().trim_start_matches(['#', '-', '*', ' ']);
        format!("- {}", short(first, 120))
    }));
    said.push(
        "
## What to do

1. Run the project checks and the tests. Report failures verbatim.
2. For each requirement: does the code do what the text says, and would a test fail if it
   stopped? Prove a doubt by mutation: break the behaviour, run only the tests that cover it,
   revert, report survivors. One test process at a time: never several copies of the suite
   or the workspace at once, each can take hundreds of megabytes.
3. Look for what the tests do not exercise: input that panics or exhausts memory, missing
   authorisation or tenant checks, races, partial writes, secrets in output, swallowed errors.
4. Check the declared deviations are honest and nothing undeclared departs from the spec."
            .into(),
    );
    let all = if wanted.is_empty() { Vec::new() } else { lenses(&project)? };
    for name in wanted {
        let Some(one) = all.iter().find(|one| one.name == *name) else {
            let names: Vec<&str> = all.iter().map(|one| one.name.as_str()).collect();
            let names = if names.is_empty() { "none".into() } else { names.join(", ") };
            return wrong(format!("no review lens '{name}'; available: {names}"));
        };
        said.extend([String::new(), format!("## Lens: {name}"), String::new(), one.body.clone()]);
    }
    said.push(
        "
## Report

- Verdict: APPROVE or CHANGES REQUIRED.
- Findings by severity (blocker, major, minor): `file:line`, the requirement, a concrete
  scenario (input → wrong outcome), how you verified it, and the smallest correction.
- What you did not examine, and why. Never report it as clean.
- Requirements no test would defend against a regression.
- Suspicions you could not make concrete, in a separate short list.
No style opinions. No padding."
            .into(),
    );
    Ok((said.join("\n"), feature))
}
