//! Built only in a private copy. Expose answers and errors without installing a command.
use std::path::Path;
use std::process::ExitCode;

use base::error::Found;
use base::json::{Json, Value};
use base::text::from_os;
use proofs::code::*;

#[path = "../../kernel/tests/probe/ask.rs"]
mod ask;
use ask::{Give, dict};

fn answer(root: &Path, method: &str, a: &[String]) -> Found<Value> {
    let head = |name| said(root, &["rev-parse", "--verify", name]);
    let show = |r: Receipt| {
        dict([
            ("commit", r.commit.give()),
            ("into", r.into.give()),
            ("commits_after_it", r.commits_after_it.give()),
        ])
    };
    Ok(match method {
        "settings" => {
            let v = settings(root)?;
            dict([
                ("approval", v.approval.give()),
                ("checks", v.checks.give()),
                ("merged", v.merged.give()),
                ("review", v.review.give()),
                ("main_line", v.main_line.give()),
            ])
        }
        "listed" => listed(a, 3)?.give(),
        "shared" => shared(root)?.give(),
        "main_line" => main_line(root)?.give(),
        "tips" => Value::Dict(
            tips(root, a.first().map(String::as_str))?
                .into_iter()
                .map(|(k, v)| (k, v.give()))
                .collect(),
        ),
        "hidden" => hidden(root)?.give(),
        "waiting" => waiting(root)?.give(),
        "code" => code(root, a.first().map(String::as_str))?.give(),
        "changed" => changed(root, &a[0], &a[1])?.give(),
        "exists" => exists(root, &a[0])?.give(),
        "left_at" => left_at(root, &a[0])?.give(),
        "merging" => merging(root, &a[0], &a[1])?.give(),
        "joined" => joined(root, &a[0], &a[1], &a[2])?.give(),
        "updated" => updated(root, &a[0], &a[1])?.give(),
        "received" => received(root, &a[0])?.map(show).give(),
        "line" => line_from(root, &received(root, &a[0])?.unwrap())?.give(),
        "receipt" => {
            let seen = head("feat/one")?;
            let got = received(root, &seen)?;
            let line = got.as_ref().map(|r| line_from(root, r)).transpose()?;
            vec![
                got.map(show).give(),
                line.give(),
                left_at(root, &seen)?.give(),
                code(root, Some(&seen))?.give(),
            ]
            .give()
        }
        "depth" => received(root, &head("HEAD")?)?.map(show).give(),
        "checkout" => vec![
            waiting(root)?.give(),
            hidden(root)?.give(),
            code(root, Some("HEAD"))?.give(),
            main_line(root)?.give(),
        ]
        .give(),
        _ => panic!("unknown question {method}"),
    })
}

fn main() -> ExitCode {
    let args: Vec<_> = std::env::args_os().skip(1).map(|s| from_os(&s)).collect();
    match answer(Path::new("."), &args[0], &args[1..]) {
        Ok(v) => {
            println!("{}", v.to_json());
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("{e}");
            ExitCode::from(2)
        }
    }
}
