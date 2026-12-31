//! One order, from the start of its CLI to its end.
use std::io::{ErrorKind, Write};
use std::os::fd::{AsFd, OwnedFd};
use std::path::Path;
use std::process::{Child, ChildStdin};

use base::error::{Found, wrong};
use base::process::ended;
use held::guard::{Guard, clock, closed, noted, ready, take};
use held::processes::Tree;
use held::steps::{collect, no_wait, pipes_of, since, start};
use rustix::event::PollFlags;

use crate::cli::Talk;
use crate::complain;
use crate::end::{Ended, Outcome, Why, finish};
use crate::heard::{Heard, LAST};
use crate::new::Before;
use crate::place::{Id, Orders};
use crate::program::{BEFORE, Checked};
use crate::record::{Record, dict, named, word};
use crate::turn::Turn;

/// Seconds between two looks at the processes, and at everything else.
const LOOK: f64 = 1.0;
const STEP: f64 = 0.2;
/// What is not read yet when the CLI ended is read so many times: a verification may keep its output open.
const MORE: usize = 1000;

/// An order whose record is written and that has the turn of its folder.
pub struct Order<'a> {
    pub orders: &'a Orders,
    pub id: &'a Id,
    pub record: Record,
    pub root: &'a Path,
    pub turn: Turn,
    /// Its end is to be stopped.
    pub panel: Option<OwnedFd>,
    /// Whether a signal asked to stop.
    pub stopped: &'a dyn Fn() -> bool,
    pub text: Vec<u8>,
    /// Of an order of a new feature.
    pub new: Option<Before<'a>>,
}

/// The pipes of the CLI and of the panel. None of them is waited for.
struct Pipes {
    out: Option<OwnedFd>,
    errors: Option<OwnedFd>,
    input: Option<ChildStdin>,
    /// What the CLI has not taken yet.
    text: Vec<u8>,
    panel: Option<OwnedFd>,
    closed: bool,
    heard: Heard,
}

impl Pipes {
    /// Takes and gives what there is, and says whether the CLI had said something, or closed.
    fn hear(&mut self, seconds: f64) -> bool {
        let [out, errors, _, input] = ready(
            [
                self.out.as_ref().map(|one| (one.as_fd(), PollFlags::IN)),
                self.errors.as_ref().map(|one| (one.as_fd(), PollFlags::IN)),
                self.panel.as_ref().map(|one| (one.as_fd(), PollFlags::IN)),
                self.input.as_ref().map(|one| (one.as_fd(), PollFlags::OUT)),
            ],
            seconds,
        );
        for (is, pipe, answer) in [(out, &mut self.out, true), (errors, &mut self.errors, false)] {
            if is {
                match pipe.as_ref().and_then(take) {
                    Some(said) => self.heard.add(&said, answer),
                    None => *pipe = None,
                }
            }
        }
        if closed(self.panel.as_ref()) {
            (self.panel, self.closed) = (None, true);
        }
        if input {
            self.give();
        }
        out || errors
    }

    fn give(&mut self) {
        let Some(input) = &mut self.input else { return };
        while !self.text.is_empty() {
            match input.write(&self.text) {
                Ok(size) => drop(self.text.drain(..size)),
                Err(error) if error.kind() == ErrorKind::Interrupted => (),
                Err(error) if error.kind() == ErrorKind::WouldBlock => return,
                Err(_) => break, // it does not read more
            }
        }
        self.input = None;
    }
}

impl Order<'_> {
    /// Its record, and whether the CLI ended well and the record says so. Nothing that it left runs, or the record says `left`.
    /// `began` is told once the CLI works. An error only when nothing of it could be written.
    pub fn run(mut self, checked: &Checked, talk: Talk, began: &mut dyn FnMut(&Record)) -> Found<(Record, bool)> {
        let limit = clock() + self.record.minutes()? * 60.0;
        let cli = crate::cli::Cli::new(self.record.get("cli").text().unwrap_or_default())?;
        let panel = self.panel.take();
        if let Some(panel) = &panel {
            no_wait(panel)?; // two processes look at it
        }
        let mut pipes =
            Pipes { out: None, errors: None, input: None, text: Vec::new(), panel, closed: false, heard: Heard::new(cli) };
        let more = dict([("root", named(self.root)), ("record", self.record.value().clone())]);
        let guard = Guard::begin(self.orders, self.id, limit, more, &self.turn, pipes.panel.as_ref());
        let mut guard = match guard {
            Ok(guard) => guard,
            Err(error) => {
                complain(format!("the CLI did not start: {error}"));
                let done = finish(self.orders, self.id, self.record, Some(self.root), &Ended::new(Outcome::Fail, None));
                self.turn.free()?;
                return done.map(|(record, _)| (record, false));
            }
        };
        let mut tree = Tree::new(None, self.id, self.orders.common());
        let new = self.new.take();
        let (mut ended, mut code) = (Ended::new(Outcome::Fail, None), None);
        match self.start(checked, talk, &mut pipes, &mut guard, &mut tree) {
            Err(error) => complain(format!("the CLI did not start: {error}")),
            Ok(mut child) => {
                began(&self.record);
                let forced = self.follow(&child, limit, &mut pipes, &mut guard, &mut tree);
                let left = !tree.end(&mut || {
                    pipes.hear(0.0);
                });
                code = collect(&mut child, left);
                pipes.input = None;
                for _ in 0..MORE {
                    if !pipes.hear(0.0) {
                        break;
                    }
                }
                let stopped = if pipes.closed { Why::Panel } else { Why::Signal };
                ended.why = if left { Some(Why::Left) } else { (forced == Some(Outcome::Stopped)).then_some(stopped) };
                ended.result = forced.unwrap_or(if code == Some(0) { Outcome::Pass } else { Outcome::Fail });
            }
        }
        if !guard.mine() {
            guard.close(false);
            return Ok((self.orders.record(self.id)?, false));
        }
        ended.code = code;
        ended.new = new.as_ref();
        ended.answer = pipes.heard.end(self.orders, self.id);
        if ended.result == Outcome::Pass && pipes.heard.failed() {
            ended.result = Outcome::Fail;
        }
        self.named(&pipes)?;
        ended.output = pipes.heard.output();
        let (record, written) = finish(self.orders, self.id, self.record, Some(self.root), &ended)?;
        guard.close(written);
        if ended.why != Some(Why::Left) {
            self.turn.free()?;
        }
        Ok((record, written && ended.result == Outcome::Pass))
    }

    /// The CLI is a step that waits until the guard and the record know its number.
    fn start(&mut self, checked: &Checked, talk: Talk, pipes: &mut Pipes, guard: &mut Guard, tree: &mut Tree) -> Found<Child> {
        let last = self.orders.at(self.id).join(LAST);
        let cli = checked.command(self.id, self.root, talk, &last)?;
        let mut child = start(self.orders, &cli, self.root, self.turn.as_fd())?;
        let mut begin = || -> Found<()> {
            (pipes.input, pipes.out, pipes.errors) = pipes_of(&mut child)?;
            let pid = child.id().cast_signed();
            let since = since(pid)?;
            *tree = Tree::new(Some((pid, since)), self.id, self.orders.common());
            guard.tell(tree)?;
            if !guard.told() {
                return wrong("who ends it if this process is killed does not listen");
            }
            let noted = noted(pid, since);
            self.record = self.record.clone().with([("child", noted)])?;
            self.orders.save(self.id, &self.record)?;
            checked.same()?;
            if (self.stopped)() || closed(pipes.panel.as_ref()) {
                return wrong(BEFORE);
            }
            pipes.text = std::mem::take(&mut self.text);
            pipes.text.insert(0, b'\n');
            pipes.give();
            Ok(())
        };
        if let Err(error) = begin() {
            pipes.input = None; // it waits for this, and ends
            let _ = child.kill(); // it is not collected yet, so its number is its own
            let _ = child.wait();
            return Err(error);
        }
        Ok(child)
    }

    /// Until the CLI ends, or must: why it must, or None.
    fn follow(&mut self, child: &Child, limit: f64, pipes: &mut Pipes, guard: &mut Guard, tree: &mut Tree) -> Option<Outcome> {
        let mut look = 0.0;
        while !ended(child).unwrap_or(true) {
            if pipes.closed || (self.stopped)() {
                return Some(Outcome::Stopped);
            }
            let now = clock();
            if now >= limit {
                return Some(Outcome::Limit);
            }
            if now >= look {
                let _ = tree.look(false); // the next time
                let _ = guard.tell(tree); // without it, this process still ends the order
                self.keep(guard);
                look = now + LOOK;
            }
            pipes.hear(STEP);
            match self.named(pipes) {
                Ok(true) => self.keep(guard),
                Ok(false) => (),
                Err(error) => complain(error),
            }
        }
        (clock() >= limit).then_some(Outcome::Limit)
    }

    /// The order can write its record too: one that is not this one is written again, unless the guard writes the end.
    fn keep(&self, guard: &Guard) {
        if guard.waits() && self.orders.record(self.id).as_ref() != Ok(&self.record) {
            let _ = std::fs::create_dir(self.orders.at(self.id)); // it can have deleted it
            let _ = self.orders.save(self.id, &self.record).map_err(complain);
        }
    }

    /// Takes the session that the CLI said, and says whether it is another one.
    fn named(&mut self, pipes: &Pipes) -> Found<bool> {
        let Some(session) = pipes.heard.session().map(|session| session.as_str()) else { return Ok(false) };
        let new = self.record.get("session").text() != Some(session);
        if new {
            self.record = self.record.clone().with([("session", word(session))])?;
        }
        Ok(new)
    }
}
