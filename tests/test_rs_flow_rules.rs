//! Test-only caller. A real project list and Judge, with factory represented by a witness for HEAD.
use base::error::{Found, wrong};
use base::json::{Json, Value, parse};
use flow::{NoTeam, Services, Transition, Unconnected, Verified, check, rules};
use kernel::safe_fs::Name;
use kernel::workflow_store::{locked, read_state_json};
use proofs::{Judge, Review, judge};
use std::cell::Cell;
use std::path::Path;
use std::process::ExitCode;

#[path = "../../kernel/tests/probe/ask.rs"]
mod ask;
use ask::Ask;

struct Witness<'a> {
    judge: &'a Judge,
    answer: &'a str,
    called: Cell<bool>,
}

impl Verified for Witness<'_> {
    fn passed(&self, j: &Judge, revision: &str) -> Found<(bool, String)> {
        assert!(std::ptr::eq(j, self.judge));
        assert_eq!(revision, "HEAD");
        assert!(!self.called.replace(true));
        match self.answer {
            "pass" => Ok((true, String::new())),
            "fail" => Ok((false, "no pass on HEAD".into())),
            "error" => wrong("verification record unreadable"),
            _ => panic!("unexpected verification"),
        }
    }
}

fn ask(j: &Judge, op: &str, a: &Ask) -> Found<Value> {
    if op == "check" {
        return check::check_repository(j).map(Value::Text);
    }
    let Some((_, data)) = rules::read_list(j)? else { return wrong("feature_list.json not found") };
    if op == "list" {
        return Ok(data);
    }
    let f = rules::find_feature(&data, a.maybe_text("id").unwrap_or("F-1"))?;
    if op == "state" {
        return rules::spec(j, f)?.state(a.maybe_text("read"));
    }
    let named = a.maybe_text("revision");
    if op == "review" {
        return proofs::review(
            j,
            f,
            &Review { named, decision: "approved", reviewer: "Ana", evidence_ref: "decision", reason: None, only_records: false },
        );
    }
    let record = Name::new(&format!("progress/work/{}.json", f.get("name").unwrap().text().unwrap()))?;
    let record = read_state_json(j.root(), &record)?.map(|(_, v)| v);
    let transition = Transition {
        feature: a.maybe("alternate").unwrap_or(f),
        target: a.text("target")?,
        record: record.as_ref(),
        evidence: None,
        policy: a.maybe("policy").unwrap_or(&Value::Null),
        feature_data: &data,
        reason: a.maybe_text("reason"),
        revision: named,
        recorded_state: false,
        trusted_review: None,
    };
    let answer = a.maybe_text("verified").unwrap_or("disconnected");
    let witness = Witness { judge: j, answer, called: Cell::new(false) };
    let verified: &dyn Verified = if answer == "disconnected" { &Unconnected } else { &witness };
    let services = Services { verified, policy: &NoTeam, listeners: &[] };
    let result = rules::validate_transition(j, &transition, &services);
    assert_eq!(witness.called.get(), a.is_true("called"));
    let validation = result?;
    // Only the tests that ask for the next proof operation write anything. Use the original feature.
    match op {
        "start" => Ok(Value::Int(proofs::start(j, f)?)),
        "close" => {
            proofs::close(j, f, validation.get("closed").unwrap())?;
            Ok(validation)
        }
        "validate" => Ok(validation),
        _ => panic!("{op}"),
    }
}

fn main() -> ExitCode {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let op = args[0].as_str();
    let a = Ask(parse(&args[1]).unwrap());
    let root = Path::new(".");
    let running = std::env::var("SOURCE").unwrap_or("a".repeat(64));
    let j = match judge::of(root, &running) {
        Ok(j) => j,
        Err(e) => {
            eprintln!("{e}");
            return ExitCode::from(2);
        }
    };
    let run = || ask(&j, op, &a);
    let result = if matches!(op, "start" | "review" | "close") { locked(root, run) } else { run() };
    match result {
        Ok(value) => {
            println!("{}", value.to_json());
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("{e}");
            ExitCode::FAILURE
        }
    }
}
