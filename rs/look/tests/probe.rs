//! The door of the tests to `looks`, as the panel will use it: `look|find <folder> [--json]`, `answer <request in JSON>`, `add|remove
//! <folder>...`, `turns`, that reads a request or a folder to check in each line, and the hidden name of the worker.
use std::io::{stderr, stdin, stdout};
use std::process::{Command, ExitCode};
use std::sync::Arc;

use base::error::{Found, wrong};
use base::json::{Json, parse};
use base::text::from_os;
use look::looks::{Looks, Program};

/// In place of `orders`: a program that says the name of the order.
fn runs(folder: &str) -> Found<Option<String>> {
    let Ok(program) = std::env::var("PROBE_RUNS") else { return Ok(None) };
    // One starts at a time: on macOS a process that starts at the same moment gets the pipe of the other, and holds it.
    static START: std::sync::Mutex<()> = std::sync::Mutex::new(());
    let mut command = Command::new(program);
    // Its errors go nowhere: one that goes on would hold those of this program.
    command.arg(folder).stdout(std::process::Stdio::piped()).stderr(std::process::Stdio::null());
    let started = {
        let _alone = START.lock().unwrap();
        command.spawn()
    };
    let said = started?.wait_with_output()?;
    if !said.status.success() {
        return wrong("its record is broken");
    }
    Ok(Some(String::from_utf8_lossy(&said.stdout).into_owned()).filter(|said| !said.is_empty()))
}

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args_os().skip(1).map(|arg| from_os(&arg)).collect();
    if args[0] == "worker" {
        return look::worker::work(&args[1..]).into();
    }
    let smff = std::env::var("PROBE_SMFF").expect("PROBE_SMFF is the copy of SMFF");
    let looks = Looks::new(Program { exe: std::env::current_exe().unwrap(), words: vec!["worker".into()], smff });
    if args[0] == "answer" {
        let (status, said) = looks.answer(&parse(&args[1]).unwrap());
        println!("[{status}, {}]", said.to_json());
        return 0.into();
    }
    if args[0] == "turns" {
        for line in stdin().lines().map(Result::unwrap) {
            match parse(&line) {
                Some(asked) => println!("{}", looks.answer(&asked).1.to_json()),
                None => println!("{:?} {}", looks.check(&line), looks.looked().len()),
            }
        }
        return 0.into();
    }
    let json = args.get(2).is_some_and(|word| word == "--json");
    let done = if matches!(args[0].as_str(), "add" | "remove") {
        let started = std::env::var("PROBE_STARTED").unwrap_or("/".into());
        look::leave::command(args[0] == "add", &args[1..], &started, &(Arc::new(runs) as _), &mut stdout(), &mut stderr())
    } else {
        looks.command(&args[1], args[0] == "find", json, &mut stdout(), &mut stderr())
    };
    match done {
        Ok(code) => code.into(),
        Err(error) => {
            eprintln!("[FAIL] panel: {error}");
            1.into()
        }
    }
}
