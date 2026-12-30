//! `order`, and the steps of an order that is at work (FEAT-022).
//!
//! Each module says at its beginning what it has.

use base::error::Found;

mod args;
mod changed;
pub mod cli;
mod command;
pub mod copies;
pub mod end;
pub mod follow;
mod guard;
pub mod heard;
pub mod help;
mod ledger;
pub mod left;
pub mod new;
pub mod place;
pub mod processes;
pub mod program;
pub mod record;
mod said;
pub mod shown;
pub mod steps;
pub mod stop;
pub mod turn;
mod words;

/// What an order has in its environment, and gives to all that it starts.
pub const MARK: &str = "SMFF_ORDER";

fn in_order() -> bool {
    std::env::var_os(MARK).is_some_and(|mark| !mark.is_empty())
}

/// The exit code of a command of this crate; None for one that it does not have yet. `running` is the digest of the source of this
/// program. Who calls it prints an error, and the exit code is 2. Without `pieces`,
/// a new feature is refused, and that an answer is not kept is said.
pub fn serve(command: &str, args: &[String], _running: Option<&str>, pieces: Option<&dyn new::Pieces>) -> Option<Found<u8>> {
    match command {
        "order" => Some(steps::serve(args).unwrap_or_else(|| command::serve(args, pieces))),
        _ => None,
    }
}

/// Says something to who began the order. That one may be gone.
fn complain(said: impl std::fmt::Display) {
    use std::io::Write;
    let _ = writeln!(std::io::stderr(), "[FAIL] order: {}", base::text::visible(&said.to_string(), true));
}

fn sys<T>(done: rustix::io::Result<T>) -> Found<T> {
    done.map_err(|error| std::io::Error::from(error).into())
}

fn not<T>(place: impl AsRef<std::path::Path>, why: &str) -> Found<T> {
    base::error::wrong(format!("{} {why}", place.as_ref().display()))
}
