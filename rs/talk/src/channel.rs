//! What the follower and a CLI say to each other, whatever its format is. The reading of each CLI is in a file of its own.
use base::json::Value;

use orders::cli::Session;

use crate::ask::{Answer, Asked};
use crate::claude::read;

pub type Fields = Vec<(&'static str, Value)>;

/// What a line of a CLI says.
#[derive(Debug, PartialEq)]
pub enum Heard {
    /// To keep: its kind, and what it has.
    Line(&'static str, Fields),
    /// A piece of what it is saying. All of it comes later, as a line.
    Part(String),
    Asks(Asked),
    /// It does not ask that any more, by the name of the request.
    Gone(String),
    /// It works, and with the permission that it was given.
    Began,
    /// The session has this name, which the CLI gave to it.
    Session(Session),
    /// What was used until now.
    Used(Value),
    /// The turn ended.
    Over,
    /// The CLI is not as it was asked to be, so it must end.
    Wrong(String),
}

pub trait Channel {
    /// What a line of the CLI says. One that nobody knows is a note.
    fn hear(&mut self, line: &[u8]) -> Vec<Heard> {
        read(line).map_or_else(|heard| heard, |said| self.said(&said))
    }
    fn said(&mut self, said: &Value) -> Vec<Heard>;
    /// The bytes of a message of the person.
    fn say(&mut self, text: &str) -> Vec<u8>;
    /// The bytes that end a turn and leave the talk open.
    fn interrupt(&mut self) -> Vec<u8>;
    fn answer(&mut self, asked: &Asked, answer: &Answer) -> Vec<u8>;
    /// What it has to say by itself, after it heard something.
    fn more(&mut self) -> Vec<u8> {
        Vec::new()
    }
}
