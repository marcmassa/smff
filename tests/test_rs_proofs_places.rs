//! Test-only entry points in a private copy. The command itself still goes through serve.
use std::path::Path;
use std::process::ExitCode;

use base::error::{Found, wrong};
use base::json::{Json, Value};
use base::text::from_os;
use proofs::runs::{places::*, runs};
use proofs::{code, judge};

#[path = "../../kernel/tests/probe/ask.rs"]
mod ask;
use ask::{Give, dict};

fn answer(root: &Path, method: &str, a: &[String], running: &str) -> Found<Value> {
    let arg = |i| a.get(i).map(String::as_str).filter(|s| !s.is_empty());
    let mut list = Vec::new();
    Ok(match method {
        "work" => work(root, &a[0], arg(1))?.give(),
        "elsewhere" => elsewhere(root)?.give(),
        "unseen" => unseen(root, &a[0], arg(1))?.give(),
        "uncommitted" => uncommitted(root, &a[0], arg(1))?.give(),
        "behind" => match behind(root, &a[0], &a[1], arg(2), arg(3), arg(4))? {
            None => (Value::Null, Value::Null).give(),
            Some(v) => (v.why, v.files).give(),
        },
        "joins" => joins(root, &a[0], &vec![("main".into(), a[1].clone())])?
            .into_iter()
            .map(|j| vec![j.here.give(), j.onto.give(), j.side.give(), j.merge.give()])
            .collect::<Vec<_>>()
            .give(),
        "lost" => {
            let v = lost(root, &a[0], "feat/one", "feat/one", arg(1))?;
            (v.why.into_iter().collect::<Vec<_>>(), v.files).give()
        }
        "waiting" => code::waiting(root)?.give(),
        "entries" => entries(root)?
            .into_iter()
            .map(|e| (e.top, e.branch))
            .collect::<Vec<_>>()
            .give(),
        "places" => {
            let (branch, id) = work(root, "one", Some("feat/one"))?;
            vec![
                branch.give(),
                id.give(),
                unseen(root, &id, branch.as_deref())?.give(),
                elsewhere(root)?.give(),
            ]
            .give()
        }
        "runs" | "require" => {
            let judge = judge::of(root, running)?;
            for (key, v) in runs(&judge)? {
                list.push((
                    key,
                    dict([
                        ("commit", v.commit.give()),
                        ("at", v.at.give()),
                        ("full", v.full.give()),
                    ]),
                ));
            }
            if method == "require" && list.is_empty() {
                return wrong("checks.json has no pass");
            }
            Value::Dict(list)
        }
        _ => panic!("unknown method {method}"),
    })
}

fn main() -> ExitCode {
    let args: Vec<_> = std::env::args_os().skip(1).map(|s| from_os(&s)).collect();
    let running = std::env::var("SOURCE").unwrap_or("a".repeat(64));
    let result = if matches!(args[0].as_str(), "begin" | "end") {
        proofs::serve("proof-run", &args, Some(&running)).unwrap()
    } else {
        let root = std::env::var_os("ASK_ROOT").unwrap_or_else(|| ".".into());
        answer(Path::new(&root), &args[0], &args[1..], &running).map(|v| {
            println!("{}", v.to_json());
            0
        })
    };
    match result {
        Ok(status) => ExitCode::from(status),
        Err(e) => {
            eprintln!("{e}");
            ExitCode::from(2)
        }
    }
}
