//! Private phase 5 driver. Only the test suite builds this example.
use std::env;
use std::path::Path;
use std::process::ExitCode;

use base::error::{Found, wrong};
use base::json::{Json, Value, parse};
use checks::{
    Asked, Check, Decides, Judge, Launch, Limits, Name, Outcome, Selected, Simple, cache, inputs, judge,
    limits::Pool,
    run::{self, Prepared},
    turns,
};
use kernel::optional;

fn wait_for_write(root: &Path) -> Found<()> {
    if !std::process::Command::new(root.join("wait")).arg("hang").status()?.success() {
        return wrong("test writer did not acknowledge the change");
    }
    Ok(())
}

struct StandIn<'a>(&'a Path);
fn planner(root: &Path) -> Box<dyn Decides + '_> {
    Box::new(StandIn(root))
}

impl Decides for StandIn<'_> {
    fn select(&self, check: &Check, changed: Option<&[Name]>) -> Found<Selected> {
        assert_eq!(self.0, env::current_dir()?);
        let mut command: Vec<_> =
            check.get("command").unwrap().list().unwrap().iter().map(|s| s.text().unwrap().to_owned()).collect();
        let selector = command.pop().unwrap();
        assert!(optional::SELECTORS.contains(&selector.as_str()));
        println!("{} {}", selector, changed.to_json());
        if env::var_os("CHANGE_DURING_SELECTION").is_some() {
            std::fs::write(self.0.join("a.txt"), "new")?;
        }
        match changed {
            None => {
                command.push("--workspace".into());
                Ok(Selected::Whole { command })
            }
            Some([]) => Ok(Selected::Skip),
            Some(_) => {
                let mut packages = vec!["z".to_string()];
                if selector == "{affected:cargo}" {
                    packages.push("a".into());
                }
                for package in packages.iter().rev() {
                    command.extend(["-p".into(), package.clone()]);
                }
                Ok(Selected::Packages { command, packages })
            }
        }
    }

    fn wrong(&self, _: &[Check]) -> Found<Option<String>> {
        panic!("used a plan")
    }
    fn supervise(&self, _: Launch, _: &Limits) -> Found<u8> {
        panic!("used a plan")
    }
    fn run(&self, _: &Judge, _: &Asked, _: &mut dyn FnMut(Outcome) -> Found<()>) -> Found<bool> {
        panic!("used a plan")
    }
}

fn one(args: &[String]) -> Found<u8> {
    let dir = env::current_dir()?;
    let root = dir.as_path();
    if args[0] == turns::WORKER {
        return turns::session(&args[2..]);
    }
    if args[0] == "inputs" {
        let check = parse(&args[1]).unwrap();
        let files = inputs::project_files(root)?;
        let base = inputs::base_of(root, &check)?;
        let old = args.get(2).and_then(|s| parse(s));
        let changed = inputs::changed_since(root, &check, old.as_ref().or(base.as_ref()))?;
        println!("{}", files.to_json());
        println!("{}", inputs::input_digest(root, &check, &files)?.to_json());
        println!("{}", base.to_json());
        println!("{}", changed.to_json());
        return Ok(0);
    }
    if matches!(args[0].as_str(), "digest" | "twice") {
        let check = parse(&args[1]).unwrap();
        let files = inputs::project_files(root)?;
        if args[0] == "twice" {
            println!("{}", inputs::input_digest(root, &check, &files)?.to_json());
            wait_for_write(root)?;
        }
        println!("{}", inputs::input_digest(root, &check, &files)?.to_json());
        return Ok(0);
    }
    let judge = judge::of(root, &"a".repeat(64))?;
    let flag = |name| args.iter().any(|a| a == name);
    if flag("invalidate") {
        std::fs::write(root.join(".agents/program/source"), "b".repeat(64))?;
    }
    let mut cache = if flag("fresh") { run::Cache::new() } else { cache::load(&judge)? };
    if args[0] == "read" {
        println!("{}", Value::Dict(cache.into_iter().collect()).to_json());
        return Ok(0);
    }
    turns::listen()?;
    let settings = optional::manifest(root)?;
    let checks = settings
        .get("quality_checks")
        .unwrap()
        .list()
        .unwrap()
        .iter()
        .map(|c| run::one_part(c, 1, 1))
        .collect::<Found<Vec<_>>>()?;
    let decides = Simple { worktree: root, planner };
    if let Some(reason) = decides.wrong(&checks)? {
        return wrong(reason);
    }
    let quiet = flag("quiet");
    let mut passed = true;
    for (index, check) in checks.into_iter().enumerate() {
        if index == 1 && flag("between") {
            wait_for_write(root)?;
        }
        let digest = flag("stale").then(|| "0".repeat(64));
        let options = run::Prepare {
            cache: Some(&mut cache),
            digest,
            quiet_pass: quiet,
            whole: flag("full"),
            reuse: !flag("fresh"),
            stacks: None,
            report: &mut |s| eprintln!("{s}"),
            extra: [("EXTRA".into(), "planner".into())].into(),
            decides: &decides,
        };
        let result = match run::prepare(&judge, &check, options)? {
            Prepared::Done(result) => result,
            Prepared::Ready(ready) => {
                if flag("queued") {
                    wait_for_write(root)?;
                }
                if flag("argv") {
                    println!("{}", ready.command.to_json());
                }
                let ran = run::execute(&ready, root, |cmd, t| turns::run(cmd, t, false, Pool::Checks, &decides))?;
                let logs = flag("logs").then_some(Path::new("logs"));
                run::finish(&ready, ran, Some(&mut cache), quiet, 31, logs, flag("timed"))?
            }
        };
        passed &= result.passed;
        println!("{} {}", result.passed, result.succeeded);
        for line in result.lines {
            println!("{line}");
        }
    }
    if !flag("dry") {
        cache::save(&judge, &cache)?;
    }
    Ok(u8::from(!passed))
}

fn main() -> ExitCode {
    checks::exit_code(one(&env::args().skip(1).collect::<Vec<_>>())).into()
}
