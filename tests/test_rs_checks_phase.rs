//! What the end of a phase gives to the hook of the edits, and a planner that says what a file tells it.
use std::env;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::ExitCode;

use base::error::{Found, Trouble, wrong};
use base::json::{Json, Value, parse};
use base::text::{from_os, path};
use checks::phase::{Report, tasks};
use checks::run::{self, Prepared};
use checks::{Asked, Check, Decides, Judge, Launch, Limits, Name, Outcome, Selected, Simple, judge, quality, turns};

struct Plan(PathBuf);

fn planner(root: &Path) -> Box<dyn Decides + '_> {
    Box::new(Plan(root.into()))
}

fn stop() {
    rustix::process::kill_process(rustix::process::getpid(), rustix::process::Signal::TERM).unwrap();
}

fn texts(value: Option<&Value>) -> Vec<String> {
    value.and_then(Value::list).unwrap_or_default().iter().map(|s| s.text().unwrap().into()).collect()
}

impl Decides for Plan {
    fn wrong(&self, _: &[Check]) -> Found<Option<String>> {
        if env::var_os("HARNESS_STOP").is_some() {
            stop();
        }
        Ok(env::var("HARNESS_REFUSED").ok())
    }
    fn select(&self, check: &Check, _: Option<&[Name]>) -> Found<Selected> {
        let command = texts(check.get("command"));
        Ok(Selected::Whole { command: command.into_iter().filter(|s| !s.starts_with('{')).collect() })
    }
    fn supervise(&self, _: Launch, _: &Limits) -> Found<u8> {
        wrong("unexpected supervisor")
    }
    fn run(&self, judge: &Judge, asked: &Asked, tell: &mut dyn FnMut(Outcome) -> Found<()>) -> Found<bool> {
        assert_eq!((judge.root(), asked.group.as_deref(), asked.fresh), (self.0.as_path(), None, false));
        let script = parse(&std::fs::read_to_string(asked.declarations.join("script.json"))?).unwrap();
        for item in script.get("items").unwrap().list().unwrap() {
            let lines = texts(item.get("lines"));
            let is = |key| item.get(key).is_some_and(Value::is_true);
            if let Some(check) = item.get("prepare") {
                let options = run::Prepare {
                    cache: None,
                    digest: None,
                    quiet_pass: true,
                    whole: false,
                    reuse: true,
                    stacks: None,
                    report: &mut |s| eprintln!("{s}"),
                    extra: Default::default(),
                    decides: self,
                };
                if let Prepared::Done(result) = run::prepare(judge, check, options)? {
                    return wrong(result.lines.join("\n"));
                }
                continue;
            }
            if let Some(script) = item.get("shell") {
                std::process::Command::new("sh").args(["-ec", script.text().unwrap()]).status()?;
                continue;
            }
            if is("stop") {
                stop();
                continue;
            }
            tell(match item.get("id") {
                None => Outcome::Lines(lines),
                Some(id) => {
                    let (id, succeeded) = (id.text().unwrap().to_owned(), is("succeeded"));
                    let result = run::Result { passed: succeeded || !is("required"), lines, seconds: 0., succeeded };
                    Outcome::Check { name: id.clone(), id, required: is("required"), result }
                }
            })?;
        }
        match script.get("end") {
            Some(Value::Bool(end)) => Ok(*end),
            Some(Value::Int(signal)) => Err(Trouble::Stopped(*signal as i32)),
            _ => wrong("exit 125"),
        }
    }
}

fn answer(home: &Judge, ask: &Value) -> Found<Value> {
    let text = |key: &str| ask.get(key).and_then(Value::text).unwrap();
    let list = |all: Vec<String>| Value::List(all.into_iter().map(Value::Text).collect());
    let place = |p: &Path| Value::Text(from_os(p.as_os_str()));
    Ok(match text("ask") {
        "finished" => {
            let (feature, new) = tasks::finished(home, text("file"), &path(text("tree")))?;
            Value::List(vec![Value::Text(feature), list(new)])
        }
        "worktree" => tasks::worktree(home.root(), text("feature"))?.map_or(Value::Null, |p| place(&p)),
        "each" => {
            let mut report = Report::default();
            let passed =
                checks::phase::each(home, planner, ask.get("checks").unwrap().list().unwrap(), &|_| Ok(vec![]), &mut report)?;
            Value::List(vec![Value::Bool(passed), list(report.said)])
        }
        "workdir" => {
            let edited: Vec<_> = texts(ask.get("edited")).iter().map(|s| path(s)).collect();
            place(&tasks::workdir(home.root(), &path(text("tree")), text("feature"), &edited)?)
        }
        _ => return wrong("unknown question"),
    })
}

// One check whose input changes in each place where it can.
fn moments(home: &Judge, when: &str) -> Found<u8> {
    let root = home.root();
    let check = parse(&env::var("HARNESS_ONE").unwrap()).unwrap();
    let simple = Simple { worktree: root, planner };
    let shell = |variable: &str| {
        let script = env::var(variable).unwrap_or_default();
        assert!(std::process::Command::new("sh").args(["-ec", &script]).current_dir(root).status().unwrap().success());
    };
    let mut cache = run::Cache::new();
    let options = run::Prepare {
        cache: Some(&mut cache),
        digest: None,
        quiet_pass: false,
        whole: false,
        reuse: true,
        stacks: None,
        report: &mut |s| eprintln!("{s}"),
        extra: Default::default(),
        decides: &simple,
    };
    let Prepared::Ready(ready) = run::prepare(home, &check, options)? else { return wrong("not ready") };
    if when == "prepared" {
        shell("HARNESS_CHANGE");
    }
    let ran = run::execute(&ready, root, |_, _| {
        if when == "started" {
            shell("HARNESS_CHANGE");
        }
        std::fs::copy(root.join("input"), root.join("used"))?;
        shell("HARNESS_BACK");
        Ok(0)
    })?;
    let result = run::finish(&ready, ran, Some(&mut cache), false, 100, None, false)?;
    println!("{} {}", result.succeeded, cache.len());
    println!("{}", result.lines.join("\n"));
    Ok(0)
}

// Two installations in one process, each with the record of a worktree of its own. Then the second one changes.
fn two(source: &str, args: &[String]) -> Found<u8> {
    let judged = |home: &str, tree: &str| judge::of(&path(home), source)?.for_worktree(&path(tree));
    let (one, other) = (judged(&args[1], &args[2])?, judged(&args[3], &args[4])?);
    let save = |j: &Judge| quality::load_cache(j).and_then(|kept| checks::cache::save(j, &kept)).is_ok();
    let before = (save(&one), save(&other));
    std::fs::write(path(&args[3]).join(".agents/program/source"), "b".repeat(64) + "\n")?;
    println!("{:?} {:?}", before, (save(&one), save(&other)));
    Ok(0)
}

fn ask(args: &[String]) -> Found<u8> {
    let source = "a".repeat(64);
    let root = env::current_dir()?;
    match args[0].as_str() {
        turns::WORKER => return turns::session(&args[2..]),
        "phase-checks" | "suggest-checks" | "project-checks" | "on-edit" => {
            return checks::serve(&args[0], &args[1..], Some(&source), planner).unwrap();
        }
        "record" => {
            quality::save_record(&root, Path::new(".harness/time"), &parse(&args[1]).unwrap())?;
            return Ok(0);
        }
        _ => (),
    }
    if args[0] == "two" {
        return two(&source, args);
    }
    let home = judge::of(&root, &source)?;
    if args[0] == "moments" {
        return moments(&home, &args[1]);
    }
    if args[0] != "batch" {
        // A phase that is complete, or a worktree of its own, ends with 3.
        let ask = Value::Dict(
            [("ask", &args[0]), ("file", &args[1]), ("feature", &args[1]), ("tree", &from_os(root.as_os_str()))]
                .map(|(k, v)| (k.into(), Value::Text(v.clone())))
                .into(),
        );
        let said = answer(&home, &ask)?;
        println!("{}", said.to_json());
        let nothing = said == Value::Null || said.list().is_some_and(|v| v[1].list().is_some_and(<[_]>::is_empty));
        return Ok(if nothing { 0 } else { 3 });
    }
    let mut asks = String::new();
    std::io::stdin().read_to_string(&mut asks)?;
    for one in parse(&asks).unwrap().list().unwrap() {
        let said = match answer(&home, one) {
            Ok(said) => Value::List(vec![said]),
            Err(why) => Value::Text(why.to_string()),
        };
        println!("{}", said.to_json());
    }
    Ok(0)
}

fn main() -> ExitCode {
    let args: Vec<_> = env::args_os().skip(1).map(|s| from_os(&s)).collect();
    checks::exit_code(ask(&args)).into()
}
