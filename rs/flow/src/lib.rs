//! Workflow validation receives the state already read under the caller's lock.
use base::error::{Found, wrong};
use base::json::Value;
pub use kernel::events::Listener;

pub mod check;
pub mod cli;
pub mod creation;
pub mod named;
pub mod ops;
mod person;
pub mod rules;
pub mod state;

pub struct Transition<'a> {
    pub feature: &'a Value,
    pub target: &'a str,
    pub record: Option<&'a Value>,
    pub feature_data: &'a Value,
    pub reason: Option<&'a str>,
    pub revision: Option<&'a str>,
}

pub struct Services<'a> {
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
        _ => None,
    }
}
