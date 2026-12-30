//! What a CLI prints, read in one place while it comes: its session, whether it failed, its last answer and the end of its output.
//!
//! What cannot be read is not known, and the order ends as it ends.
use crate::record::of;
use base::json::{Value, parse};
use kernel::safe_fs::{self, Name};

use crate::cli::{Cli, Session};
use crate::place::{Id, Orders};

/// Bytes: of an answer in JSON, of a line, and of the output that stays.
pub(crate) const MOST: usize = 4_000_000;
const LINE: usize = 1 << 16;
const SAID: usize = 200_000;
/// The file of an order where Codex leaves its last answer.
pub const LAST: &str = "last";

pub struct Heard {
    cli: Cli,
    session: Option<Session>,
    failed: bool,
    output: Vec<u8>,
    answered: Vec<u8>,
    line: Vec<u8>,
}

/// Adds to what is kept, and leaves the last `most` bytes.
fn keep(kept: &mut Vec<u8>, data: &[u8], most: usize) {
    kept.extend_from_slice(data);
    kept.drain(..kept.len().saturating_sub(most));
}

/// An object of JSON, or the last result of a list.
fn object(line: &[u8]) -> Option<Value> {
    match parse(&String::from_utf8_lossy(line))? {
        Value::List(all) => all.into_iter().rev().find(|one| one.dict().is_some() && of(one, "type").text() == Some("result")),
        one => one.dict().is_some().then_some(one),
    }
}

impl Heard {
    pub fn new(cli: Cli) -> Self {
        Self { cli, session: None, failed: false, output: Vec::new(), answered: Vec::new(), line: Vec::new() }
    }

    /// `answer`: it is of its standard output, and not of its errors.
    pub fn add(&mut self, data: &[u8], answer: bool) {
        keep(&mut self.output, data, SAID);
        match self.cli {
            _ if !answer => (),
            Cli::Claude => keep(&mut self.answered, data, MOST),
            Cli::Codex => {
                for part in data.split_inclusive(|byte| *byte == b'\n') {
                    if self.line.len() <= LINE {
                        self.line.extend_from_slice(part);
                    }
                    if part.ends_with(b"\n") {
                        self.whole_line();
                    }
                }
            }
        }
    }

    fn whole_line(&mut self) {
        let line = std::mem::take(&mut self.line);
        let Some(said) = (line.len() <= LINE).then(|| object(&line)).flatten() else { return };
        match of(&said, "type").text() {
            Some("thread.started") => self.named(said.get("thread_id")),
            Some("turn.completed") => self.failed = false,
            Some("turn.failed") => self.failed = true,
            _ => (),
        }
    }

    fn named(&mut self, session: Option<&Value>) {
        if let Some(session) = session.and_then(Value::text).and_then(|said| Session::new(said).ok()) {
            self.session = Some(session);
        }
    }

    pub fn session(&self) -> Option<&Session> {
        self.session.as_ref()
    }

    /// Whether the CLI says that it did not do its work, also with a good exit code.
    pub fn failed(&self) -> bool {
        self.failed
    }

    pub fn output(&self) -> &[u8] {
        &self.output
    }

    /// The last answer, once nothing more comes.
    pub fn end(&mut self, orders: &Orders, id: &Id) -> Option<String> {
        let answer = match self.cli {
            Cli::Codex => {
                self.whole_line();
                let last = Name::new(&format!("smff/orders/{id}/{LAST}")).ok()?;
                let mut said = safe_fs::read_start(orders.common(), &last, Some(MOST as u64)).ok()??;
                said.truncate(MOST);
                String::from_utf8_lossy(&said).into_owned()
            }
            Cli::Claude => {
                let last = self.answered.trim_ascii_end().rsplit(|byte| *byte == b'\n').next().unwrap_or_default();
                let said = object(last)?;
                self.named(said.get("session_id"));
                self.failed = said.get("is_error") == Some(&Value::Bool(true));
                let answer = of(&said, "result").text()?;
                // Half a character has no bytes in a file.
                base::text::utf8(answer).map_or_else(|| base::text::visible(answer, true), Into::into)
            }
        };
        Some(answer).filter(|answer| !answer.is_empty())
    }
}

#[cfg(test)]
#[path = "../tests/unit/heard.rs"]
mod tests;
