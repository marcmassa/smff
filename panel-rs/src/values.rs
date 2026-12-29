//! Makes JSON values from those of Rust.
use crate::events::Number;
use crate::json::Value;

macro_rules! whole {
    ($($kind:ty)*) => { $(impl From<$kind> for Value {
        fn from(said: $kind) -> Value {
            Value::Int(said as i64)
        }
    })* };
}
whole!(i64 usize u64);

impl From<bool> for Value {
    fn from(said: bool) -> Value {
        Value::Bool(said)
    }
}

impl From<&str> for Value {
    fn from(said: &str) -> Value {
        Value::Text(said.into())
    }
}

impl From<&String> for Value {
    fn from(said: &String) -> Value {
        Value::Text(said.clone())
    }
}

impl From<&std::sync::Arc<str>> for Value {
    fn from(said: &std::sync::Arc<str>) -> Value {
        Value::Text(said.to_string())
    }
}

impl From<Number> for Value {
    fn from(said: Number) -> Value {
        match said {
            Number::Whole(number) => Value::Int(number),
            Number::Part(number) => Value::Float(number),
        }
    }
}

impl<T: Into<Value>> From<Option<T>> for Value {
    fn from(said: Option<T>) -> Value {
        said.map_or(Value::Null, Into::into)
    }
}

impl<T: Into<Value>> From<Vec<T>> for Value {
    fn from(said: Vec<T>) -> Value {
        Value::List(said.into_iter().map(Into::into).collect())
    }
}

impl From<&[String]> for Value {
    fn from(said: &[String]) -> Value {
        Value::List(said.iter().map(Into::into).collect())
    }
}

/// `dict!("name" => value, ...)`.
macro_rules! dict {
    ($($name:expr => $value:expr),* $(,)?) => {
        $crate::json::Value::Dict(vec![$(($name.to_string(), $crate::json::Value::from($value))),*])
    };
}
pub(crate) use dict;
