//! The sub-agents and the sessions of a log, one event after another.
//!
//! A sub-agent is joined to its session by the log, and to a feature when its event names one (`log`) or when exactly one
//! phase or review was handed out in the 5 minutes before it started and no other took it (`deduced`). One whose end is not
//! recorded leaves with its session or after 12 hours.
use std::collections::{HashMap, HashSet};

use crate::events::Event;
use crate::json::{Json, Object};
use crate::named::Named;

/// Seconds that something without an end can last.
pub const LIMIT: i64 = 12 * 3600;
/// Seconds that a hand-out waits for its agent.
pub(crate) const HANDED: i64 = 5 * 60;

/// From when to when something was, and what says its end: `log`, `session` or `limit`.
#[derive(Clone, Debug, PartialEq)]
pub struct Span {
    pub from: i64,
    pub to: Option<i64>,
    pub ended: Option<&'static str>,
}

impl Span {
    fn new(from: i64) -> Self {
        Span { from, to: None, ended: None }
    }

    /// One that lasts more than the limit was not seen to end.
    fn close(&mut self, at: i64, how: &'static str) {
        let late = at - self.from > LIMIT && how != "log";
        (self.to, self.ended) = if late { (Some(self.from + LIMIT), Some("limit")) } else { (Some(at), Some(how)) };
    }

    /// Whether it still is, now.
    pub fn goes_on(&mut self, now: i64) -> bool {
        if self.ended.is_none() && now - self.from >= LIMIT {
            self.close(self.from + LIMIT, "limit");
        }
        self.ended.is_none()
    }
}

/// It is written as `[from, to, ended]`.
impl Json for Span {
    fn write(&self, out: &mut String) {
        out.push('[');
        self.from.write(out);
        out.push_str(", ");
        self.to.write(out);
        out.push_str(", ");
        self.ended.write(out);
        out.push(']');
    }
}

/// What is handed out: a phase or the review of a feature. `work`: `build`, `fix` or `review`.
#[derive(Clone, Debug, Default, Eq, Hash, PartialEq)]
pub struct Task {
    pub feature: Option<String>,
    pub phase: Option<i64>,
    pub work: Option<&'static str>,
}

#[derive(Clone, Debug, PartialEq)]
pub enum Kind {
    Agent {
        task: Task,
        source: Option<&'static str>,
        id: String,
        r#type: Option<String>,
    },
    /// `started`: whether its start is recorded. `turns`: None when they are not recorded.
    Session {
        started: bool,
        turns: Option<Vec<Span>>,
    },
}

/// A sub-agent or a session. `working` is None when it is not known, and `home` the project that it is shown in.
#[derive(Clone, Debug, PartialEq)]
pub struct Worked {
    pub kind: Kind,
    pub session: String,
    pub cli: String,
    pub span: Span,
    pub working: Option<bool>,
    pub home: Option<String>,
    /// When it was last at work.
    pub last: i64,
}

impl Worked {
    pub fn is_agent(&self) -> bool {
        matches!(self.kind, Kind::Agent { .. })
    }

    pub fn feature(&self) -> Option<&str> {
        if let Kind::Agent { task, .. } = &self.kind { task.feature.as_deref() } else { None }
    }

    pub(crate) fn put(&self, object: &mut Object) {
        match &self.kind {
            Kind::Agent { task, source, id, r#type } => {
                object.put("feature", &task.feature).put("phase", &task.phase).put("work", &task.work).put("source", source);
                object.put("kind", "agent").put("session", &self.session).put("id", id).put("cli", &self.cli).put("type", r#type);
                object.put("from", &self.span.from).put("to", &self.span.to).put("ended", &self.span.ended);
            }
            Kind::Session { started, turns } => {
                object.put("kind", "session").put("session", &self.session).put("cli", &self.cli);
                object.put("from", &self.span.from).put("to", &self.span.to).put("started", started).put("turns", turns);
            }
        }
        object.put("working", &self.working);
        if let Some(home) = &self.home {
            object.put("home", home);
        }
    }
}

impl Json for Worked {
    fn write(&self, out: &mut String) {
        let mut object = Object::new(out);
        self.put(&mut object);
        object.end();
    }
}

type Session<'a> = (&'a str, &'a str);
type Key<'a> = (Session<'a>, &'a str);

#[derive(Default)]
pub struct Agents<'a> {
    pub all: Vec<Worked>,
    last: HashMap<Key<'a>, usize>,
    handed: Vec<(i64, Task)>,
    /// Session -> its agents since it last ended.
    open: HashMap<Session<'a>, Vec<usize>>,
    /// The last agent that took each task.
    took: HashMap<Task, usize>,
    /// Agent -> the event with which it asked again.
    pub twice: HashMap<usize, usize>,
    /// An end before any start.
    ends: HashMap<Key<'a>, i64>,
}

impl<'a> Agents<'a> {
    /// `number` is the place of the event in the log.
    pub fn take(&mut self, event: &'a Event, number: usize, named: &Named) {
        match (event.event, event.session_key(), event.text("id")) {
            ("phase checked" | "review started", ..) => self.hand(event, number, named),
            ("session finished", Some(session), _) => self.leave(session, event.at),
            ("agent started", Some(session), Some(id)) => self.start(event, (session, id), named),
            ("agent finished", Some(session), Some(id)) => self.finish((session, id), event.at),
            _ => {}
        }
    }

    fn hand(&mut self, event: &Event, number: usize, named: &Named) {
        let work = match (event.event, event.text("result")) {
            ("review started", _) => "review",
            (_, Some("build")) => "build",
            (_, Some("checks_failed")) => "fix",
            _ => return,
        };
        let Some(feature) = named.key(event.feature.as_deref()) else { return };
        let what = Task { feature: Some(feature.into()), phase: event.count("phase"), work: Some(work) };
        if let Some(&taker) = self.took.get(&what) {
            let span = &self.all[taker].span;
            if span.ended.is_none() && event.at - span.from <= LIMIT {
                self.twice.entry(taker).or_insert(number); // it asks for its own brief
                return;
            }
        }
        let is_free =
            |last: &Worked| last.span.ended.is_none() && last.feature().is_none() && event.at - last.span.from <= HANDED;
        if work == "review" && self.all.last().is_some_and(is_free) {
            return; // who has just started may be the one that asks for it: nobody is known to take it
        }
        self.handed.retain(|(_, one)| *one != what);
        self.handed.push((event.at, what));
    }

    /// The task of a sub-agent that starts, and where that comes from.
    fn joined(&mut self, event: &Event, named: &Named) -> (Task, Option<&'static str>) {
        self.handed.retain(|(at, _)| event.at - at <= HANDED);
        if let Some(feature) = named.key(event.feature.as_deref()) {
            self.handed.retain(|(_, one)| one.feature.as_deref() != Some(feature));
            return (Task { feature: Some(feature.into()), ..Task::default() }, Some("log"));
        }
        let mut waiting = std::mem::take(&mut self.handed); // with two, this one may have taken any of them
        match waiting.pop() {
            Some((_, task)) if waiting.is_empty() => (task, Some("deduced")),
            _ => (Task::default(), None),
        }
    }

    fn start(&mut self, event: &'a Event, key: Key<'a>, named: &Named) {
        if let Some(&last) = self.last.get(&key) {
            let span = &mut self.all[last].span;
            if span.ended.is_none() {
                if event.at - span.from <= LIMIT {
                    return;
                }
                span.close(event.at, "limit");
            }
        }
        let (task, source) = self.joined(event, named);
        let place = self.all.len();
        self.took.insert(task.clone(), place);
        let ((_, session), id) = key;
        self.all.push(Worked {
            kind: Kind::Agent { task, source, id: id.into(), r#type: event.text("type").map(str::to_string) },
            session: session.into(),
            cli: event.agent.clone(),
            span: Span::new(event.at),
            working: None,
            home: None,
            last: 0,
        });
        self.last.insert(key, place);
        self.open.entry(key.0).or_default().push(place);
        if self.ends.remove(&key).is_some_and(|end| event.at - end <= HANDED) {
            self.finish(key, event.at); // the clock went back while it worked
        }
    }

    fn finish(&mut self, key: Key<'a>, at: i64) {
        match self.last.get(&key) {
            Some(&last) => self.all[last].span.close(at, "log"), // the last end counts, also after one that was only deduced
            None => {
                self.ends.insert(key, at);
            }
        }
    }

    fn leave(&mut self, session: Session<'a>, at: i64) {
        for place in self.open.remove(&session).unwrap_or_default() {
            let span = &mut self.all[place].span;
            if span.ended.is_none() {
                span.close(at, "session");
            }
        }
    }
}

#[derive(Default)]
pub struct Sessions<'a> {
    /// The sub-agents: in Codex they have turns of their own.
    pub inner: HashSet<Session<'a>>,
    /// `last` is when each one was last seen.
    pub all: Vec<Worked>,
    last: HashMap<Session<'a>, usize>,
    clis: HashSet<&'a str>,
}

impl<'a> Sessions<'a> {
    /// The session of an event: a new one when it has not begun or has ended.
    fn open(&mut self, event: &'a Event, session: Session<'a>, started: bool) -> &mut Worked {
        let place = match self.last.get(&session) {
            Some(&place) if self.all[place].span.to.is_none() => place,
            _ => {
                let turns = self.clis.contains(event.agent.as_str()).then(Vec::new);
                self.all.push(Worked {
                    kind: Kind::Session { started, turns },
                    session: session.1.into(),
                    cli: event.agent.clone(),
                    span: Span::new(event.at),
                    working: None,
                    home: None,
                    last: event.at,
                });
                self.last.insert(session, self.all.len() - 1);
                self.all.len() - 1
            }
        };
        self.all[place].last = event.at;
        &mut self.all[place]
    }

    pub fn take(&mut self, event: &'a Event) {
        let (Some(session), at) = (event.session_key(), event.at) else { return };
        if event.event.starts_with("agent ") {
            if let Some(&place) = self.last.get(&session).filter(|_| event.text("id").is_some()) {
                self.all[place].last = at;
            }
            return;
        }
        if self.inner.contains(&session) {
            return;
        }
        if event.event == "session started" {
            self.open(event, session, true);
            return;
        }
        if event.event == "turn started" {
            self.clis.insert(&event.agent);
            let Kind::Session { turns, .. } = &mut self.open(event, session, false).kind else { return };
            let turns = turns.get_or_insert_default();
            if let Some(last) = turns.last_mut().filter(|last| last.ended.is_none()) {
                if at - last.from <= LIMIT {
                    return;
                }
                last.close(at, "limit");
            }
            turns.push(Span::new(at));
            return;
        }
        let Some(one) = self.last.get(&session).map(|&place| &mut self.all[place]) else { return };
        one.last = at;
        let Kind::Session { turns, .. } = &mut one.kind else { return };
        let turn = turns.as_mut().and_then(|turns| turns.last_mut());
        if event.event == "turn finished" {
            turn.into_iter().for_each(|turn| turn.close(at, "log"));
        } else {
            turn.filter(|turn| turn.ended.is_none()).into_iter().for_each(|turn| turn.close(at, "session"));
            one.span.to = Some(at);
        }
    }
}
