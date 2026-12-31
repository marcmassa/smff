//! `talk`: to work with an agent, live (FEAT-029). A process of SMFF, the follower, stands between the page and the CLI.
//!
//! The panel starts it and tells it what the person does by its standard input; what is said is kept, and the page reads it from there.
use std::time::Duration;

use base::error::Found;
use base::json::Value;
use held::guard;
use held::place::{Kind, Place};
use held::record::of;

pub mod ask;
mod ask_hook;
mod begin;
mod channel;
mod claude;
mod codex;
mod codex_home;
pub mod end;
mod files;
mod follow;
pub mod lines;
pub mod may;
mod may_checks;
mod may_codex;
mod may_files;
mod may_words;
pub mod moved;
pub mod panel;
mod pipes;
mod told;

pub use begin::lacks;
pub use codex_home::stops;

pub struct Talk;

impl Kind for Talk {
    const NAME: &'static str = "talk";
    const FOLDER: &'static str = "smff/talks";
    const RECORD: &'static str = "talk.json";
    const LETTER: &'static str = "t-";
    const ONE: &'static str = "a talk";
}

pub type Talks = Place<Talk>;

/// How long a talk waits for the person, while the computer is awake.
pub const RESTS: Duration = Duration::from_secs(30 * 60);

/// The text of a field; empty without one.
fn text<'a>(said: &'a Value, name: &str) -> &'a str {
    of(said, name).text().unwrap_or_default()
}

/// The exit code of `talk`; None for another command. `rests`: `RESTS`, or less in a test.
pub fn serve(command: &str, args: &[String], rests: Duration) -> Option<Found<u8>> {
    (command == Talk::NAME).then(|| {
        let step = held::steps::serve(args, || guard::guard(end::guarded)).or_else(|| ask_hook::serve(args));
        step.unwrap_or_else(|| begin::serve(args, rests))
    })
}
