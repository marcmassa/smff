//! Workflow validation receives the state already read under the caller's lock. Policy and verification
//! come from the program, never from a command-line option.
use base::error::{Found, wrong};
use base::json::Value;
pub use kernel::events::Listener;
use proofs::Judge;

pub mod check;
pub mod cli;
pub mod ops;
pub mod rules;
pub mod state;

pub struct Transition<'a> {
    pub feature: &'a Value,
    pub target: &'a str,
    pub record: Option<&'a Value>,
    pub evidence: Option<&'a Value>,
    /// Null for ordinary projects. A managed policy can only come from the program.
    pub policy: &'a Value,
    pub feature_data: &'a Value,
    pub reason: Option<&'a str>,
    pub revision: Option<&'a str>,
    pub recorded_state: bool,
    pub trusted_review: Option<&'a Value>,
}

/// flow's transition validator asks factory about HEAD for managed full completion (workflow.py:203).
pub trait Verified {
    /// Ask about HEAD for managed completion. False with a reason for an unknown revision or no passing
    /// verification. Err if the candidate's program or the records could not be established.
    fn passed(&self, judge: &Judge, revision: &str) -> Found<(bool, String)>;
}

/// Until the program supplies factory, no verification can authorize completion.
pub struct Unconnected;

impl Verified for Unconnected {
    fn passed(&self, _: &Judge, _: &str) -> Found<(bool, String)> {
        wrong("verification of HEAD is not connected")
    }
}

pub trait Policy {
    /// Return the validation metadata consumed by next_record and the CLI, including legacy,
    /// approval and closure where present. Err prevents the transition before writing either record.
    fn validate(&self, judge: &Judge, asked: &Transition<'_>) -> Found<Value>;
}

pub struct NoTeam;

impl Policy for NoTeam {
    fn validate(&self, _: &Judge, asked: &Transition<'_>) -> Found<Value> {
        rules::unsupported(asked.policy)
    }
}

pub struct Services<'a> {
    pub verified: &'a dyn Verified,
    pub policy: &'a dyn Policy,
    pub listeners: &'a [&'a dyn Listener],
}

/// An unconnected dispatcher cannot publish workflow, verification or merge events. Installed
/// modules are selected by kernel::events only after the program has supplied its catalogue.
pub fn require_listeners(listeners: &[&dyn Listener]) -> Found<()> {
    if listeners.is_empty() {
        return wrong("event listeners are not written yet");
    }
    Ok(())
}

pub fn serve(command: &str, args: &[String], running: Option<&str>, services: &Services<'_>) -> Option<Found<u8>> {
    match command {
        "spec-digest"
        | "workflow-validate"
        | "workflow-transition"
        | "workflow-approve"
        | "workflow-review"
        | "workflow-run-hook"
        | "workflow-recover"
        | "workflow-check" => {
            Some(require_listeners(services.listeners).and_then(|()| cli::main(command, args, running, services)))
        }
        "workflow-init"
        | "workflow-scope-change"
        | "workflow-evidence"
        | "workflow-evidence-remove"
        | "workflow-run-checks"
        | "workflow-rollback"
        | "workflow-claim"
        | "workflow-reassign"
        | "workflow-handoff"
        | "workflow-resume"
        | "workflow-migrate-session" => Some(cli::team(command, args, running)),
        _ => None,
    }
}
