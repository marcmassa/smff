//! Makes JSON values from those of Rust, and reads JSON with the words of Python for what is wrong.
use std::sync::Arc;

use kernel::python::{Broken, loads, utf8};

use crate::json::Value;

/// `json.loads(data.decode('utf-8'))`, or its words.
pub fn document(data: &[u8]) -> Result<Value, String> {
    let text = utf8(data.to_vec()).map_err(|why| why.to_string())?;
    loads(&text).map_err(|why| if let Broken::Said(why) = why { why } else { "it is not valid JSON".into() })
}

pub fn text<'a>(of: &'a Value, name: &str) -> Option<&'a str> {
    of.get(name)?.text()
}

/// Puts a field in the place of the one with its name, or at the end.
pub fn set(row: &mut Value, name: &str, value: Value) {
    if let Value::Dict(fields) = row {
        match fields.iter_mut().find(|(field, _)| field == name) {
            Some((_, was)) => *was = value,
            None => fields.push((name.into(), value)),
        }
    }
}

/// What can be a value of JSON.
pub trait Said {
    fn said(self) -> Value;
}

macro_rules! said {
    ($($kind:ty: $one:ident => $value:expr),* $(,)?) => { $(impl Said for $kind {
        fn said(self) -> Value {
            let $one = self;
            $value
        }
    })* };
}
said!(
    Value: one => one,
    i64: one => Value::Int(one),
    usize: one => Value::Int(one as i64),
    u64: one => Value::Int(one as i64),
    bool: one => Value::Bool(one),
    String: one => Value::Text(one),
    &str: one => Value::Text(one.into()),
    &String: one => Value::Text(one.clone()),
    &Arc<str>: one => Value::Text(one.to_string()),
    &[String]: one => Value::List(one.iter().map(Said::said).collect()),
);

impl<T: Said> Said for Option<T> {
    fn said(self) -> Value {
        self.map_or(Value::Null, Said::said)
    }
}

impl<T: Said> Said for Vec<T> {
    fn said(self) -> Value {
        Value::List(self.into_iter().map(Said::said).collect())
    }
}

/// `dict!("name" => value, ...)`.
#[macro_export]
macro_rules! dict {
    ($($name:expr => $value:expr),* $(,)?) => {
        $crate::json::Value::Dict(vec![$(($name.to_string(), $crate::values::Said::said($value))),*])
    };
}
pub use crate::dict;
