//! The values of the answers, by their name.
use std::fs::Metadata;
use std::os::unix::fs::MetadataExt;

use base::json::Value;
use base::text::path;

pub(crate) fn dict<const N: usize>(items: [(&str, Value); N]) -> Value {
    Value::Dict(items.into_iter().map(|(name, value)| (name.into(), value)).collect())
}

pub(crate) fn text(said: impl Into<String>) -> Value {
    Value::Text(said.into())
}

pub(crate) fn maybe(said: Option<impl Into<String>>) -> Value {
    said.map_or(Value::Null, text)
}

pub(crate) fn count(number: usize) -> Value {
    whole(number as u64)
}

/// The number of a disk or of a file can be larger than any that `Int` holds.
pub(crate) fn whole(number: u64) -> Value {
    i64::try_from(number).map_or_else(|_| Value::Big(number.to_string()), Value::Int)
}

pub(crate) fn said<'a>(of: &'a Value, name: &str) -> Option<&'a str> {
    of.get(name).and_then(Value::text)
}

pub(crate) fn rows<'a>(of: &'a Value, name: &str) -> &'a [Value] {
    of.get(name).and_then(Value::list).unwrap_or_default()
}

/// Which folder it is, whatever its name: its disk and its number.
pub(crate) type Which = (u64, u64);

pub(crate) fn which_of(info: &Metadata) -> Which {
    (info.dev(), info.ino())
}

pub(crate) fn which(name: &str) -> std::io::Result<Which> {
    path(name).metadata().map(|info| which_of(&info))
}
