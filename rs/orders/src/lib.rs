//! `order`, and the steps of an order that is at work (FEAT-022).
//!
//! Each module says at its beginning what it has.

use base::error::Found;

mod args;
pub mod cli;
mod command;
pub mod end;
pub mod follow;
pub mod heard;
pub mod help;
pub mod new;
pub mod place;
pub mod program;
pub mod record;
mod said;
pub mod shown;
pub mod stop;

use held::changed;
pub use held::{MARK, copies, left, steps, turn};
use held::{complain, guard, in_order, not, sys};

/// The exit code of a command of this crate; None for one that it does not have yet. `running` is the digest of the source of this
/// program. Who calls it prints an error, and the exit code is 2. Without `pieces`,
/// a new feature is refused, and that an answer is not kept is said.
pub fn serve(command: &str, args: &[String], _running: Option<&str>, pieces: Option<&dyn new::Pieces>) -> Option<Found<u8>> {
    match command {
        "order" => Some(steps::serve(args, || guard::guard(end::guarded)).unwrap_or_else(|| command::serve(args, pieces))),
        _ => None,
    }
}

#[cfg(test)]
use held::words::{LAUNCHED, verifies};
#[cfg(test)]
#[path = "../tests/unit/words.rs"]
mod words;
