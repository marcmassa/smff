//! The lines of an activity log: the table of events, and what is taken of each line. Its format is public
//! (`.agents/schemas/activity.json`, `docs/telemetry.md`): any program may have written it.
use crate::chars::{is_printable, is_word};
use crate::clock::moment;
use crate::json::{Json, Object, Value, parse_bytes};

#[derive(Clone, Copy, Debug)]
pub enum Kind {
    Count,
    Seconds,
    Word,
    Names,
    Name,
    Times,
    Moment,
    Commit,
    Tree,
    One(&'static [&'static str]),
}

type Fields = &'static [(&'static str, Kind)];

const SESSION: Fields = &[("session", Kind::Word)];
const AGENT: Fields = &[("session", Kind::Word), ("id", Kind::Word), ("type", Kind::Word)];
const RESULT: Kind = Kind::One(&["pass", "fail"]);

/// Each event and its own fields; every one has `feature` too.
pub const KNOWN: &[(&str, Fields)] = &[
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

/// Whether it is the whole name of an object of git.
pub fn is_commit(said: &str) -> bool {
    matches!(said.len(), 40 | 64) && said.bytes().all(|byte| matches!(byte, b'0'..=b'9' | b'a'..=b'f'))
}

fn is_moment(said: &str) -> bool {
    let form = "dddd-dd-ddTdd:dd:ddZ";
    said.len() == form.len()
        && said.bytes().zip(form.bytes()).all(|(one, kind)| if kind == b'd' { one.is_ascii_digit() } else { one == kind })
}

impl Kind {
    pub fn holds(self, value: &Value) -> bool {
        match (self, value) {
            (Kind::Count, Value::Int(number)) => (0..1_000_000_000_000_000).contains(number),
            (Kind::Seconds, Value::Int(number)) => (0..1_000_000_000).contains(number),
            (Kind::Seconds, Value::Float(number)) => (0.0..1e9).contains(number),
            (Kind::Word, Value::Text(said)) => {
                let long = said.chars().count();
                (1..=100).contains(&long) && said.chars().all(|one| is_word(one) || matches!(one, '.' | ':' | '+' | '-'))
            }
            (Kind::Name, Value::Text(said)) => (1..=200).contains(&said.chars().count()) && said.chars().all(is_printable),
            (Kind::Names, Value::List(items)) => items.len() <= 50 && items.iter().all(|one| Kind::Name.holds(one)),
            (Kind::Times, Value::List(items)) => {
                let is_pair =
                    |one: &Value| matches!(one.list(), Some([name, time]) if Kind::Name.holds(name) && Kind::Seconds.holds(time));
                items.len() <= 10 && items.iter().all(is_pair)
            }
            (Kind::Moment, Value::Text(said)) => is_moment(said),
            (Kind::Commit | Kind::Tree, Value::Text(said)) => is_commit(said),
            (Kind::Tree, Value::Null) => true,
            (Kind::One(names), Value::Text(said)) => names.contains(&said.as_str()),
            _ => false,
        }
    }
}

/// A line of the log. It has every field of its event: `Null` is for one that is missing or is not what the table says.
#[derive(Clone, Debug, PartialEq)]
pub struct Event {
    pub event: &'static str,
    pub at: i64,
    pub feature: Option<String>,
    pub agent: String,
    pub worktree: Option<String>,
    pub fields: Vec<(&'static str, Value)>,
}

impl Event {
    pub fn get(&self, name: &str) -> Option<&Value> {
        self.fields.iter().find(|(field, _)| *field == name).map(|(_, value)| value)
    }

    pub fn text(&self, name: &str) -> Option<&str> {
        self.get(name)?.text()
    }

    pub fn count(&self, name: &str) -> Option<i64> {
        if let Some(Value::Int(number)) = self.get(name) { Some(*number) } else { None }
    }

    pub fn seconds(&self) -> Option<Number> {
        match self.get("seconds")? {
            Value::Int(number) => Some(Number::Whole(*number)),
            Value::Float(number) => Some(Number::Part(*number)),
            _ => None,
        }
    }

    pub fn session(&self) -> Option<&str> {
        self.text("session")
    }
}

impl Json for Event {
    fn write(&self, out: &mut String) {
        let mut object = Object::new(out);
        for (name, value) in &self.fields {
            object.put(name, value);
        }
        object.put("feature", &self.feature).put("at", &self.at).put("event", self.event).put("agent", &self.agent);
        object.put("worktree", &self.worktree);
        object.end();
    }
}

/// A time as the log has it: whole or with a fraction, and it stays so.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Number {
    Whole(i64),
    Part(f64),
}

impl Number {
    pub fn value(self) -> f64 {
        match self {
            Number::Whole(number) => number as f64,
            Number::Part(number) => number,
        }
    }

    /// The sum, whole when both are.
    pub fn plus(self, other: Number) -> Number {
        match (self, other) {
            (Number::Whole(one), Number::Whole(two)) => Number::Whole(one + two),
            _ => Number::Part(self.value() + other.value()),
        }
    }

    pub fn minus(self, other: Number) -> Number {
        match other {
            Number::Whole(number) => self.plus(Number::Whole(-number)),
            Number::Part(number) => self.plus(Number::Part(-number)),
        }
    }
}

impl Json for Number {
    fn write(&self, out: &mut String) {
        match self {
            Number::Whole(number) => number.write(out),
            Number::Part(number) => number.write(out),
        }
    }
}

/// Why a line is skipped: it is not of the format, or its version or its event is not known.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Skipped {
    Lines,
    Events,
    Versions,
}

pub fn event_of(line: &[u8]) -> Result<Event, Skipped> {
    let said = parse_bytes(line).filter(|said| said.dict().is_some()).ok_or(Skipped::Lines)?;
    match said.get("v") {
        Some(Value::Int(1)) => {}
        Some(Value::Int(_) | Value::Big(_)) => return Err(Skipped::Versions),
        _ => return Err(Skipped::Lines),
    }
    let text = |name: &str| said.get(name).and_then(Value::text);
    let (name, at) = text("event").zip(text("at").and_then(moment)).ok_or(Skipped::Lines)?;
    let &(event, kinds) = KNOWN.iter().find(|(known, _)| *known == name).ok_or(Skipped::Events)?;
    let taken = |name: &str, kind: Kind| said.get(name).filter(|value| kind.holds(value)).cloned();
    let word = |name: &str, kind: Kind| taken(name, kind).and_then(|value| value.text().map(str::to_string));
    let mut fields: Vec<_> = kinds.iter().map(|&(name, kind)| (name, taken(name, kind).unwrap_or(Value::Null))).collect();
    for (_, value) in fields.iter_mut().filter(|(name, _)| *name == "since") {
        *value = value.text().and_then(moment).map_or(Value::Null, Value::Int);
    }
    Ok(Event {
        event,
        at,
        feature: word("feature", Kind::Word),
        agent: word("agent", Kind::Word).unwrap_or_else(|| "unknown".into()),
        worktree: word("worktree", Kind::Name),
        fields,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn of(more: &str) -> Result<Event, Skipped> {
        event_of(format!("{{\"at\": \"2025-12-21T12:00:00Z\", {more}}}").as_bytes())
    }

    #[test]
    fn the_table_is_the_one_of_the_public_format() {
        let schema = crate::json::parse(include_str!("../../.agents/schemas/activity.json")).unwrap();
        let events = schema.get("events").unwrap();
        assert_eq!(events.dict().unwrap().len(), KNOWN.len());
        for (event, fields) in KNOWN {
            let said = events.get(event).unwrap().get("fields").unwrap().dict().unwrap();
            assert_eq!(said.len(), fields.len(), "{event}");
            assert!(fields.iter().map(|(name, _)| *name).eq(said.iter().map(|(name, _)| name.as_str())), "{event}");
        }
    }

    #[test]
    fn a_line_has_every_field_of_its_event_and_nothing_else() {
        let found =
            of(r#""v": 1, "event": "phase checked", "phase": 2, "phases": -1, "result": "x", "other": 1, "agent": "a b""#)
                .unwrap();
        assert_eq!((found.count("phase"), found.get("phases"), found.agent.as_str()), (Some(2), Some(&Value::Null), "unknown"));
        assert!(found.get("result") == Some(&Value::Null) && found.get("other").is_none());
    }

    #[test]
    fn a_line_that_is_not_known_says_why() {
        assert_eq!(of(r#""v": 1, "event": "other""#), Err(Skipped::Events));
        assert_eq!(of(r#""v": 2, "event": "other""#), Err(Skipped::Versions));
        assert_eq!(of(r#""v": true, "event": "spec started""#), Err(Skipped::Lines));
        assert_eq!(event_of(b"[]"), Err(Skipped::Lines));
        assert_eq!(event_of(br#"{"v": 1, "event": "spec started", "at": 5}"#), Err(Skipped::Lines));
    }
}
