//! What works in a folder for an agent, an order or a talk, and has to hold it alone and end whole (FEAT-029).
//!
//! It is what both share: the turn of the folder, the guard, the end of all that runs, and what changed. Each module says at its beginning
//! what it has.
use base::error::Found;

pub mod changed;
pub mod copies;
pub mod guard;
pub mod ledger;
pub mod left;
pub mod place;
pub mod processes;
pub mod record;
pub mod steps;
pub mod turn;
pub mod words;

/// What an order or a talk has in its environment, and gives to all that it starts.
pub const MARK: &str = "SMFF_ORDER";

pub fn in_order() -> bool {
    std::env::var_os(MARK).is_some_and(|mark| !mark.is_empty())
}

/// Says something to who began the order. That one may be gone.
pub fn complain(said: impl std::fmt::Display) {
    use std::io::Write;
    let _ = writeln!(std::io::stderr(), "[FAIL] order: {}", base::text::visible(&said.to_string(), true));
}

pub fn sys<T>(done: rustix::io::Result<T>) -> Found<T> {
    done.map_err(|error| std::io::Error::from(error).into())
}

pub fn not<T>(place: impl AsRef<std::path::Path>, why: &str) -> Found<T> {
    base::error::wrong(format!("{} {why}", place.as_ref().display()))
}
