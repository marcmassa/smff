//! Only for the tests (`--features probe`): what the panel works with, read back from the JSON that the Python panel writes, so
//! that the tests of that one compare the answers of both.
use std::collections::HashMap;
use std::sync::Arc;

use crate::events::{Event, KNOWN, Number};
use crate::json::{Json, Object, Value};
use crate::raw::Raw;

pub trait FromJson: Sized {
    fn from_json(value: &Value) -> Result<Self, String>;
}

pub fn field<T: FromJson>(value: &Value, name: &str) -> Result<T, String> {
    T::from_json(value.get(name).unwrap_or(&Value::Null)).map_err(|why| format!("{name}: {why}"))
}

fn is_not<T>(what: &str, value: &Value) -> Result<T, String> {
    Err(format!("it is not {what}: {value:?}"))
}

impl FromJson for Value {
    fn from_json(value: &Value) -> Result<Self, String> {
        Ok(value.clone())
    }
}

impl FromJson for String {
    fn from_json(value: &Value) -> Result<Self, String> {
        value.text().map_or_else(|| is_not("text", value), |text| Ok(text.into()))
    }
}

impl FromJson for Arc<str> {
    fn from_json(value: &Value) -> Result<Self, String> {
        String::from_json(value).map(Into::into)
    }
}

impl FromJson for bool {
    fn from_json(value: &Value) -> Result<Self, String> {
        if let Value::Bool(said) = value { Ok(*said) } else { is_not("true or false", value) }
    }
}

macro_rules! whole {
    ($($kind:ty)*) => { $(impl FromJson for $kind {
        fn from_json(value: &Value) -> Result<Self, String> {
            if let Value::Int(number) = value { Ok(*number as $kind) } else { is_not("a whole number", value) }
        }
    })* };
}
whole!(i64 u64 usize);

impl FromJson for Number {
    fn from_json(value: &Value) -> Result<Self, String> {
        match value {
            Value::Int(number) => Ok(Number::Whole(*number)),
            Value::Float(number) => Ok(Number::Part(*number)),
            _ => is_not("a number", value),
        }
    }
}

impl<T: FromJson> FromJson for Option<T> {
    fn from_json(value: &Value) -> Result<Self, String> {
        if *value == Value::Null { Ok(None) } else { T::from_json(value).map(Some) }
    }
}

impl<T: FromJson> FromJson for Vec<T> {
    fn from_json(value: &Value) -> Result<Self, String> {
        value.list().map_or_else(|| is_not("a list", value), |items| items.iter().map(T::from_json).collect())
    }
}

impl<T: FromJson> FromJson for Arc<T> {
    fn from_json(value: &Value) -> Result<Self, String> {
        T::from_json(value).map(Arc::new)
    }
}

impl<T: FromJson> FromJson for HashMap<Arc<str>, T> {
    fn from_json(value: &Value) -> Result<Self, String> {
        let items = value.dict().unwrap_or_default().iter();
        items.map(|(name, value)| Ok((name.as_str().into(), T::from_json(value)?))).collect()
    }
}

impl FromJson for Event {
    fn from_json(value: &Value) -> Result<Self, String> {
        let name: String = field(value, "event")?;
        let Some((event, kinds)) = KNOWN.iter().find(|(known, _)| *known == name) else { return Err(format!("event {name}")) };
        let fields = kinds.iter().map(|(name, _)| (*name, value.get(name).cloned().unwrap_or(Value::Null))).collect();
        let agent: Option<String> = field(value, "agent")?;
        let (at, feature, worktree) = (field(value, "at")?, field(value, "feature")?, field(value, "worktree")?);
        Ok(Event { event, at, feature, agent: agent.unwrap_or_else(|| "unknown".into()), worktree, fields })
    }
}

impl FromJson for Raw {
    fn from_json(value: &Value) -> Result<Self, String> {
        Ok(Raw {
            root: field::<Option<String>>(value, "root")?.unwrap_or_default(),
            name: field::<Option<String>>(value, "name")?.unwrap_or_default(),
            at: field::<Option<i64>>(value, "at")?.unwrap_or(0),
            git: field(value, "git")?,
            main: field(value, "main")?,
            cut: field::<Option<bool>>(value, "cut")?.unwrap_or(false),
            worktrees: field(value, "worktrees")?,
            features: field(value, "features")?,
            specs: field(value, "specs")?,
            commits: field(value, "commits")?,
            branches: field(value, "branches")?,
            merges: field(value, "merges")?,
            sides: field(value, "sides")?,
            verifications: field(value, "verifications")?,
            events: field(value, "events")?,
            tests: field(value, "tests")?,
            skipped: field(value, "skipped").unwrap_or(None),
            log: field(value, "log")?,
            clis: field(value, "clis")?,
            problems: field(value, "problems")?,
            retry: field::<Option<bool>>(value, "retry")?.unwrap_or(false),
        })
    }
}

impl Json for Raw {
    fn write(&self, out: &mut String) {
        let mut sides: Vec<_> = self.sides.iter().map(|(name, side)| (name.to_string(), Value::Text(side.to_string()))).collect();
        sides.sort_by(|one, other| one.0.cmp(&other.0));
        let mut object = Object::new(out);
        object.put("root", &self.root);
        object.put("name", &self.name);
        object.put("at", &self.at);
        object.put("git", &self.git);
        object.put("main", &self.main);
        object.put("cut", &self.cut);
        object.put("worktrees", &self.worktrees);
        object.put("features", &self.features);
        object.put("specs", &self.specs);
        object.put("commits", &self.commits);
        object.put("branches", &self.branches);
        object.put("merges", &self.merges);
        object.put("sides", &Value::Dict(sides));
        object.put("verifications", &self.verifications);
        object.put("events", &self.events);
        object.put("tests", &self.tests);
        object.put("skipped", &self.skips());
        object.put("log", &self.log);
        object.put("clis", &self.clis);
        object.put("problems", &self.problems);
        object.put("retry", &self.retry);
        object.end();
    }
}
