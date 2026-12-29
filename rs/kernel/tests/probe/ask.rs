//! The values of a question and of an answer.
use std::path::{Path, PathBuf};

use base::error::{Found, wrong};
use base::json::Value;
use base::text::{from_os, path};
use kernel::safe_fs::Name;

pub struct Ask(pub Value);

impl Ask {
    /// None when it is null or is not there.
    pub fn maybe(&self, name: &str) -> Option<&Value> {
        self.0.get(name).filter(|value| **value != Value::Null)
    }

    pub fn value(&self, name: &str) -> Found<&Value> {
        self.0.get(name).map_or_else(|| wrong(format!("the question has no {name}")), Ok)
    }

    pub fn maybe_text(&self, name: &str) -> Option<&str> {
        self.maybe(name).and_then(Value::text)
    }

    pub fn text(&self, name: &str) -> Found<&str> {
        self.maybe_text(name).map_or_else(|| wrong(format!("the question has no text {name}")), Ok)
    }

    pub fn path(&self, name: &str) -> Found<PathBuf> {
        self.text(name).map(path)
    }

    pub fn maybe_path(&self, name: &str) -> Option<PathBuf> {
        self.maybe_text(name).map(path)
    }

    pub fn root(&self) -> Found<PathBuf> {
        self.path("root")
    }

    /// The folder whose catalogue and versions are read: the project itself, unless the question says another.
    pub fn framework(&self) -> Found<PathBuf> {
        self.maybe_path("framework").map_or_else(|| self.root(), Ok)
    }

    pub fn name(&self) -> Found<Name> {
        Name::new(self.text("relative")?)
    }

    pub fn bytes(&self, name: &str) -> Found<Vec<u8>> {
        self.text(name)?.chars().map(|one| u8::try_from(one).or_else(|_| wrong("a byte is above 255"))).collect()
    }

    pub fn number(&self, name: &str) -> Found<i64> {
        if let Value::Int(number) = self.value(name)? { Ok(*number) } else { wrong(format!("{name} is not a whole number")) }
    }

    pub fn is_true(&self, name: &str) -> bool {
        self.maybe(name).is_some_and(Value::is_true)
    }

    pub fn list(&self, name: &str) -> Found<&[Value]> {
        self.value(name)?.list().map_or_else(|| wrong(format!("{name} is not a list")), Ok)
    }

    pub fn texts(&self, name: &str) -> Found<Vec<String>> {
        Ok(self.list(name)?.iter().filter_map(Value::text).map(str::to_string).collect())
    }

    /// The pairs of a dictionary; None when it is null or is not there.
    pub fn fields(&self, name: &str) -> Option<&[(String, Value)]> {
        self.maybe(name).and_then(Value::dict)
    }
}

pub trait Give {
    fn give(&self) -> Value;
}

pub fn bytes(said: &[u8]) -> Value {
    Value::Text(said.iter().map(|&byte| byte as char).collect())
}

pub fn dict<const N: usize>(items: [(&str, Value); N]) -> Value {
    Value::Dict(items.into_iter().map(|(name, value)| (name.to_string(), value)).collect())
}

impl Give for () {
    fn give(&self) -> Value {
        Value::Null
    }
}

impl Give for bool {
    fn give(&self) -> Value {
        Value::Bool(*self)
    }
}

macro_rules! whole {
    ($($kind:ty)*) => { $(impl Give for $kind {
        fn give(&self) -> Value {
            i64::try_from(*self).map_or_else(|_| Value::Big(self.to_string()), Value::Int)
        }
    })* };
}
whole!(i64 u64 usize);

impl Give for str {
    fn give(&self) -> Value {
        Value::Text(self.into())
    }
}

impl Give for String {
    fn give(&self) -> Value {
        self.as_str().give()
    }
}

impl Give for Path {
    fn give(&self) -> Value {
        from_os(self.as_os_str()).give()
    }
}

impl Give for PathBuf {
    fn give(&self) -> Value {
        self.as_path().give()
    }
}

impl Give for Value {
    fn give(&self) -> Value {
        self.clone()
    }
}

impl<T: Give + ?Sized> Give for &T {
    fn give(&self) -> Value {
        (**self).give()
    }
}

impl<T: Give> Give for Option<T> {
    fn give(&self) -> Value {
        self.as_ref().map_or(Value::Null, Give::give)
    }
}

impl<T: Give> Give for [T] {
    fn give(&self) -> Value {
        Value::List(self.iter().map(Give::give).collect())
    }
}

impl<T: Give> Give for Vec<T> {
    fn give(&self) -> Value {
        self.as_slice().give()
    }
}

impl<T: Give, const N: usize> Give for [T; N] {
    fn give(&self) -> Value {
        self.as_slice().give()
    }
}

impl<A: Give, B: Give> Give for (A, B) {
    fn give(&self) -> Value {
        Value::List(vec![self.0.give(), self.1.give()])
    }
}
