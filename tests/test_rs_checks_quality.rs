//! An independent caller of the public helpers, plus a planner that reports its arguments.
use base::error::{Found, wrong};
use base::json::{Json, Value, parse};
use checks::{
    Asked, Check, Decides, Judge, Launch, Limits, Name, Outcome, Selected, Simple, Stage, judge,
    quality, turns,
};
use std::env;
use std::path::Path;
use std::process::ExitCode;

struct Plan;
fn planner(_: &Path) -> Box<dyn Decides + '_> {
    Box::new(Plan)
}

impl Decides for Plan {
    fn wrong(&self, checks: &[Check]) -> Found<Option<String>> {
        println!("validate {}", checks.to_json());
        Ok(None)
    }
    fn select(&self, _: &Check, _: Option<&[Name]>) -> Found<Selected> {
        if env::var_os("HOLD_SELECTOR").is_none() {
            return wrong("unexpected selector");
        }
        println!("selecting");
        std::io::stdin().read_line(&mut String::new())?;
        Ok(Selected::Skip)
    }
    fn supervise(&self, _: Launch, _: &Limits) -> Found<u8> {
        wrong("unexpected supervisor")
    }
    fn run(&self, _: &Judge, a: &Asked, tell: &mut dyn FnMut(Outcome) -> Found<()>) -> Found<bool> {
        tell(Outcome::Lines(vec![
            format!(
                "{:?} {:?} {} {} {:?}",
                a.stage, a.group, a.fresh, a.ready, a.logs
            ),
            a.discovered.to_json(),
        ]))?;
        Ok(a.ready)
    }
}

fn ask(args: &[String]) -> Found<u8> {
    let source = "a".repeat(64);
    if args[0] == turns::WORKER {
        return turns::session(&args[2..]);
    }
    if args[0] == "plan" {
        return checks::serve("project-checks", &args[1..], Some(&source), planner).unwrap();
    }
    let root = env::current_dir()?;
    let j = judge::of(&root, &source)?;
    match args[0].as_str() {
        "size" => quality::save_record(
            &root,
            Path::new(".harness/time"),
            &Value::Text("x".repeat(args[1].parse().unwrap())),
        )?,
        "record" => quality::save_record(&root, Path::new(&args[1]), &parse(&args[2]).unwrap())?,
        "merge" => {
            let before = quality::load_cache(&j)?;
            let mut cache = before.clone();
            cache.remove(&args[1]);
            cache.insert(args[2].clone(), Value::Text("c".repeat(64)));
            println!("loaded");
            std::io::stdin().read_line(&mut String::new())?;
            quality::save_changes(&j, &cache, &before)?;
        }
        "run" => {
            let asked = Asked {
                declarations: root.clone(),
                stage: Stage::Full,
                group: None,
                fresh: false,
                logs: None,
                discovered: vec![parse(&args[1]).unwrap()],
                ready: true,
            };
            turns::listen()?;
            let simple = Simple {
                worktree: &root,
                planner,
            };
            let ok = simple.run(&j, &asked, &mut |item| {
                if let Outcome::Check { result, .. } = item {
                    println!("{}", result.lines.join("\n"))
                }
                Ok(())
            })?;
            return Ok(u8::from(!ok));
        }
        _ => return wrong("unknown probe"),
    }
    Ok(0)
}

fn main() -> ExitCode {
    checks::exit_code(ask(&env::args().skip(1).collect::<Vec<_>>())).into()
}
