//! The lines of an activity log: what is taken of each line, by the table of `kernel::events`. Its format is public
//! (`.agents/schemas/activity.json`, `docs/telemetry.md`): any program may have written it.
pub use kernel::events::{KNOWN, Kind};
pub use kernel::git_state::is_object_id as is_commit;

use crate::clock::moment;
use crate::json::{Json, Object, Value, parse_bytes};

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

    pub fn session_key(&self) -> Option<(&str, &str)> {
        Some((&self.agent, self.session()?))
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

impl crate::values::Said for Number {
    fn said(self) -> Value {
        match self {
            Number::Whole(number) => Value::Int(number),
            Number::Part(number) => Value::Float(number),
        }
    }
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
#[path = "../tests/unit/events.rs"]
mod tests;
