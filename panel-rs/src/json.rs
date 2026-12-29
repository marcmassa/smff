//! JSON as Python's `json` reads and writes it, so that a file that one panel takes, or refuses, is the same for the other.
//!
//! It takes what the standard of JSON leaves out and Python does not: `NaN`, halves of a character, whole numbers of any
//! length, UTF-16 and UTF-32. What is written has the spaces and the escapes of `json.dumps`.
#[path = "json_reader.rs"]
mod reader;
pub use reader::document;
use reader::read;

use crate::text::{PREFIX, literal, push_code, units};

/// How deep a list can be in others.
const DEEPEST: usize = 1000;
/// Digits of a whole number, as `int` of Python.
const DIGITS: usize = 4300;

#[derive(Clone, Debug, PartialEq)]
pub enum Value {
    Null,
    Bool(bool),
    Int(i64),
    /// A whole number that no `i64` holds, as it was written.
    Big(String),
    Float(f64),
    Text(String),
    List(Vec<Value>),
    Dict(Vec<(String, Value)>),
}

impl Value {
    /// What a name has in a dictionary; None for any other thing.
    pub fn get(&self, name: &str) -> Option<&Value> {
        self.dict()?.iter().find(|(key, _)| key == name).map(|(_, value)| value)
    }

    pub fn dict(&self) -> Option<&[(String, Value)]> {
        if let Value::Dict(items) = self { Some(items) } else { None }
    }

    pub fn list(&self) -> Option<&[Value]> {
        if let Value::List(items) = self { Some(items) } else { None }
    }

    pub fn text(&self) -> Option<&str> {
        if let Value::Text(said) = self { Some(said) } else { None }
    }

    /// Whether Python takes it as true.
    pub fn is_true(&self) -> bool {
        match self {
            Value::Null => false,
            Value::Bool(value) => *value,
            Value::Int(value) => *value != 0,
            Value::Big(_) => true,
            Value::Float(value) => *value != 0.0,
            Value::Text(value) => !value.is_empty(),
            Value::List(value) => !value.is_empty(),
            Value::Dict(value) => !value.is_empty(),
        }
    }
}

/// What a file has, or None when Python says that it is not JSON.
pub fn parse_bytes(said: &[u8]) -> Option<Value> {
    read(&decode(said)?)
}

pub fn parse(text: &str) -> Option<Value> {
    if !text.contains(PREFIX) {
        return read(text);
    }
    let mut encoded = String::new();
    literal(&mut encoded, text);
    read(&encoded)
}

/// The text of some bytes, by the encoding that `json.loads` sees in them.
fn decode(said: &[u8]) -> Option<String> {
    let units = |size: usize, big: bool, from: usize| -> Option<Vec<u32>> {
        let parts = said[from..].chunks(size);
        parts
            .map(|part| {
                (part.len() == size).then(|| {
                    part.iter()
                        .enumerate()
                        .fold(0, |all, (place, &byte)| all | u32::from(byte) << (8 * if big { size - 1 - place } else { place }))
                })
            })
            .collect()
    };
    match said {
        [0xff, 0xfe, 0, 0, ..] => wide(units(4, false, 4)?),
        [0, 0, 0xfe, 0xff, ..] => wide(units(4, true, 4)?),
        [0xff, 0xfe, ..] => paired(units(2, false, 2)?),
        [0xfe, 0xff, ..] => paired(units(2, true, 2)?),
        [0xef, 0xbb, 0xbf, rest @ ..] => eight(rest),
        [0, 0, _, _, ..] => wide(units(4, true, 0)?),
        [0, _, _, _, ..] | [0, _] => paired(units(2, true, 0)?),
        [_, 0, 0, 0, ..] => wide(units(4, false, 0)?),
        [_, 0, _, _, ..] | [_, 0] => paired(units(2, false, 0)?),
        _ => eight(said),
    }
}

fn wide(units: Vec<u32>) -> Option<String> {
    let mut out = String::new();
    for code in units {
        push_code(&mut out, code)?;
    }
    Some(out)
}

fn paired(units: Vec<u32>) -> Option<String> {
    let units = units.into_iter().map(|unit| unit as u16);
    let mut out = String::new();
    for c in char::decode_utf16(units) {
        push_code(&mut out, c.map(u32::from).unwrap_or_else(|lone| lone.unpaired_surrogate().into()))?;
    }
    Some(out)
}

/// UTF-8, where three bytes can also say a half.
fn eight(said: &[u8]) -> Option<String> {
    let (mut found, mut rest) = (String::with_capacity(said.len()), said);
    loop {
        match std::str::from_utf8(rest) {
            Ok(text) => {
                literal(&mut found, text);
                return Some(found);
            }
            Err(error) => {
                let (good, bad) = rest.split_at(error.valid_up_to());
                literal(&mut found, std::str::from_utf8(good).ok()?);
                let [0xed, second @ 0xa0..=0xbf, third @ 0x80..=0xbf, after @ ..] = bad else { return None };
                push_code(&mut found, 0xd000 | u32::from(second & 0x3f) << 6 | u32::from(third & 0x3f))?;
                rest = after;
            }
        }
    }
}

/// What can be written as JSON.
pub trait Json {
    fn write(&self, out: &mut String);

    fn to_json(&self) -> String {
        let mut out = String::new();
        self.write(&mut out);
        out
    }
}

/// Writes a dictionary, one name after another.
pub struct Object<'a> {
    out: &'a mut String,
    first: bool,
}

impl<'a> Object<'a> {
    pub fn new(out: &'a mut String) -> Self {
        out.push('{');
        Object { out, first: true }
    }

    pub fn put(&mut self, name: &str, value: &(impl Json + ?Sized)) -> &mut Self {
        if !std::mem::take(&mut self.first) {
            self.out.push_str(", ");
        }
        name.write(self.out);
        self.out.push_str(": ");
        value.write(self.out);
        self
    }

    pub fn end(self) {
        self.out.push('}');
    }
}

impl Json for str {
    fn write(&self, out: &mut String) {
        out.push('"');
        for (one, code) in units(self) {
            match escaped(one) {
                Some(said) => out.push_str(said),
                None if (' '..='~').contains(&one) => out.push(one),
                None if code != one as u32 => out.push_str(&format!("\\u{code:04x}")),
                None => one.encode_utf16(&mut [0; 2]).iter().for_each(|unit| out.push_str(&format!("\\u{unit:04x}"))),
            }
        }
        out.push('"');
    }
}

fn escaped(one: char) -> Option<&'static str> {
    Some(match one {
        '"' => "\\\"",
        '\\' => "\\\\",
        '\n' => "\\n",
        '\r' => "\\r",
        '\t' => "\\t",
        '\u{8}' => "\\b",
        '\u{c}' => "\\f",
        _ => return None,
    })
}

impl Json for String {
    fn write(&self, out: &mut String) {
        self.as_str().write(out);
    }
}

impl<T: Json + ?Sized> Json for &T {
    fn write(&self, out: &mut String) {
        (**self).write(out);
    }
}

impl Json for bool {
    fn write(&self, out: &mut String) {
        out.push_str(if *self { "true" } else { "false" });
    }
}

macro_rules! whole {
    ($($kind:ty)*) => { $(impl Json for $kind {
        fn write(&self, out: &mut String) {
            out.push_str(&self.to_string());
        }
    })* };
}
whole!(i64 u32 u64 usize);

/// `repr` of a float: the shortest digits that are it, with an exponent when it is very large or very small.
impl Json for f64 {
    fn write(&self, out: &mut String) {
        if !self.is_finite() {
            return out.push_str(if self.is_nan() {
                "NaN"
            } else if *self > 0.0 {
                "Infinity"
            } else {
                "-Infinity"
            });
        }
        let said = format!("{self:e}");
        let (digits, power) = said.split_once('e').unwrap_or((&said, "0"));
        let power: i32 = power.parse().unwrap_or(0);
        if (-4..16).contains(&power) {
            out.push_str(&format!("{self:?}"));
        } else {
            out.push_str(&format!("{digits}e{}{:02}", if power < 0 { '-' } else { '+' }, power.abs()));
        }
    }
}

impl<T: Json + ?Sized> Json for std::sync::Arc<T> {
    fn write(&self, out: &mut String) {
        (**self).write(out);
    }
}

impl<T: Json> Json for Option<T> {
    fn write(&self, out: &mut String) {
        match self {
            Some(value) => value.write(out),
            None => out.push_str("null"),
        }
    }
}

impl<T: Json> Json for [T] {
    fn write(&self, out: &mut String) {
        out.push('[');
        for (place, one) in self.iter().enumerate() {
            if place > 0 {
                out.push_str(", ");
            }
            one.write(out);
        }
        out.push(']');
    }
}

impl<T: Json> Json for Vec<T> {
    fn write(&self, out: &mut String) {
        self.as_slice().write(out);
    }
}

impl Json for Value {
    fn write(&self, out: &mut String) {
        match self {
            Value::Null => out.push_str("null"),
            Value::Bool(value) => value.write(out),
            Value::Int(value) => value.write(out),
            Value::Big(value) => out.push_str(value),
            Value::Float(value) => value.write(out),
            Value::Text(value) => value.write(out),
            Value::List(value) => value.write(out),
            Value::Dict(value) => {
                let mut object = Object::new(out);
                for (name, value) in value {
                    object.put(name, value);
                }
                object.end();
            }
        }
    }
}

/// `json.dumps(…, indent=2, ensure_ascii=False)`.
pub fn pretty(value: &Value, deep: usize, out: &mut String) {
    let line = |out: &mut String, deep: usize| {
        out.push('\n');
        out.push_str(&"  ".repeat(deep));
    };
    match value {
        Value::Text(said) => plain(said, out),
        Value::List(items) if !items.is_empty() => {
            out.push('[');
            for (place, one) in items.iter().enumerate() {
                out.push_str(if place > 0 { "," } else { "" });
                line(out, deep + 1);
                pretty(one, deep + 1, out);
            }
            line(out, deep);
            out.push(']');
        }
        Value::Dict(items) if !items.is_empty() => {
            out.push('{');
            for (place, (name, one)) in items.iter().enumerate() {
                out.push_str(if place > 0 { "," } else { "" });
                line(out, deep + 1);
                plain(name, out);
                out.push_str(": ");
                pretty(one, deep + 1, out);
            }
            line(out, deep);
            out.push('}');
        }
        _ => value.write(out),
    }
}

fn plain(said: &str, out: &mut String) {
    out.push('"');
    for one in said.chars() {
        match escaped(one) {
            Some(said) => out.push_str(said),
            None if one < ' ' => out.push_str(&format!("\\u{:04x}", one as u32)),
            None => out.push(one),
        }
    }
    out.push('"');
}

#[cfg(test)]
#[path = "json_tests.rs"]
mod tests;
