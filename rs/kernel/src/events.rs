//! `events.py`: tells what happens in the flow to the modules that listen. No listener changes the result of who tells it.
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::path::Path;

use base::chars::{is_printable, is_word};
use base::error::Found;
use base::json::Value;

use crate::{git_state, optional};

/// The names and the values that an event is told with.
pub type Fields = [(String, Value)];

/// A file of the `listeners` of the catalogue. The binary gives those that it has; only those of an installed module are told.
pub trait Listener {
    /// The module and the path that the catalogue gives it.
    fn place(&self) -> (&'static str, &'static str);

    /// `properties` are for telemetry, and None sends nothing; `log` has only what the table knows, and is None for an event
    /// that is not there.
    fn receive(&self, root: &Path, event: &str, properties: Option<&Fields>, log: Option<&Fields>) -> Found<()>;
}

/// The values that a field can have.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Kind {
    Count,
    Seconds,
    Word,
    Name,
    Names,
    Times,
    Moment,
    Commit,
    /// A commit, or null when there were changes without one.
    Tree,
    One(&'static [&'static str]),
}

type Kinds = &'static [(&'static str, Kind)];

const SESSION: Kinds = &[("session", Kind::Word)];
const AGENT: Kinds = &[("session", Kind::Word), ("id", Kind::Word), ("type", Kind::Word)];
const RESULT: Kind = Kind::One(&["pass", "fail"]);

/// Each event and its own fields. Every one has `feature` too, a word.
pub const KNOWN: &[(&str, Kinds)] = &[
    ("spec started", &[]),
    ("spec checked", &[]),
    ("approval recorded", &[]),
    ("review started", &[]),
    ("feature transitioned", &[("from", Kind::Word), ("to", Kind::Word)]),
    (
        "phase checked",
        &[
            ("phase", Kind::Count),
            ("phases", Kind::Count),
            ("result", Kind::One(&["build", "checks_failed", "done"])),
            ("failed_checks", Kind::Names),
        ],
    ),
    ("work stopped", &[("reason", Kind::One(&["person", "budget", "dependency", "capacity", "conflict", "failed", "other"]))]),
    (
        "review recorded",
        &[
            ("round", Kind::Count),
            ("result", Kind::One(&["approve", "changes"])),
            ("majors", Kind::Count),
            ("minors", Kind::Count),
        ],
    ),
    ("session started", SESSION),
    ("session finished", SESSION),
    ("turn started", SESSION),
    ("turn finished", SESSION),
    ("agent started", AGENT),
    ("agent finished", AGENT),
    ("checks finished", &[("result", RESULT), ("seconds", Kind::Seconds), ("passed", Kind::Count), ("failed", Kind::Count)]),
    (
        "tests finished",
        &[
            ("suite", Kind::Name),
            ("tree", Kind::Tree),
            ("tests", Kind::Count),
            ("failed", Kind::Count),
            ("skipped", Kind::Count),
            ("seconds", Kind::Seconds),
            ("slowest", Kind::Times),
            ("failures", Kind::Names),
        ],
    ),
    ("faults finished", &[("tree", Kind::Tree), ("caught", Kind::Count), ("missed", Kind::Count)]),
    ("verification started", &[("run", Kind::Word), ("commit", Kind::Commit), ("pid", Kind::Count), ("since", Kind::Moment)]),
    (
        "verification finished",
        &[
            ("run", Kind::Word),
            ("commit", Kind::Commit),
            ("result", Kind::One(&["pass", "fail", "unknown"])),
            ("seconds", Kind::Seconds),
        ],
    ),
    ("merge finished", &[("commit", Kind::Commit), ("result", Kind::One(&["merged", "refused"]))]),
    ("action finished", &[("action", Kind::Word), ("result", RESULT), ("seconds", Kind::Seconds)]),
];

impl Kind {
    /// `KINDS`: whether a value is one of these.
    pub fn holds(self, value: &Value) -> bool {
        match self {
            Self::Count => matches!(value, Value::Int(0..1_000_000_000_000_000)),
            Self::Seconds => match value {
                Value::Int(n) => (0..1_000_000_000).contains(n),
                Value::Float(n) => (0.0..1e9).contains(n),
                _ => false,
            },
            Self::Word => value
                .text()
                .is_some_and(|s| (1..=100).contains(&s.chars().count()) && s.chars().all(|c| is_word(c) || ".:+-".contains(c))),
            Self::Name => value.text().is_some_and(|s| (1..=200).contains(&s.chars().count()) && s.chars().all(is_printable)),
            Self::Names => value.list().is_some_and(|items| items.len() <= 50 && items.iter().all(|v| Self::Name.holds(v))),
            Self::Times => value.list().is_some_and(|items| {
                items.len() <= 10
                    && items.iter().all(
                        |pair| matches!(pair.list(), Some([name, time]) if Self::Name.holds(name) && Self::Seconds.holds(time)),
                    )
            }),
            Self::Moment => value.text().is_some_and(|s| {
                let pattern = b"0000-00-00T00:00:00Z";
                s.len() == pattern.len()
                    && s.bytes().zip(pattern).all(|(byte, &want)| if want == b'0' { byte.is_ascii_digit() } else { byte == want })
            }),
            Self::Commit => value.text().is_some_and(git_state::is_object_id),
            Self::Tree => *value == Value::Null || Self::Commit.holds(value),
            Self::One(choices) => value.text().is_some_and(|s| choices.contains(&s)),
        }
    }
}

/// `_known`: what is told that the table has, in the same order; None for an event that is not there.
pub fn known(event: &str, log: &Fields) -> Option<Vec<(String, Value)>> {
    let (_, kinds) = KNOWN.iter().find(|(name, _)| *name == event)?;
    let valid = |(field, value): &&(String, Value)| {
        if field == "feature" {
            Kind::Word.holds(value)
        } else {
            kinds.iter().any(|(name, kind)| field == name && kind.holds(value))
        }
    };
    Some(log.iter().filter(valid).cloned().collect())
}

/// Tells an event to each listener whose module is installed. An error or a panic of one is lost, and the next is told.
pub fn emit(root: &Path, event: &str, properties: Option<&Fields>, log: Option<&Fields>, listeners: &[&dyn Listener]) {
    let _ = catch_unwind(AssertUnwindSafe(|| {
        if let Ok(catalogue) = optional::catalogue(root) {
            tell(root, event, properties, log, listeners, &catalogue, optional::installed);
        }
    }));
}

fn tell(
    root: &Path,
    event: &str,
    properties: Option<&Fields>,
    log: Option<&Fields>,
    listeners: &[&dyn Listener],
    catalogue: &optional::Catalogue,
    installed: impl Fn(&Path, &str) -> Found<bool>,
) {
    // As in _listeners, finish resolving the catalogue before delivering anything.
    let mut places = Vec::new();
    for module in &catalogue.modules {
        for file in &module.listeners {
            match installed(root, &module.name) {
                Ok(true) => places.push((module.name.as_str(), file.as_str())),
                Ok(false) => (),
                Err(_) => return,
            }
        }
    }
    let fields = log.and_then(|log| known(event, log));
    for place in places {
        for listener in listeners {
            if catch_unwind(AssertUnwindSafe(|| listener.place())).ok() == Some(place) {
                let _ = catch_unwind(AssertUnwindSafe(|| listener.receive(root, event, properties, fields.as_deref())));
                break;
            }
        }
    }
}

#[cfg(test)]
#[path = "../tests/unit/events.rs"]
mod tests;
