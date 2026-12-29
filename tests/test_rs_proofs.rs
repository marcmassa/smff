//! Test caller in a private checkout. The real caller in flow also owns the workflow lock.
use base::error::{Found, wrong};
use base::json::{Json, Value, parse};
use kernel::workflow_store::locked;
use proofs::{Decision, Review, Verdict, judge};
use std::path::Path;
use std::process::ExitCode;

#[path = "../../kernel/tests/probe/ask.rs"]
mod ask;
use ask::{Ask, Give};

fn run(op: &str, a: &Ask) -> Found<Value> {
    let root = Path::new(".");
    if op == "loss" {
        return Ok(proofs::runs::places::lost(root, a.text("id")?, "feat/one", "feat/one", a.maybe_text("since"))?.files.give());
    }
    let j = judge::of(root, &std::env::var("SOURCE").unwrap_or("a".repeat(64)))?;
    let f = a.value("feature")?;
    let full = a.is_true("full");
    let named = a.maybe_text("named");
    Ok(match op {
        "noted" => proofs::noted(&j, f)?.give(),
        "decision" => proofs::decision(&j, f)?
            .map(|d| match d {
                Decision::Approved => "approved",
                Decision::ChangesRequested => "changes_requested",
                Decision::Waived => "waived",
            })
            .give(),
        "check_start" => proofs::check_start(&j, f, a.maybe("approval"))?.give(),
        "start" => locked(root, || proofs::start(&j, f))?.give(),
        "review" => locked(root, || {
            proofs::review(
                &j,
                f,
                &Review {
                    decision: a.text("decision")?,
                    reviewer: a.text("reviewer")?,
                    evidence_ref: a.text("evidence_ref")?,
                    reason: a.maybe_text("reason"),
                    named,
                    only_records: a.is_true("only_records"),
                },
            )
        })?,
        "judge" | "require" => match proofs::judge(&j, f, full, named)? {
            Verdict::Missing(lacks) if op == "require" => return wrong(lacks.join("\n")),
            Verdict::Missing(lacks) => (lacks, Value::Null).give(),
            Verdict::Closed(v) => (Value::List(vec![]), v).give(),
        },
        "close" => locked(root, || proofs::close(&j, f, a.value("closed")?))?.give(),
        "to_finish" => proofs::to_finish(&j, f, a.is_true("building"), a.is_true("ticked"), full)?.give(),
        "exceptions" => proofs::exceptions(&j, a.list("feature")?)?.give(),
        _ => panic!("{op}"),
    })
}

fn main() -> ExitCode {
    let a: Vec<_> = std::env::args().skip(1).collect();
    match run(&a[0], &Ask(parse(&a[1]).unwrap())) {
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
