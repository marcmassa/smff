//! One order, from the start of its CLI to its end.
use std::io::{ErrorKind, Write};
use std::os::fd::{AsFd, AsRawFd, OwnedFd};
use std::os::unix::process::ExitStatusExt;
use std::path::Path;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::time::{Duration, Instant};

use base::error::{Found, wrong};
use base::process::ended;
use kernel::git_state;
use rustix::event::PollFlags;
use rustix::fs::{OFlags, fcntl_getfl, fcntl_setfl};

use crate::cli::Talk;
use crate::end::{Ended, Outcome, Why, finish};
use crate::guard::{Guard, clock, closed, noted, ready, take};
use crate::heard::{Heard, LAST};
use crate::new::Before;
use crate::place::{Id, Orders};
use crate::processes::Tree;
use crate::program::{BEFORE, Checked};
use crate::record::{Record, seconds, word};
use crate::steps::CLI;
use crate::turn::Turn;
use crate::{complain, sys};

/// Seconds between two looks at the processes, and at everything else.
const LOOK: f64 = 1.0;
const STEP: f64 = 0.2;
/// What is not read yet when the CLI ended is read so many times: a verification may keep its output open.
const MORE: usize = 1000;

/// Rust closes for its children what it opened. What this process was given open, as the pipe of the panel, only a shell can close
/// without `unsafe`. The turn stays: `$1`.
const CLOSE: &str = r#"
keep=$1; shift
for file in /dev/fd/*; do
    fd=${file##*/}
    case $fd in 0|1|2|"$keep") continue ;; *[!0-9]*) exit 2 ;; esac
    eval "exec $fd>&-" || exit 2
done
exec "$@"
"#;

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

pub(crate) fn no_wait(pipe: impl AsFd) -> Found<()> {
    sys(fcntl_getfl(&pipe).and_then(|flags| fcntl_setfl(&pipe, flags | OFlags::NONBLOCK)))
}

fn since(pid: i32) -> Found<i64> {
    let since = git_state::process_start(pid.into())?;
    since.as_deref().and_then(seconds).map_or_else(|| wrong("`ps` does not say when it began"), Ok)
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
        let guard = Guard::begin(self.orders, self.id, &self.record, self.root, limit, &self.turn, pipes.panel.as_ref());
        let mut guard = match guard {
            Ok(guard) => guard,
            Err(error) => {
                complain(format!("the CLI did not start: {error}"));
                let done = finish(self.orders, self.id, self.record, Some(self.root), &Ended::new(Outcome::Fail, None));
                self.turn.free()?;
                return done.map(|(record, _)| (record, false));
            }
        };
        let mut tree = Tree::new(None, self.id, self.orders.common().into());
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
        let turn = sys(rustix::io::dup(self.turn.as_fd()))?; // open for the CLI
        let mut command = Command::new("/bin/bash");
        command.args(["-pc", CLOSE, "order", &turn.as_raw_fd().to_string()]).arg(std::env::current_exe()?).args(["order", CLI]);
        command.arg(cli.get_program()).args(cli.get_args()).current_dir(self.root).env_clear();
        command.envs(cli.get_envs().filter_map(|(name, value)| Some((name, value?))));
        let mut child = command.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped()).spawn()?;
        drop(turn);
        let mut begin = || -> Found<()> {
            pipes.input = child.stdin.take();
            pipes.out = child.stdout.take().map(OwnedFd::from);
            pipes.errors = child.stderr.take().map(OwnedFd::from);
            pipes.input.as_ref().map(no_wait).transpose()?;
            pipes.out.as_ref().map(no_wait).transpose()?;
            pipes.errors.as_ref().map(no_wait).transpose()?;
            let pid = child.id().cast_signed();
            let start = since(pid)?;
            *tree = Tree::new(Some((pid, start)), self.id, self.orders.common().into());
            guard.tell(tree)?;
            if !guard.told() {
                return wrong("who ends it if this process is killed does not listen");
            }
            let noted = noted(pid, start);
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

/// The exit code of the CLI, or below zero the signal that ended it. None for one that does not end.
fn collect(child: &mut Child, left: bool) -> Option<i32> {
    if left {
        let _ = child.kill(); // as in `start`
    }
    let until = Instant::now() + Duration::from_secs(1);
    while !ended(child).unwrap_or(true) {
        if Instant::now() >= until {
            return None;
        }
        std::thread::sleep(Duration::from_millis(10));
    }
    let status = child.wait().ok()?;
    status.code().or_else(|| status.signal().map(|signal| -signal))
}
