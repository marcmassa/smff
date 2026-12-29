//! The workflow owns the lock and supplies the full-run requirement. There is no dependency back to flow.
use base::error::Found;

pub use kernel::judge::{self, Judge};

pub mod code;
mod proofs;
pub use proofs::*;
pub mod runs;

pub fn serve(command: &str, args: &[String], running: Option<&str>) -> Option<Found<u8>> {
    (command == "proof-run").then(|| runs::main(args, running))
}
