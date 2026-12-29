//! Test-only caller for the managed branch of phase 17. The installed
//! manifest stays unmanaged. Only the program supplies this policy.
use base::error::{Found, wrong};
use base::json::Value;
use flow::{Policy, Transition, rules};
use proofs::Judge;
use std::path::Path;
use std::process::ExitCode;

#[path = "../src/gates.rs"]
mod gates;

struct Managed;

impl Policy for Managed {
    fn validate(&self, _: &Judge, asked: &Transition<'_>) -> Found<Value> {
        assert_eq!(asked.policy, &Value::Dict(vec![]));
        Ok(Value::Bool(true))
    }
}

fn validate() -> Found<u8> {
    let judge = proofs::judge::of(Path::new("."), env!("SMFF_SOURCE"))?;
    let Some((_, data)) = rules::read_list(&judge)? else { return wrong("missing feature list") };
    let request = Transition {
        feature: rules::find_feature(&data, "F-1")?,
        target: "done",
        record: None,
        evidence: None,
        policy: &Value::Dict(vec![]),
        feature_data: &data,
        reason: None,
        revision: Some("topic"),
        recorded_state: false,
        trusted_review: None,
    };
    let services = flow::Services { policy: &Managed, ..gates::services() };
    assert_eq!(rules::validate_transition(&judge, &request, &services)?, Value::Bool(true));
    Ok(0)
}

fn main() -> ExitCode {
    ExitCode::from(gates::enter("workflow-validate", &[], |_| Some(validate())).unwrap())
}
