//! `continuous.py`: the checks at the end of a phase. `on-edit` runs its own with the same `each`, `fire` and `phase`.
use std::env;
use std::io::{self, Write};
use std::path::{Path, PathBuf};
use std::process::Stdio;
use std::time::Duration;

use base::error::{Found, Trouble, wrong};
use base::json::{Value, pretty};
use base::text::{from_os, lines, path, quoted, strip, utf8};
use kernel::python::{self, os_error};
use kernel::{impl_log, look, optional};

use crate::limits::Pool;
use crate::quality::{self, Told, declared_checks, files::manifest, proceed, set, warn};
use crate::run::identifier;
use crate::{Asked, Check, Judge, Name, Outcome, Planner, Simple, Stage, cache, edit, inputs, judge, stacks, turns};

#[path = "phase_tasks.rs"]
pub mod tasks;

const SHOWN: usize = 15;

/// What there is to say of a run, and the ids of the required checks that failed.
#[derive(Debug, Default)]
pub struct Report {
    pub said: Vec<String>,
    pub failed: Vec<String>,
    /// Wait only a moment for a turn, and go on after an error, which is given at the end. Without a turn nothing else runs,
    /// nothing failed, and `waits` says it.
    pub now: bool,
    pub waits: bool,
}

impl Report {
    fn busy(&mut self, what: &str) {
        self.waits = true;
        self.said.push(format!("[SKIP] {what}: no free checks slot, so it did not run; the next edit asks again"));
    }
}

/// The checks of a stage that `root` declares.
pub fn of_stage(root: &Path, stage: &str) -> Found<Vec<Check>> {
    let mut found = vec![];
    for check in declared_checks(root, false)? {
        if check.dict().is_none() {
            return wrong("quality_checks: a check must be an object");
        }
        if inputs::stages_of(&check)?.iter().any(|s| s == stage) {
            identifier(&check)?;
            found.push(check);
        }
    }
    Ok(found)
}

// One that names {file} runs once for each of `files`, and its result is kept apart: none of them, and it does not run.
fn instances(check: &Check, files: &dyn Fn(&Check) -> Found<Vec<Name>>) -> Found<Vec<Check>> {
    let mut one = check.clone();
    set(&mut one, "required", Value::Bool(true))?;
    let command = check.get("command").and_then(Value::list).unwrap_or_default();
    if !command.iter().any(|part| part.text().is_some_and(|s| s.contains("{file}"))) {
        return Ok(vec![one]);
    }
    let id = identifier(check)?;
    let of = |file: Name| {
        let mut one = one.clone();
        let part = |part: &Value| part.text().map_or_else(|| part.clone(), |s| Value::Text(s.replace("{file}", &file)));
        set(&mut one, "id", Value::Text(format!("{id} {file}")))?;
        set(&mut one, "command", Value::List(command.iter().map(part).collect()))?;
        // A name is no pattern: `[id].ts` would not match itself, and a change of it would not be seen.
        let exact = file.replace('[', "[[]").replace('*', "[*]").replace('?', "[?]");
        set(&mut one, "paths", Value::List(vec![Value::Text(exact)]))?;
        Ok(one)
    };
    files(check)?.into_iter().map(of).collect()
}

/// Each check in its order, whatever the others gave: whether they all passed. What passed is kept in `place`.
pub fn each(
    place: &Judge,
    planner: Planner,
    checks: &[Check],
    files: &dyn Fn(&Check) -> Found<Vec<Name>>,
    report: &mut Report,
) -> Found<bool> {
    let pool = if report.now { Pool::Now } else { Pool::Checks };
    if report.waits {
        report.busy("the checks here");
        return Ok(true);
    }
    let decides = Simple { worktree: place.root(), planner };
    let asked = Asked::new(place.home().into(), Stage::Phase);
    let needed = checks.iter().any(|c| c.get("stack").is_some_and(Value::is_true));
    let mut stacks = needed.then(|| quality::run_stacks(place.root())).transpose()?;
    let result = (|| {
        let mut passed = true;
        let mut wrong = None;
        for check in checks {
            for one in instances(check, files)? {
                let told = Told { quiet: true, shown: 4000, pool };
                let result = match quality::one(&decides, place, &asked, stacks.as_mut(), &one, told) {
                    Err(e) if report.now && turns::none_free(&e) => {
                        report.busy(identifier(&one)?);
                        return wrong.map_or(Ok(passed), Err);
                    }
                    Err(e) if report.now && !matches!(e, Trouble::Stopped(_)) => {
                        cache::current(place)?;
                        report.said.extend(wrong.replace(e).map(|e| format!("[FAIL] {e}")));
                        continue;
                    }
                    result => result?,
                };
                findings(&result.lines, result.passed, &mut report.said);
                if !result.passed {
                    passed = false;
                    report.failed.push(identifier(check)?.into());
                }
            }
        }
        wrong.map_or(Ok(passed), Err)
    })();
    quality::close(place, stacks, result)
}

fn no_tool(line: &str) -> bool {
    let line = line.trim_end_matches(base::chars::is_space);
    let timed = line.strip_suffix(" s)").and_then(|s| s.rsplit_once(" (")).filter(|(_, time)| {
        let number = |s: &str| !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit());
        time.split_once('.').is_some_and(|(whole, tenth)| number(whole) && tenth.len() == 1 && number(tenth))
    });
    timed.map_or(line, |(s, _)| s).ends_with("exit 127")
}

/// The first and the last lines of a check that failed.
fn findings(result: &[String], passed: bool, said: &mut Vec<String>) {
    let text = result.join("\n");
    let all: Vec<_> = lines(strip(&text)).collect();
    let Some((first, rest)) = all.split_first().filter(|_| !passed) else { return };
    if no_tool(first) {
        let name = first.split_once(']').map_or(*first, |(_, s)| s);
        let name = strip(name.split('(').next().unwrap_or_default());
        said.push(format!(
            "{name} not run: a tool it needs is not installed in this tree (exit 127); install the project dependencies there"
        ));
    } else {
        said.push((*first).into());
        said.extend(rest[rest.len().saturating_sub(SHOWN)..].iter().map(|s| (*s).into()));
    }
}

/// The result before what was said of its stack, and without the packages that it reached. Whether it has a result.
fn result_first(all: Vec<String>) -> (bool, Vec<String>) {
    let found = all.iter().position(|s| ["[PASS] ", "[FAIL] ", "[SKIP] "].iter().any(|mark| s.starts_with(mark)));
    let mut before = all;
    let mut lines = before.split_off(found.unwrap_or(0));
    before.retain(|s| !s.starts_with("[INFO] "));
    let rest = lines.split_off(lines.len().min(1));
    lines.extend(before);
    lines.extend(rest);
    (found.is_some(), lines)
}

/// Also what the planner says, with its own reason, after a limit.
const UNWELL: &str = "[FAIL] the checks of the phase did not end well";

/// The end of a phase in a project with a plan. Its run ended well only if the planner says so: an error of it is a finding,
/// and a stop goes on.
fn planned(place: &Judge, planner: Planner, report: &mut Report) -> Found<bool> {
    let root = place.home();
    let plan = planner(place.root());
    let refused = optional::gate(root, "pace", "check_plan").and_then(|()| plan.wrong(&declared_checks(root, true)?));
    if let Some(why) = refused.unwrap_or_else(|e| Some(e.to_string())) {
        report.said.push(format!("[FAIL] check plan: {why}"));
        return Ok(false);
    }
    let Report { said, failed, .. } = report;
    let earlier = failed.len();
    let (mut more, mut told) = (vec![], false);
    let ran = plan.run(place, &Asked::new(root.into(), Stage::Phase), &mut |item| {
        match item {
            Outcome::Lines(lines) => {
                told |= lines.iter().any(|s| s.starts_with(UNWELL));
                more.extend(lines);
            }
            Outcome::Check { id, required, result, .. } => {
                let (has, lines) = result_first(result.lines);
                if result.succeeded {
                    more.extend(lines.into_iter().skip(usize::from(has)));
                    return Ok(());
                }
                if required && !lines.first().is_some_and(|s| s.starts_with("[SKIP] ")) && !failed[earlier..].contains(&id) {
                    failed.push(id);
                }
                findings(&lines, false, said);
            }
        }
        Ok(())
    });
    let good = failed.len() == earlier;
    let (passed, why) = match ran {
        Err(stop @ Trouble::Stopped(_)) => return Err(stop),
        Err(e) => (false, Some(e.to_string())),
        Ok(passed) => (passed && good, (!passed && good && !told).then(|| "exit 1".into())),
    };
    said.extend(why.map(|why| format!("{UNWELL}: {why}")));
    said.extend(more);
    Ok(passed)
}

/// The hooks that the project hangs on an event: whether they ended well, and their last lines.
pub fn fire(root: &Path, event: &str, variable: (&str, &str)) -> Found<(bool, String)> {
    let manifest = manifest(root)?;
    let wanted = |hook: &Value| hook.get("event").and_then(Value::text) == Some(event);
    match manifest.get("hooks") {
        Some(Value::List(hooks)) if hooks.iter().any(wanted) => (),
        Some(value @ (Value::Bool(_) | Value::Int(_) | Value::Big(_) | Value::Float(_))) if value.is_true() => {
            return wrong("hooks must be an array");
        }
        _ => return Ok((true, String::new())),
    }
    let runner = root.join("hooks/run-hooks.sh");
    match look::seen(&runner)? {
        Some(found) if found.is_file() => (),
        // A link to nothing is there, and nobody knows what it had to run.
        None if look::entry(&runner)?.is_none() => return Ok((true, String::new())),
        _ => return wrong("hooks/run-hooks.sh is not a regular file"),
    }
    let mut command = quality::launch();
    command.argv = vec![runner.into(), event.into()];
    command.cwd = Some(root.into());
    // The system would stop, for ever, a hook that reads or sets the terminal from another group.
    command.stdin = Stdio::null();
    command.env.insert(variable.0.into(), path(variable.1).into());
    let ended = stacks::run(command, Duration::MAX, stacks::Action::Hook, true, &turns::stopped)?;
    let text = python::utf8(ended.stdout)?;
    let all: Vec<_> = lines(strip(&text)).collect();
    Ok((ended.status.success(), all[all.len().saturating_sub(SHOWN)..].join("\n")))
}

/// The phase checks that the home of `place` declares, run where the code is. With `advise`, the sections of the log over their budget
/// are said too, and never change the result.
pub fn phase(place: &Judge, planner: Planner, feature: Option<&str>, advise: bool, report: &mut Report) -> Found<bool> {
    let root = place.home();
    let feature = feature.filter(|s| !s.is_empty());
    let mut passed = if optional::settings_on(root, "pace", root)?.is_empty() {
        let checks = of_stage(root, "phase")?;
        checks.is_empty() || each(place, planner, &checks, &|_| Ok(vec![]), report)?
    } else if report.now && (report.waits || !turns::free()?) {
        report.busy("the checks of the phase");
        true
    } else {
        planned(place, planner, report)?
    };
    if report.waits {
        return Ok(passed);
    }
    let (good, said) = fire(root, "on_phase_complete", ("FEATURE_NAME", feature.unwrap_or_default()))?;
    if !good {
        passed = false;
        report.said.push(said);
    }
    if advise {
        report.said.extend(impl_log::over_budget(root, feature.map(|s| [s.to_owned()]).as_ref().map(|s| &s[..])));
    }
    Ok(passed)
}

#[derive(Default)]
pub(crate) struct Options {
    pub root: PathBuf,
    feature: Option<String>,
    pub workdir: Option<PathBuf>,
    pub json: bool,
    pub reply: bool,
    pub files: Vec<Name>,
    pub changed: bool,
    pub event: bool,
}

// The three actions of continuous.py take the options of all.
pub(crate) fn options(args: &[String]) -> Found<Options> {
    let mut o = Options { root: ".".into(), ..Options::default() };
    let flags = ["--changed", "--hook-input", "--reply-json", "--json"];
    quality::options(args, &flags, &["--root", "--file", "--feature-name", "--workdir"], |name, value| match name {
        "--root" => o.root = path(value),
        "--feature-name" => o.feature = Some(value.into()),
        "--workdir" => o.workdir = Some(path(value)),
        "--reply-json" => o.reply = true,
        "--json" => o.json = true,
        "--file" => o.files.push(value.into()),
        "--changed" => o.changed = true,
        _ => o.event = true,
    })?;
    Ok(o)
}

impl Options {
    pub fn root(&self) -> Found<PathBuf> {
        self.root.canonicalize().map_err(|e| os_error(&e, &self.root))
    }
}

/// What was found, for a person.
pub(crate) fn tell(report: &Report, passed: bool) {
    if !report.said.is_empty() {
        warn(report.said.iter().filter(|s| !s.is_empty()).map(String::as_str).collect::<Vec<_>>().join("\n"));
    }
    if !passed {
        warn("advisory: fix when convenient; ./check.sh enforces it at delivery".into());
    }
}

fn print(text: &str) -> Found<()> {
    let mut out = io::stdout().lock();
    writeln!(out, "{text}")?;
    Ok(out.flush()?)
}

/// What `next-phase` takes of it: where the checks ran, what was found and which ones failed, as it prints them itself.
fn answer(place: &Judge, report: Report) -> Found<String> {
    let list = |all: Vec<String>| Value::List(all.into_iter().map(Value::Text).collect());
    let value = Value::Dict(vec![
        ("workdir".into(), Value::Text(from_os(place.root().as_os_str()))),
        ("findings".into(), list(report.said)),
        ("failed_checks".into(), list(report.failed)),
    ]);
    let mut out = String::new();
    pretty(&value, 0, &mut out)?;
    match utf8(&out) {
        Some(text) => Ok(text.into_owned()),
        None => wrong("a name of the result is not UTF-8"),
    }
}

/// 0 when it passed, 2 when not. Without its JSON, a caller that asked for it knows nothing.
pub(crate) fn main(args: &[String], running: Option<&str>, planner: Planner) -> Found<u8> {
    turns::listen()?;
    let o = options(args)?;
    let home = judge::of(&o.root()?, running.unwrap_or_default())?;
    let run = || -> Found<u8> {
        let place = match &o.workdir {
            Some(tree) => home.for_worktree(&env::current_dir()?.join(tree))?,
            None => home.clone(),
        };
        let mut report = Report::default();
        let passed = phase(&place, planner, o.feature.as_deref(), !o.json, &mut report)?;
        proceed()?;
        cache::current(&place)?;
        let code = if passed { 0 } else { 2 };
        let left: Vec<_> = edit::pending(home.root()).iter().map(|name| quoted(name)).collect();
        if !left.is_empty() {
            warn(format!("[NOTE] edits to check again: {}", left.join(", ")));
        }
        if o.json {
            print(&answer(&place, report)?)?;
            return Ok(code);
        }
        tell(&report, passed);
        if o.reply {
            print("{}")?;
            return Ok(0);
        }
        Ok(code)
    };
    quality::answered(&home, "continuous checks", run())
}

pub(crate) fn suggest(args: &[String]) -> Found<u8> {
    let root = options(args)?.root()?;
    let run = || {
        let mut out = String::new();
        pretty(&Value::List(tasks::suggest(&root)?), 0, &mut out)?;
        print(&out)
    };
    Ok(run().map_or_else(
        |e| {
            warn(format!("[FAIL] continuous checks: {e}"));
            1
        },
        |()| 0,
    ))
}
