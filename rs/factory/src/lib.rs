//! Verification and integration share the verification tree. Only verification answers flow.
use base::error::Found;
use kernel::events::Listener;
use proofs::Judge;

mod candidate;
pub mod integrate;
pub mod queue;
mod tree;
pub mod verify;
mod written;

pub struct Verifier;

impl flow::Verified for Verifier {
    fn passed(&self, judge: &Judge, revision: &str) -> Found<(bool, String)> {
        verify::passed(judge, revision)
    }
}

pub fn serve(command: &str, args: &[String], running: Option<&str>, listeners: &[&dyn Listener]) -> Option<Found<u8>> {
    let main = match command {
        "verify" => queue::main,
        "integrate" => integrate::main,
        _ => return None,
    };
    Some(flow::require_listeners(listeners).and_then(|()| main(args, running, listeners)))
}
