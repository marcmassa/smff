//! Only in a private copy of pace. Exercise both entry points and re-enter this same executable.
use std::env;
use std::io::{Read, Write};
use std::path::Path;
use std::process::{ExitCode, Stdio};
use std::time::Duration;

use base::error::{Found, Trouble};
use base::text::{from_os, path};
use checks::{Launch, Simple, limits::Pool, turns};

fn run(mode: &str, args: &[String]) -> Found<u8> {
    if mode == turns::WORKER {
        // A broken or stalled worker must never establish that the check ran.
        if let Ok(fault) = env::var("FAULT") {
            if fault == "blocked" {
                println!("blocked");
                std::io::stdout().flush()?;
                std::io::stdin().read_exact(&mut [0])?;
            }
            if fault == "intruder" || fault == "counterfeit" {
                let mut pipe = std::fs::OpenOptions::new().write(true).open(env::var_os("_SMFF_CHANNEL").unwrap())?;
                if fault == "counterfeit" {
                    // Even somebody who saw the key is not the session leader.
                    pipe.write_all(env::var("_SMFF_KEY").unwrap().as_bytes())?;
                } else {
                    pipe.write_all(&[1])?;
                }
            }
            return Ok(0);
        }
        return pace::serve(mode, args, None).unwrap();
    }
    if mode == "check-turn" {
        return checks::serve(mode, args, Some(&"a".repeat(64)), pace::planner).unwrap();
    }
    if mode == "budgets" {
        let (memory, cores) = turns::budgets()?;
        println!("{memory} {cores}");
        return Ok(0);
    }
    turns::listen()?;
    let timeout = env::var("HARNESS_TEST_MS").ok().map(|s| Duration::from_millis(s.parse().unwrap()));
    let launch = Launch {
        argv: args.iter().map(|s| path(s).into_os_string()).collect(),
        env: env::vars_os().collect(),
        cwd: env::var_os("RUN_IN").map(Into::into),
        stdin: Stdio::inherit(),
        stdout: Stdio::inherit(),
        stderr: Stdio::inherit(),
    };
    let simple = Simple { worktree: Path::new("."), planner: pace::planner };
    let result = turns::run(launch, timeout, mode == "delivery", Pool::configured()?, &simple);
    match result {
        Err(Trouble::Late(_)) => Ok(124),
        Err(e @ Trouble::Stopped(_)) => Err(e),
        Err(e) if mode == "kind" => {
            eprintln!("{e:?}");
            Ok(2)
        }
        Err(e) => {
            eprintln!("[FAIL] check resources: {e}");
            Ok(2)
        }
        Ok(n) if n < 0 => {
            println!("{n}");
            Ok((128 - n) as u8)
        }
        Ok(n) => Ok(n as u8),
    }
}

fn main() -> ExitCode {
    let args: Vec<_> = env::args_os().skip(1).map(|s| from_os(&s)).collect();
    checks::exit_code(run(&args[0], &args[1..])).into()
}
