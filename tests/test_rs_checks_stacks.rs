//! Test-only caller. Exercise the real session worker, planner callback, and cleanup paths.
use checks::{Decides, Launch, Limits, Simple};
use std::env;
use std::io::{self, Read, Write};
use std::path::PathBuf;
use std::process::{Command, ExitCode, Stdio, id};
use std::time::Duration;

use base::error::{Found, Trouble, wrong};
use base::json::{self, Json, Value};
use base::text::{from_os, path};
use checks::stacks::{self, Action, Stacks, Start};
use checks::turns;

fn report(s: String) {
    eprintln!("{s}");
    if env::var("PAUSE_ON").is_ok_and(|word| s.contains(&word)) {
        static FIRST: std::sync::Once = std::sync::Once::new();
        FIRST.call_once(|| {
            println!("report");
            pause().unwrap();
        });
    }
}

fn plan(cmd: checks::Launch, time: std::time::Duration, action: Action) -> Found<std::process::Output> {
    stacks::run(cmd, time, action, false, &|| {
        if action == Action::Up { turns::stopped() } else { None }
    })
}

fn pause() -> Found<()> {
    io::stdout().flush()?;
    io::stdin().read_exact(&mut [0])?;
    Ok(())
}

fn supervise() -> Found<u8> {
    let run = Launch {
        argv: vec![env::current_exe()?.into_os_string(), "db".into()],
        cwd: None,
        env: env::vars_os().collect(),
        stdin: Stdio::inherit(),
        stdout: Stdio::inherit(),
        stderr: Stdio::inherit(),
    };
    let simple = Simple { worktree: std::path::Path::new("."), planner: |_| unreachable!() };
    let timeout = if env::var("CAUSE").as_deref() == Ok("time") { 1 } else { 10 };
    let limits = Limits { timeout: Some(Duration::from_secs(timeout)), memory_mib: 32, cores: 1 };
    match simple.supervise(run, &limits) {
        Err(Trouble::Late(_)) => Ok(124),
        result => result,
    }
}

fn execute(args: &[String]) -> Found<u8> {
    if args.first().is_some_and(|s| s == turns::WORKER) {
        assert_eq!(args[1], "setsid");
        return turns::session(&args[2..]);
    }
    turns::listen()?;
    match args.first().map(String::as_str) {
        Some("supervise") => return supervise(),
        Some("alive") => {
            println!("{}", stacks::alive(args[1].parse().unwrap())?);
            return Ok(0);
        }
        Some("sweep") => {
            stacks::sweep(&mut report, args.get(1).map(|p| p.parse().unwrap()), None)?;
            return Ok(0);
        }
        Some("before") => {
            println!("ready");
            pause()?;
        }
        _ => (),
    }
    let root = env::var_os("PROJECT").map(PathBuf::from).unwrap_or(env::current_dir()?);
    let text = match env::var("HARNESS_DECL") {
        Ok(text) => text,
        Err(_) => kernel::python::read_text(&root.join(".agents/agentic.json"))?,
    };
    let Some(manifest) = json::parse(&text) else {
        return wrong("bad manifest");
    };
    let declarations = stacks::declared(&manifest)?;
    if args.is_empty() {
        return Ok(0);
    }
    let planned = env::var_os("PLANNED").is_some();
    let mut stacks = Stacks::new(&root, declarations)?;
    if env::var_os("FORBID_UP").is_some() {
        stacks.set_runner(Box::new(|_, _, _| panic!("started after the signal")))?;
    } else if planned {
        stacks.set_runner(Box::new(plan))?;
    }
    let mut failed = false;
    let work = (|| {
        for arg in args {
            let key = if arg == "check" {
                "service"
            } else if arg == "before" {
                "db"
            } else {
                arg
            };
            match stacks.environment(key, &mut report)? {
                Start::Failed(why) => {
                    eprintln!("{why}");
                    failed = true;
                }
                Start::Started(values) if arg == "check" => {
                    let check = &manifest.get("quality_checks").unwrap().list().unwrap()[0];
                    let argv: Vec<_> =
                        check.get("command").unwrap().list().unwrap().iter().map(|v| path(v.text().unwrap())).collect();
                    assert!(Command::new(&argv[0]).args(&argv[1..]).current_dir(&root).envs(values).status()?.success());
                }
                Start::Started(values) => {
                    let pairs = values.into_iter().map(|(k, v)| (from_os(&k), Value::Text(from_os(&v)))).collect();
                    println!("{}", Value::Dict(pairs).to_json());
                }
            }
        }
        if env::var_os("CAUSE").is_some() {
            io::stdout().flush()?;
            while turns::stopped().is_none() {
                std::thread::park_timeout(Duration::from_millis(2));
            }
        }
        if env::var_os("HOLD").is_some() {
            pause()?;
        }
        Ok(u8::from(failed))
    })();
    let close = stacks.close(&mut report);
    if planned && turns::stopped().is_some() {
        stacks::sweep(&mut report, Some(id()), Some(&plan))?;
    }
    if let Some(sig) = turns::stopped() {
        return Err(Trouble::Stopped(sig));
    }
    close?;
    stacks.close(&mut report)?;
    work
}

fn main() -> ExitCode {
    let args: Vec<_> = env::args_os().skip(1).map(|s| from_os(&s)).collect();
    match execute(&args) {
        Err(err) if !matches!(err, Trouble::Stopped(_)) => {
            eprintln!("{err}");
            ExitCode::from(2)
        }
        result => checks::exit_code(result).into(),
    }
}
