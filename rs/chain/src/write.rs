//! What a chain is made of, and how it is written.
use base::digest::sha256;
use base::json::{Json, Object};

use crate::{Chain, Source, When};

#[derive(Clone, Debug, PartialEq)]
pub struct Piece {
    pub id: String,
    pub name: String,
}

/// `inside` has the steps of one that stands for many.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Step {
    pub id: String,
    pub kind: &'static str,
    pub n: Option<usize>,
    pub title: Option<String>,
    pub state: &'static str,
    pub from: Option<i64>,
    pub to: Option<i64>,
    pub source: Option<&'static str>,
    pub column: usize,
    /// How many are done, and all.
    pub tasks: Option<[usize; 2]>,
    pub pieces: Vec<Piece>,
    pub agents: Option<usize>,
    pub checks: Option<&'static str>,
    pub failed: Vec<String>,
    pub inside: Vec<Step>,
}

/// `seconds`: None while it goes on, from the end of `after`.
#[derive(Clone, Debug, PartialEq)]
pub struct Wait {
    pub after: String,
    pub seconds: Option<i64>,
    pub whom: Option<&'static str>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Next {
    pub what: &'static str,
    pub who: &'static str,
    pub command: String,
}

impl Step {
    pub(crate) fn new(kind: &'static str, n: Option<usize>, state: &'static str) -> Step {
        let id = n.map_or_else(|| kind.into(), |n| format!("{kind}-{n}"));
        Step { id, kind, n, state, ..Step::default() }
    }

    /// One that would end before it begins has no beginning. It is as certain as the least of its two times.
    pub(crate) fn at(mut self, from: When, to: When) -> Step {
        let from = from.filter(|(from, _)| to.is_none_or(|(to, _)| *from <= to));
        (self.from, self.to) = (from.map(|(at, _)| at), to.map(|(at, _)| at));
        self.source = from.into_iter().chain(to).map(|(_, source)| source).max().map(|source| match source {
            Source::Log => "log",
            Source::Git => "git",
            Source::Deduced => "deduced",
        });
        self
    }

    pub(crate) fn goes_on(&self) -> bool {
        self.to.is_none() && matches!(self.state, "now" | "failed")
    }
}

impl Json for Piece {
    fn write(&self, out: &mut String) {
        let mut object = Object::new(out);
        object.put("id", &self.id).put("name", &self.name);
        object.end();
    }
}

impl Json for Step {
    fn write(&self, out: &mut String) {
        let mut object = Object::new(out);
        object.put("id", &self.id).put("kind", self.kind).put("n", &self.n).put("title", &self.title).put("state", self.state);
        object.put("from", &self.from).put("to", &self.to).put("source", &self.source).put("column", &self.column);
        object.put("tasks", &self.tasks.map(Vec::from)).put("pieces", &self.pieces).put("agents", &self.agents);
        object.put("checks", &self.checks).put("failed", &self.failed);
        if !self.inside.is_empty() {
            object.put("inside", &self.inside);
        }
        object.end();
    }
}

impl Json for Wait {
    fn write(&self, out: &mut String) {
        let mut object = Object::new(out);
        object.put("after", &self.after).put("seconds", &self.seconds).put("for", &self.whom);
        object.end();
    }
}

impl Json for Next {
    fn write(&self, out: &mut String) {
        let mut object = Object::new(out);
        object.put("do", self.what).put("who", self.who).put("command", &self.command);
        object.end();
    }
}

/// `digest` is of all the rest.
impl Json for Chain {
    fn write(&self, out: &mut String) {
        let put = |out: &mut String, digest: Option<&str>| {
            let mut object = Object::new(out);
            object.put("steps", &self.steps).put("waits", &self.waits).put("work", &self.work).put("waited", &self.waited);
            object.put("unknown", &self.unknown).put("branches", &self.branches).put("next", &self.next);
            digest.into_iter().for_each(|digest| {
                object.put("digest", digest);
            });
            object.end();
        };
        let mut said = String::new();
        put(&mut said, None);
        put(out, Some(&sha256(said.as_bytes())));
    }
}
