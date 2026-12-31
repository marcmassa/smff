//! `next-phase`: one step of the loop that builds a feature. What is built is checked first; then it gives the next phase, what to
//! correct, or says that all is built. A check that fails or gives no answer never gives a phase.
use std::path::Path;
use std::time::Duration;

use base::error::{Found, Trouble, wrong};
use base::json::{Value, pretty};
use base::text::{path, utf8};
use checks::phase::{Report, of_stage, phase};
use checks::{limits, turns};
use kernel::judge::{self, Judge};
use kernel::{events, impl_log};

use crate::phase::{self as texts, Place, light, name};
use crate::project::Project;
use crate::{passed, records, tasks};

/// What Git may take, for all that is asked before the checks.
const GIT: Duration = Duration::from_secs(60);

pub struct Asked<'a> {
    pub root: &'a str,
    pub id: Option<&'a str>,
    pub workdir: Option<&'a str>,
    pub checks: bool,
    pub brief: bool,
}

/// Why there is no step.
pub enum Stop {
    /// Nobody can say what passed: the program is another one, or an update was cut.
    Judge(Trouble),
    Other(Trouble),
}

impl From<Trouble> for Stop {
    fn from(why: Trouble) -> Self {
        Self::Other(why)
    }
}

pub enum State {
    Build { at: usize, title: String, light: bool, open: Vec<String> },
    Fix { at: usize, title: String, findings: Vec<String>, failed: Vec<String> },
    Done { closure: Vec<String> },
}

pub struct Step {
    /// `id`, `name` and `agent`, as the list has them.
    feature: [Value; 3],
    phases: usize,
    workdir: String,
    advice: Vec<String>,
    state: State,
    brief: Option<String>,
    /// The phases whose checks passed, to be recorded.
    passed: Vec<usize>,
}

fn judged(root: &Path, running: Option<&str>) -> Result<Judge, Stop> {
    let (root, running) = (root.to_path_buf(), running.unwrap_or_default().to_string());
    records::timely(GIT, move || judge::of(&root, &running)).map_err(Stop::Judge)
}

/// Where the checks run: in the folder of the code, with the program and the checks of the project.
fn there(judge: &Judge, work: &str) -> Found<Judge> {
    let (judge, work) = (judge.clone(), path(work));
    records::timely(GIT, move || judge.for_worktree(&work))
}

pub fn next(asked: &Asked, running: Option<&str>) -> Result<Step, Stop> {
    let project = Project::at(asked.root)?;
    let judge = if asked.checks { Some(judged(project.root(), running)?) } else { None };
    let feature = project.to_build(asked.id)?;
    project.approved(&feature)?;
    let place = Place::of(&project, asked.workdir)?;
    let (folder, found) = texts::phases(&project, &feature)?;
    // The phase that was built wrote in the log. No step stops for its digest.
    let _ = insight::refresh_digests(project.root());
    let mut advice = impl_log::over_budget(project.root(), Some(&[name(&feature)]));
    advice.extend(records::damaged(project.root(), GIT));
    if let Some(Err(why)) = judge.as_ref().map(|judge| proofs::noted(judge, &feature)) {
        advice.push(why.why());
    }
    let complete = |at: &usize| found[*at].tasks.iter().all(|task| task.done || found[*at].delivers(task));
    let built = |at: &usize| complete(at) && found[*at].tasks.iter().any(|task| !found[*at].delivers(task));
    let pending = (0..found.len()).find(|at| !complete(at));
    let of = |key| feature.get(key).cloned().unwrap_or(Value::Null);
    let step = |state, brief, passed| Step {
        feature: ["id", "name", "agent"].map(of),
        phases: found.len(),
        workdir: place.work().into(),
        advice,
        state,
        brief,
        passed,
    };
    let all: Vec<usize> = (0..found.len()).filter(built).collect();
    let mut good = Vec::new();
    if let (Some(judge), Some(last)) = (&judge, all.last()) {
        turns::within(std::env::var_os(limits::SESSION).as_deref())?;
        let mut report = Report::default();
        let checked = there(judge, place.work())?;
        let passed = phase(&checked, pace::planner, Some(&name(&feature)), false, &mut report)?;
        turns::proceed()?;
        // An update may have begun while they ran.
        judged(project.root(), running)?;
        let at = *all.iter().rfind(|at| pending.is_none_or(|open| **at < open)).unwrap_or(last);
        if !passed || !report.failed.is_empty() {
            let brief = asked.brief.then(|| texts::fix(&place, &feature, &found, at, &report.said)).transpose()?;
            let title = found[at].title.clone();
            return Ok(step(State::Fix { at, title, findings: report.said, failed: report.failed }, brief, Vec::new()));
        }
        // With no check of the project for a phase, nothing passed. A log that cannot be read gets no line: it could be the second.
        if !of_stage(checked.home(), "phase")?.is_empty() {
            good = passed::unrecorded(project.root(), &of("id"), at, &all).unwrap_or_default();
        }
    }
    let Some(at) = pending else {
        let lost = tasks::loose(&project.text(&format!("{folder}/tasks.md"))?.unwrap_or_default());
        let lost: Vec<String> = lost.iter().filter(|one| !one.delivers).map(tasks::Loose::said).collect();
        if !lost.is_empty() {
            return Err(Stop::Other(Trouble::Other(format!(
                "{folder}/tasks.md has open checkboxes without T<n>, which nobody was given: {}. Do each one and mark it [x]; or a \
                 person approves the text again with its T<n>",
                lost.join("; ")
            ))));
        }
        let left = found.iter().flat_map(|phase| phase.tasks.iter().filter(|task| !task.done && phase.delivers(task)));
        return Ok(step(State::Done { closure: left.map(|task| task.id.clone()).collect() }, None, good));
    };
    let phase = &found[at];
    let open = phase.tasks.iter().filter(|task| !task.done && !phase.delivers(task)).map(|task| task.id.clone()).collect();
    let brief = asked.brief.then(|| texts::brief(&place, &feature, &folder, &found, at)).transpose()?;
    Ok(step(State::Build { at, title: phase.title.clone(), light: light(phase), open }, brief, good))
}

fn list(all: &[String]) -> Value {
    Value::List(all.iter().cloned().map(Value::Text).collect())
}

fn int(number: usize) -> Value {
    Value::Int(number as i64)
}

impl Step {
    /// What the loop of an agent reads. Its fields are a contract with it.
    pub fn json(&self) -> Found<String> {
        let [id, name, agent] = self.feature.clone();
        let mut fields = vec![
            ("feature", id),
            ("name", name),
            ("agent", agent),
            ("phases", int(self.phases)),
            ("workdir", Value::Text(self.workdir.clone())),
            ("advice", list(&self.advice)),
        ];
        let text = |said: &str| Value::Text(said.into());
        match &self.state {
            State::Build { at, title, light, open } => fields.extend([
                ("state", text("build")),
                ("phase", int(at + 1)),
                ("title", text(title)),
                ("light", Value::Bool(*light)),
                ("open_tasks", list(open)),
            ]),
            State::Fix { at, title, findings, failed } => fields.extend([
                ("state", text("fix")),
                ("phase", int(at + 1)),
                ("title", text(title)),
                ("findings", list(findings)),
                ("failed_checks", list(failed)),
            ]),
            State::Done { closure } => fields.extend([("state", text("done")), ("closure", list(closure))]),
        }
        fields.extend(self.brief.as_deref().map(|brief| ("brief", text(brief))));
        let mut out = String::new();
        pretty(&Value::Dict(fields.into_iter().map(|(name, value)| (name.into(), value)).collect()), 0, &mut out)?;
        match utf8(&out) {
            Some(out) => Ok(out.into_owned()),
            None => wrong("a name in the step is not UTF-8, and JSON cannot have it"),
        }
    }

    pub fn text(&self) -> String {
        let total = self.phases;
        let mut said = match &self.state {
            State::Done { closure } => {
                let left = if closure.is_empty() {
                    String::new()
                } else {
                    format!(" (closure tasks for /done: {})", closure.join(", "))
                };
                let id = kernel::python::str_of(&self.feature[0]);
                format!("next: done — every phase of {id} is complete and its checks pass; hand it to /done{left}")
            }
            State::Fix { at, title, .. } => format!("next: fix — the phase checks fail after phase {}/{total}: {title}", at + 1),
            State::Build { at, title, open, .. } => {
                format!("next: build phase {}/{total}: {title} (open: {})", at + 1, open.join(", "))
            }
        };
        for line in &self.advice {
            said.push('\n');
            said.push_str(line);
        }
        if let Some(brief) = &self.brief {
            said.push_str("\n\n");
            said.push_str(brief);
        }
        said
    }

    /// Tells it to the modules that listen. Their failure changes nothing.
    pub fn tell(&self, root: &str) {
        let none: &[String] = &[];
        let (verdict, phase, failed) = match &self.state {
            State::Build { at, .. } => ("build", at + 1, none),
            State::Fix { at, failed, .. } => ("checks_failed", at + 1, failed.as_slice()),
            State::Done { .. } => ("done", self.phases, none),
        };
        let id = self.feature[0].clone();
        let mut fields = vec![
            ("feature_id".to_string(), id.clone()),
            ("phase".into(), int(phase)),
            ("phases".into(), int(self.phases)),
            ("verdict".into(), Value::Text(verdict.into())),
        ];
        if !failed.is_empty() {
            fields.push(("failed_checks".into(), list(failed)));
        }
        let mut log = fields.clone();
        log.extend([("feature".into(), id.clone()), ("result".into(), Value::Text(verdict.into()))]);
        if let Ok(project) = Project::at(root) {
            // Only for the log, and before the step: what is said last of a feature is what it does now.
            for at in &self.passed {
                let passed = [
                    ("feature".into(), id.clone()),
                    ("phase".into(), int(at + 1)),
                    ("phases".into(), int(self.phases)),
                    ("result".into(), Value::Text("pass".into())),
                ];
                events::emit(project.root(), "phase checked", None, Some(&passed), insight::LISTENERS);
            }
            events::emit(project.root(), "phase checked", Some(&fields), Some(&log), insight::LISTENERS);
        }
    }
}
