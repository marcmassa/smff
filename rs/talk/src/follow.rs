//! Who follows a talk: from the start of its CLI until it rests.
//!
//! The CLI lives between two turns. It ends when the person closes the talk or says nothing for a time, when it does not stop, and with the
//! panel. Then the talk rests, and its next message starts another CLI, which goes on from there.
use std::collections::HashMap;
use std::os::fd::{AsFd, OwnedFd};
use std::path::Path;
use std::process::{Child, Command};
use std::time::{Duration, Instant};

use base::error::{Found, wrong};
use base::json::Value;
use base::process::ended;
use held::complain;
use held::guard::{Guard, clock, closed, noted};
use held::place::Id;
use held::processes::Tree;
use held::record::{Record, dict, named, of, word};
use held::steps::{collect, pipes_of, since, start};
use held::turn::Turn;
use rustix::process::{Pid, Signal, kill_process};

use crate::ask::{Answer, Asks};
use crate::channel::{Channel, Heard};
use crate::end::finish;
use crate::files::Before;
use crate::lines::{Lines, now};
use crate::may::May;
use crate::pipes::Pipes;
use crate::told::Told;
use crate::{Talks, text};

#[path = "follow_ask.rs"]
mod questions;

/// Seconds between two looks at the processes, and at everything else.
const LOOK: f64 = 1.0;
const STEP: f64 = 0.2;
/// The guard ends a talk only when nobody follows it: thirty years.
const FOREVER: f64 = 1e9;
/// What a CLI has to end its turn, and then to end by itself.
const STOP: Duration = Duration::from_secs(5);
/// Between two pieces of what it is saying.
const PIECE: Duration = Duration::from_millis(500);
/// What is not read yet when the CLI ended is read so many times.
const MORE: usize = 1000;

/// Why the CLI ends.
#[derive(Clone, Debug, PartialEq)]
enum Why {
    Died,
    /// It did not end its turn when it was asked.
    Stopped,
    Rest,
    Idle,
    Panel,
    Signal,
    Wrong(String),
}

impl Why {
    /// Its word in the record, and what the person reads.
    fn said(&self, code: Option<i32>) -> (&'static str, String) {
        let (word, said) = match self {
            Self::Died => {
                let code = code.map_or("no code".into(), |code| code.to_string());
                return ("died", format!("the CLI ended by itself, with {code}"));
            }
            Self::Stopped => ("stopped", "the turn did not end when it was asked, so the CLI was ended"),
            Self::Rest => ("rest", "the talk was closed"),
            Self::Idle => ("idle", "nobody wrote for a time, so the talk rests"),
            Self::Panel => ("panel", "the panel ended, so the CLI was ended"),
            Self::Signal => ("signal", "the talk was told to end"),
            Self::Wrong(why) => return ("wrong", format!("the CLI was ended: {why}")),
        };
        (word, said.into())
    }
}

/// A talk that is held, whose record is written.
pub struct Follow<'a> {
    pub talks: &'a Talks,
    pub id: &'a Id,
    pub record: Record,
    pub root: &'a Path,
    pub may: May,
    pub channel: Box<dyn Channel>,
    pub asks: Asks,
    pub lines: Lines<'a>,
    /// With what the panel said after the first message.
    pub pipes: Pipes,
    /// Its end is that of the panel.
    pub panel: Option<OwnedFd>,
    /// Whether a signal asked to end.
    pub stopped: &'a dyn Fn() -> bool,
    pub rests: Duration,
    /// Since when the person has not said anything.
    pub quiet: Instant,
    pub parted: Instant,
    pub now: Works,
}

#[derive(Default)]
pub struct Works {
    /// The uses of a tool that have no result yet, and whether the person is asked for them.
    uses: HashMap<String, (String, bool)>,
    works: bool,
    /// What there was when the turn began.
    before: Option<Found<Before>>,
    /// When the CLI must have ended its turn.
    stop: Option<Instant>,
    /// The person stopped it: what waits is not sent until they write.
    holds: bool,
    part: String,
    end: Option<Why>,
}

impl Follow<'_> {
    fn set<const N: usize>(&mut self, fields: [(&'static str, Value); N]) {
        let was = ["state", "question"].map(|name| self.record.get(name).clone());
        let new = self.record.clone().with(fields).and_then(|record| {
            let same = was == ["state", "question"].map(|name| record.get(name).clone());
            if same { Ok(record) } else { record.with([("at", now()?)]) }
        });
        match new {
            Ok(record) => self.record = record,
            Err(error) => return complain(error),
        }
        self.talks.save(self.id, &self.record).unwrap_or_else(complain);
    }

    fn keep(&mut self, kind: &str, fields: crate::channel::Fields) {
        self.lines.add(kind, fields).unwrap_or_else(complain);
    }

    fn note(&mut self, said: impl std::fmt::Display) {
        self.keep("note", vec![("text", word(said.to_string()))]);
    }

    fn look(&self) -> Option<Found<Before>> {
        self.may.writes().then(|| Before::now(self.root))
    }

    fn send(&mut self, text: &str, given: &str) {
        self.now.before = self.look();
        let mut said = vec![("text", word(text))];
        said.extend((!given.is_empty()).then(|| ("given", word(given))));
        self.keep("person", said);
        let whole = if given.is_empty() { text.into() } else { format!("{given}\n\n{text}") };
        self.pipes.give.extend(self.channel.say(&whole));
        self.now.works = true;
        self.show();
    }

    fn waits(&self) -> Vec<Value> {
        self.record.list("waits").to_vec()
    }

    fn interrupt(&mut self) {
        if self.now.works && self.now.stop.is_none() {
            self.refuse_all("The person stopped the turn");
            self.pipes.give.extend(self.channel.interrupt());
            self.now.stop = Some(Instant::now() + STOP);
        }
    }

    /// Takes one that waits out of those that do; without a number, the first.
    fn taken(&mut self, number: Option<i64>) -> Option<Value> {
        let mut waits = self.waits();
        let at = waits.iter().position(|one| number.is_none_or(|number| *of(one, "number") == Value::Int(number)))?;
        let one = waits.remove(at);
        self.set([("waits", Value::List(waits))]);
        Some(one)
    }

    fn queue(&mut self, one: Value, at: usize) {
        let mut waits = self.waits();
        waits.insert(at, one);
        self.set([("waits", Value::List(waits))]);
    }

    fn first(&mut self, one: Value) {
        self.queue(one, 0);
        self.now.holds = false;
        self.interrupt();
    }

    fn told(&mut self, told: Told) {
        self.quiet = Instant::now();
        match told {
            Told::Say { text, .. } if !self.now.works && self.now.end.is_none() => {
                self.now.holds = false;
                self.send(&text, "");
            }
            Told::Say { text, now, .. } => {
                let number = if let Value::Int(number) = self.record.get("messages") { number + 1 } else { 1 };
                let one = dict([("number", Value::Int(number)), ("text", word(text))]);
                self.set([("messages", Value::Int(number))]);
                // After a stop, what they write goes before what waited.
                if now || self.now.holds {
                    self.first(one);
                } else {
                    self.queue(one, self.waits().len());
                }
            }
            Told::TakeBack(number) => drop(self.taken(Some(number))),
            Told::Now(number) => match self.taken(Some(number)) {
                Some(one) if self.now.works => self.first(one),
                Some(one) => {
                    self.now.holds = false;
                    self.send(text(&one, "text"), "");
                }
                None => (), // it was sent, or taken back
            },
            Told::Answer(said) => match self.asks.answer(said) {
                Ok(now) => self.now(now, true),
                Err(error) => self.note(error),
            },
            Told::Stop => {
                self.now.holds = true;
                self.interrupt();
            }
            Told::Rest => self.now.end = self.now.end.take().or(Some(Why::Rest)),
        }
    }

    /// The CLI works again by itself, as when something ends that it left working.
    fn again(&mut self) {
        if !self.now.works && self.now.end.is_none() {
            self.now.works = true;
            self.show();
        }
    }

    fn heard(&mut self, heard: Heard) {
        // Codex says that a turn began, and can say late that a command of the last one ended.
        let claude = self.record.get("cli").text() == Some("claude");
        if matches!(heard, Heard::Began) || claude && matches!(heard, Heard::Line("agent" | "tool", _)) {
            self.again();
        }
        match heard {
            Heard::Line(kind, fields) => {
                if kind == "agent" && fields.iter().all(|(name, _)| *name != "by") {
                    self.now.part.clear();
                }
                self.uses(kind, &fields);
                self.keep(kind, fields);
            }
            Heard::Part(part) => self.now.part.push_str(&part),
            Heard::Asks(asked) => {
                if self.now.stop.is_some() || self.now.end.is_some() {
                    return self.answered(&asked, &Answer::Ends("The turn ends".into()), true);
                }
                let now = self.asks.ask(asked);
                self.now(now, false);
            }
            Heard::Gone(id) => self.gone(Some(&id)),
            Heard::Began => self.set([("known", Value::Bool(true))]),
            Heard::Session(session) => self.set([("session", word(session.as_str()))]),
            Heard::Used(used) => self.set([("used", used)]),
            Heard::Over => self.over(),
            Heard::Wrong(why) => self.now.end = Some(Why::Wrong(why)),
        }
    }

    fn over(&mut self) {
        (self.now.works, self.now.stop, self.quiet) = (false, None, Instant::now());
        self.now.part.clear();
        self.lines.over().unwrap_or_else(complain);
        let mut said = vec![("text", word("the turn ended")), ("over", Value::Bool(true))];
        match self.now.before.take() {
            Some(Ok(before)) => said.extend(before.since(self.root)),
            Some(Err(error)) => {
                said.push(("unknown", Value::List(vec![word(format!("what this turn changed is not known: {error}"))])));
            }
            None => (),
        }
        self.keep("note", said);
        let goes = self.now.end.is_none();
        // What the CLI left working can still change files, or wait for an answer: with a question open the turn did not end.
        if goes && self.asks.shown() != Value::Null {
            self.again();
        } else {
            self.set([("state", word("ended")), ("question", Value::Null)]);
        }
        if goes
            && !self.now.holds
            && let Some(one) = self.taken(None)
        {
            self.send(text(&one, "text"), "");
        } else if goes {
            self.now.before = self.look();
        }
    }

    /// Takes and gives what there is. Whether the CLI had said something. `listens`: also to the person.
    fn hear(&mut self, seconds: f64, listens: bool) -> bool {
        let (out, told, came) = self.pipes.hear(seconds);
        for line in out {
            for heard in self.channel.hear(&line) {
                self.heard(heard);
            }
            self.pipes.give.extend(self.channel.more());
        }
        for line in &told {
            match Told::read(line) {
                Ok(told) if listens || matches!(told, Told::Say { now: false, .. }) => self.told(told),
                Ok(_) => (),
                Err(error) => self.note(error),
            }
        }
        if !self.now.part.is_empty() && self.parted.elapsed() >= PIECE {
            let part = std::mem::take(&mut self.now.part);
            self.keep("agent", vec![("text", word(part)), ("part", Value::Bool(true))]);
            self.parted = Instant::now();
        }
        came
    }

    /// Until the CLI ends, or must.
    fn follow(&mut self, child: &Child, guard: &mut Guard, tree: &mut Tree) -> Why {
        let mut look = 0.0;
        while !ended(child).unwrap_or(true) {
            if let Some(why) = self.now.end.take() {
                return why;
            }
            if self.pipes.told.is_none() || closed(self.panel.as_ref()) {
                return Why::Panel;
            }
            if (self.stopped)() {
                return Why::Signal;
            }
            if self.now.stop.is_some_and(|stop| Instant::now() >= stop) {
                return Why::Stopped;
            }
            // `Instant` does not count while the computer sleeps.
            if !self.now.works && self.quiet.elapsed() >= self.rests {
                return Why::Idle;
            }
            if let Some(asked) = self.asks.late(self.rests) {
                self.answered(&asked, &Answer::No("Nobody answered in time, so it is refused".into()), false);
                self.show();
            }
            let now = clock();
            if now >= look {
                let _ = tree.look(false); // the next time
                let _ = guard.tell(tree); // without it, this process still ends the talk
                // What works in the folder can write or delete its record: that of this process counts.
                if guard.waits() {
                    self.lines.look().unwrap_or_else(complain);
                    if self.talks.record(self.id).as_ref() != Ok(&self.record) {
                        self.set([]);
                    }
                }
                look = now + LOOK;
            }
            self.hear(STEP, true);
        }
        Why::Died
    }

    /// The CLI ends by itself when nothing more is said to it, or by a signal if it works.
    fn close(&mut self, child: &Child, tree: &mut Tree) {
        let _ = tree.look(false); // once the CLI is gone, nothing says what it started
        self.now.end = Some(Why::Rest); // what waits is not sent
        if self.now.works {
            let _ = kill_process(Pid::from_child(child), Signal::INT); // it is not collected yet, so its number is its own
        }
        self.refuse_all("The talk ends");
        self.pipes.input = None;
        let limit = Instant::now() + STOP;
        while !ended(child).unwrap_or(true) && Instant::now() < limit {
            self.hear(STEP, false);
        }
    }

    fn told_end(&mut self, why: &Why, said: String) {
        let errors = String::from_utf8_lossy(&self.pipes.last).trim().to_owned();
        let mut fields = vec![("text", word(said))];
        if matches!(why, Why::Died | Why::Wrong(_)) {
            fields.push(("error", Value::Bool(true)));
            fields.extend((!errors.is_empty()).then(|| ("said", word(errors))));
        }
        self.keep("note", fields);
    }

    /// Until the talk rests. `turn`: of its folder if it writes, and if not its own. `began` is told once the CLI works. An error only
    /// when nothing of its end could be written.
    pub fn run(mut self, turn: Turn, cli: &Command, first: (&str, &str), began: &mut dyn FnMut()) -> Found<Record> {
        let (talks, id, root) = (self.talks, self.id, self.root);
        let more = dict([("root", named(root)), ("record", self.record.value().clone())]);
        let follow = &mut self;
        let mut tree = Tree::new(None, id, talks.common());
        let mut guard = match Guard::begin(talks, id, clock() + FOREVER, more, &turn, follow.panel.as_ref()) {
            Ok(guard) => guard,
            Err(error) => {
                follow.note(format!("the CLI did not start: {error}"));
                let record = finish(talks, id, follow.record.clone(), root, "start", false);
                turn.free()?;
                return record;
            }
        };
        let (why, left) = match follow.start(cli, &turn, &mut guard, &mut tree) {
            Err(error) => {
                follow.note(format!("the CLI did not start: {error}"));
                ("start", false)
            }
            Ok(mut child) => {
                began();
                follow.send(first.0, first.1);
                let why = follow.follow(&child, &mut guard, &mut tree);
                follow.close(&child, &mut tree);
                let left = !tree.end(&mut || {
                    follow.hear(0.0, false);
                });
                let code = collect(&mut child, left);
                for _ in 0..MORE {
                    if !follow.hear(0.0, false) {
                        break;
                    }
                }
                follow.gone(None);
                if follow.now.works {
                    follow.over();
                }
                let (word, said) = why.said(code);
                follow.told_end(&why, said);
                (word, left)
            }
        };
        if !guard.mine() {
            guard.close(false);
            return talks.record(id);
        }
        let record = finish(talks, id, follow.record.clone(), root, why, left);
        guard.close(record.is_ok());
        if !left {
            turn.free()?;
        }
        record
    }

    /// The CLI is a step that waits until the guard and the record know its number.
    fn start(&mut self, cli: &Command, turn: &Turn, guard: &mut Guard, tree: &mut Tree) -> Found<Child> {
        let mut child = start(self.talks, cli, self.root, turn.as_fd())?;
        let mut begin = || -> Found<()> {
            (self.pipes.input, self.pipes.out, self.pipes.errors) = pipes_of(&mut child)?;
            let pid = child.id().cast_signed();
            let since = since(pid)?;
            *tree = Tree::new(Some((pid, since)), self.id, self.talks.common());
            guard.tell(tree)?;
            if !guard.told() {
                return wrong("who ends it if this process is killed does not listen");
            }
            self.set([("child", noted(pid, since))]);
            self.pipes.give.push(b'\n');
            self.pipes.give();
            Ok(())
        };
        if let Err(error) = begin() {
            self.pipes.input = None; // it waits for this, and ends
            let _ = child.kill(); // it is not collected yet, so its number is its own
            let _ = child.wait();
            return Err(error);
        }
        Ok(child)
    }
}
