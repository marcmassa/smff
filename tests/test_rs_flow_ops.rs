//! Test-only operation caller. No authorization logic or event publishing.
use base::error::{Found, wrong};
use base::json::{Json, Value, parse};
use flow::{NoTeam, Services, Unconnected, check, ops, state};
use kernel::safe_fs::Name;
use kernel::workflow_store::{locked, write_state_json};
use proofs::{Judge, Review, judge};
use std::path::Path;
use std::process::ExitCode;

#[path = "../../kernel/tests/probe/ask.rs"]
mod ask;
use ask::Ask;

fn call(j: &Judge, op: &str, a: &Ask) -> Found<Value> {
    let services = Services { verified: &Unconnected, policy: &NoTeam, listeners: &[] };
    let id = a.maybe_text("id").unwrap_or("F-1");
    let reason = a.maybe_text("reason");
    let revision = a.maybe_text("revision");
    let evidence = a.maybe_text("evidence_ref").unwrap_or("chat");
    let who = a.maybe_text("reviewer").unwrap_or("Éva");
    let event = a.maybe_text("event").unwrap_or("on_review_start");
    match op {
        "transition" => ops::mutate_transition(j, id, a.text("target")?, reason, revision, &services),
        "approve" => ops::record_approval(j, id, who, evidence, a.maybe("pull_request").is_some(), a.maybe_text("read")),
        "review" => ops::review_unmanaged(
            j,
            id,
            &Review {
                decision: a.maybe_text("decision").unwrap_or("approved"),
                reviewer: who,
                evidence_ref: evidence,
                named: revision,
                only_records: a.is_true("only_records"),
                reason,
            },
        ),
        "registered" => ops::registered_hooks(j, event).map(Value::List),
        "run-hook" => ops::run_lifecycle_hook(j, id, event),
        "recover" => ops::recover_hook(j, id, event, who, evidence),
        "digest" => ops::spec_digest_for(j, a.text("relative")?).map(Value::Text),
        "check" => check::check_repository(j).map(Value::Text),
        "list" => state::load_state(j),
        "cas" => locked(j.root(), || {
            write_state_json(
                j.root(),
                &Name::new(a.text("relative")?)?,
                Some("{\"version\": 1}\n"),
                &parse("{\"version\": 3}").unwrap(),
            )?;
            Ok(Value::Null)
        }),
        _ => wrong("unknown operation"),
    }
}

fn main() -> ExitCode {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let running = std::env::var("SOURCE").unwrap_or("a".repeat(64));
    let j = match judge::of(Path::new("."), &running) {
        Ok(j) => j,
        Err(e) => {
            eprintln!("{e}");
            return ExitCode::from(2);
        }
    };
    match call(&j, &args[0], &Ask(parse(&args[1]).unwrap())) {
        Ok(value) => {
            println!("{}", value.to_json());
            ExitCode::from(u8::from(value.get("hook_failed").is_some_and(Value::is_true)))
        }
        Err(e) => {
            eprintln!("{e}");
            ExitCode::FAILURE
        }
    }
}
