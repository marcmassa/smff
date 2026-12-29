//! Test caller for the two decisions. Only the private copy builds this example.
use std::io::{self, Read};
use std::path::Path;
use std::process::ExitCode;

use base::error::{Found, Trouble, wrong};
use base::json::{self, Json, Value};
use checks::{Selected, Stage, judge, run, turns};
use pace::plan::{self, Status};

fn texts(v: &Value) -> Vec<String> {
    v.list().unwrap().iter().map(|one| one.text().unwrap().into()).collect()
}

fn array(entries: impl Iterator<Item = String>) -> String {
    format!("[{}]", entries.collect::<Vec<_>>().join(", "))
}

fn prepare(ask: &Value, root: &Path) -> Found<String> {
    let check = ask.get("check").unwrap();
    let judge = judge::of(root, &"a".repeat(64))?;
    let mut cache = run::Cache::new();
    if let Some(base) = ask.get("base") {
        cache.insert(format!("{}#base", check.get("id").unwrap().text().unwrap()), base.clone());
    }
    let mut lines = vec![];
    let simple = checks::Simple { worktree: root, planner: pace::planner };
    let options = run::Prepare {
        cache: Some(&mut cache),
        digest: None,
        quiet_pass: false,
        whole: ask.get("whole").is_some_and(Value::is_true),
        reuse: false,
        stacks: None,
        report: &mut |line| lines.push(line),
        extra: run::Environment::new(),
        decides: &simple,
    };
    let ready =
        if ask.get("simple").is_some() { run::prepare(&judge, check, options)? } else { pace::prepare(&judge, check, options)? };
    match ready {
        run::Prepared::Ready(ready) => Ok(format!("[{}, {}]", ready.command.to_json(), lines.to_json())),
        run::Prepared::Done(result) => wrong(format!("unexpected early result {result:?}")),
    }
}

fn select(ask: &Value, root: &Path) -> Found<String> {
    turns::listen()?;
    if ask.get("prepare").is_some() {
        return prepare(ask, root);
    }
    let changed = ask.get("changed").filter(|c| **c != Value::Null).map(texts);
    let check = ask.get("check").unwrap();
    let lines = std::cell::RefCell::new(Vec::new());
    let result = if ask.get("report").is_some() {
        pace::affected::select_reporting(root, check, changed.as_deref(), None, &|s| lines.borrow_mut().push(s))?
    } else {
        pace::planner(root).select(check, changed.as_deref())?
    };
    // In unseen's project one package fails. A mistaken skip would give a pass.
    if let Some(bad) = ask.get("fails").and_then(Value::text) {
        let failed = match &result {
            Selected::Whole { .. } => true,
            Selected::Packages { packages, .. } => packages.iter().any(|name| name == bad),
            Selected::Skip => false,
        };
        if failed {
            return wrong(format!("{bad} failed"));
        }
    }
    let value = match result {
        Selected::Skip => "null".into(),
        Selected::Whole { command } => format!("[{}, \"whole\"]", command.to_json()),
        Selected::Packages { command, packages } => format!("[{}, {}]", command.to_json(), packages.to_json()),
    };
    Ok(if ask.get("report").is_some() { format!("[{value}, {}]", lines.into_inner().to_json()) } else { value })
}

fn answer() -> Found<String> {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input)?;
    let ask = json::parse(&input).unwrap();
    let root = Path::new(ask.get("root").and_then(Value::text).unwrap_or("."));
    if ask.get("check").is_some() {
        return select(&ask, root);
    }
    let manifest;
    let checks = match ask.get("checks") {
        Some(checks) => checks.list().unwrap(),
        None => {
            manifest = json::parse(&kernel::python::read_text(&root.join(".agents/agentic.json"))?).unwrap();
            manifest.get("quality_checks").and_then(Value::list).unwrap_or_default()
        }
    };
    if let Some(reason) = pace::planner(root).wrong(checks)? {
        return wrong(reason);
    }
    if ask.get("validate").is_some() {
        return Ok("null".into());
    }
    let run = match ask.get("run").and_then(Value::text) {
        Some("phase") => Stage::Phase,
        Some("full") => Stage::Full,
        _ => Stage::Delivery,
    };
    let cores = match ask.get("cores") {
        Some(Value::Int(n)) => *n as u64,
        _ => 4,
    };
    let plan = plan::plan(
        checks,
        ask.get("times").unwrap_or(&Value::Null),
        cores,
        1000,
        run,
        ask.get("group").and_then(Value::text),
        ask.get("discovered").and_then(Value::list).unwrap_or_default(),
    )?;
    let items = array(plan.items.iter().map(|i| {
        format!(
            "[{}, {}, {}, {}, {}, {}, {}, {}, {}, {}]",
            i.name.to_json(),
            i.check.to_json(),
            i.heavy,
            i.required,
            i.cores,
            i.memory.to_json(),
            i.uses.to_json(),
            i.needs.to_json(),
            i.seconds.to_json(),
            i.discovered
        )
    }));
    let steps = array(ask.get("states").and_then(Value::list).unwrap_or_default().iter().map(|state| {
        let pair = state.list().unwrap();
        let running = texts(&pair[0]).into_iter().collect();
        let ended = pair[1]
            .dict()
            .unwrap()
            .iter()
            .map(|(key, value)| {
                (
                    key.clone(),
                    match value.text().unwrap() {
                        "passed" => Status::Passed,
                        "failed" => Status::Failed,
                        "not run" => Status::NotRun,
                        _ => unreachable!(),
                    },
                )
            })
            .collect();
        let step = plan.step(&running, &ended);
        let start = step.start.iter().map(|i| &i.name).collect::<Vec<_>>();
        let left = array(step.not_run.iter().map(|(item, line)| format!("[{}, {}]", item.name.to_json(), line.to_json())));
        format!("[{}, {}, {}]", start.to_json(), left, plan.passed(&ended))
    }));
    Ok(format!("[{items}, {steps}]"))
}

fn main() -> ExitCode {
    match answer() {
        Ok(value) => {
            println!("{value}");
            ExitCode::SUCCESS
        }
        Err(error @ Trouble::Stopped(_)) => checks::exit_code(Err(error)).into(),
        Err(error) => {
            eprintln!("[FAIL] check plan: {error}");
            ExitCode::FAILURE
        }
    }
}
