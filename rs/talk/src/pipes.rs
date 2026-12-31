//! The pipes between who follows a talk, its CLI and the panel. None of them is waited for.
use std::io::{ErrorKind, Write};
use std::os::fd::{AsFd, OwnedFd};
use std::process::ChildStdin;

use held::guard::{ready, take};
use rustix::event::PollFlags;

use crate::told;

/// Bytes of a line of a CLI, and those that stay of its errors.
const LINE: usize = 32_000_000;
const ERRORS: usize = 4000;

#[derive(Default)]
pub struct Pipes {
    pub input: Option<ChildStdin>,
    pub out: Option<OwnedFd>,
    pub errors: Option<OwnedFd>,
    pub told: Option<OwnedFd>,
    /// What the CLI has not taken yet, and what came without its end.
    pub give: Vec<u8>,
    pub line: Vec<u8>,
    pub said: Vec<u8>,
    pub last: Vec<u8>,
}

/// The whole lines of what came. One that is too long is lost, and it is said.
fn whole(rest: &mut Vec<u8>, more: &[u8], most: usize) -> Vec<Vec<u8>> {
    rest.extend_from_slice(more);
    let mut lines: Vec<Vec<u8>> = Vec::new();
    if let Some(end) = rest.iter().rposition(|byte| *byte == b'\n') {
        let all: Vec<u8> = rest.drain(..=end).collect();
        lines.extend(all.split(|byte| *byte == b'\n').filter(|line| !line.is_empty()).map(Into::into));
    }
    if rest.len() > most {
        rest.clear();
        lines.push(b"a line that is too long".to_vec());
    }
    lines
}

impl Pipes {
    pub fn give(&mut self) {
        let Some(input) = &mut self.input else { return self.give.clear() };
        while !self.give.is_empty() {
            match input.write(&self.give) {
                Ok(size) => drop(self.give.drain(..size)),
                Err(error) if error.kind() == ErrorKind::Interrupted => (),
                Err(error) if error.kind() == ErrorKind::WouldBlock => return,
                Err(_) => return self.input = None, // it does not read more
            }
        }
    }

    /// Takes and gives what there is: the lines of the CLI, those of the panel, and whether something came.
    pub fn hear(&mut self, seconds: f64) -> (Vec<Vec<u8>>, Vec<Vec<u8>>, bool) {
        let reads = |one: &Option<OwnedFd>| one.is_some();
        let input = self.input.as_ref().filter(|_| !self.give.is_empty()).map(|one| (one.as_fd(), PollFlags::OUT));
        let [out, errors, told] =
            [&self.out, &self.errors, &self.told].map(|one| one.as_ref().map(|one| (one.as_fd(), PollFlags::IN)));
        let _ = ready([out, errors, told, input], seconds);
        self.give();
        let before = [&self.out, &self.errors, &self.told].map(reads);
        let get = |pipe: &mut Option<OwnedFd>| {
            let said = pipe.as_ref().and_then(take);
            if said.is_none() {
                *pipe = None;
            }
            said.unwrap_or_default()
        };
        let (out, errors, told) = (get(&mut self.out), get(&mut self.errors), get(&mut self.told));
        let came = !out.is_empty() || !errors.is_empty() || before != [&self.out, &self.errors, &self.told].map(reads);
        self.last.extend_from_slice(&errors);
        self.last.drain(..self.last.len().saturating_sub(ERRORS));
        (whole(&mut self.line, &out, LINE), whole(&mut self.said, &told, told::LINE), came)
    }
}
