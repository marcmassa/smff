//! JSON as Python's `json` reads and writes it, so that a file that one panel takes, or refuses, is the same for the other.
//!
//! It takes what the standard of JSON leaves out and Python does not: `NaN`, halves of a character, whole numbers of any
//! length, UTF-16 and UTF-32. What is written has the spaces and the escapes of `json.dumps`.
use std::collections::HashMap;
use std::fmt::{self, Write};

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

fn read(text: &str) -> Option<Value> {
    let mut reader = Reader { said: text.as_bytes(), text, at: 0, deep: 0 };
    let found = reader.value()?;
    reader.space();
    (reader.at == text.len()).then_some(found)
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

struct Reader<'a> {
    said: &'a [u8],
    text: &'a str,
    at: usize,
    deep: usize,
}

impl Reader<'_> {
    fn space(&mut self) {
        while let Some(b' ' | b'\t' | b'\n' | b'\r') = self.said.get(self.at) {
            self.at += 1;
        }
    }

    fn takes(&mut self, word: &str) -> bool {
        let there = self.said[self.at..].starts_with(word.as_bytes());
        self.at += if there { word.len() } else { 0 };
        there
    }

    fn value(&mut self) -> Option<Value> {
        self.space();
        match self.said.get(self.at)? {
            b'"' => self.string().map(Value::Text),
            b'{' | b'[' => {
                self.deep += 1;
                if self.deep > DEEPEST {
                    return None;
                }
                let found = if self.said[self.at] == b'{' { self.dict() } else { self.list() };
                self.deep -= 1;
                found
            }
            _ => [
                ("null", Value::Null),
                ("true", Value::Bool(true)),
                ("false", Value::Bool(false)),
                ("NaN", Value::Float(f64::NAN)),
                ("Infinity", Value::Float(f64::INFINITY)),
                ("-Infinity", Value::Float(f64::NEG_INFINITY)),
            ]
            .into_iter()
            .find_map(|(word, value)| self.takes(word).then_some(value))
            .or_else(|| self.number()),
        }
    }

    fn list(&mut self) -> Option<Value> {
        self.at += 1;
        let mut found = Vec::new();
        self.space();
        if self.takes("]") {
            return Some(Value::List(found));
        }
        loop {
            found.push(self.value()?);
            self.space();
            if self.takes("]") {
                return Some(Value::List(found));
            }
            self.takes(",").then_some(())?;
        }
    }

    fn dict(&mut self) -> Option<Value> {
        self.at += 1;
        let mut found = Vec::new();
        self.space();
        if self.takes("}") {
            return Some(Value::Dict(found));
        }
        loop {
            self.space();
            (self.said.get(self.at) == Some(&b'"')).then_some(())?;
            let name = self.string()?;
            self.space();
            self.takes(":").then_some(())?;
            found.push((name, self.value()?));
            self.space();
            if self.takes("}") {
                return Some(Value::Dict(once(found)));
            }
            self.takes(",").then_some(())?;
        }
    }

    fn string(&mut self) -> Option<String> {
        self.at += 1;
        let mut found = String::new();
        loop {
            let begins = self.at;
            while !matches!(self.said.get(self.at)?, b'"' | b'\\' | 0..0x20) {
                self.at += 1;
            }
            found.push_str(&self.text[begins..self.at]);
            let end = self.said[self.at];
            self.at += 1;
            match end {
                b'"' => return Some(found),
                b'\\' => {
                    let one = *self.said.get(self.at)?;
                    self.at += 1;
                    found.push(match one {
                        b'"' | b'\\' | b'/' => one as char,
                        b'b' => '\u{8}',
                        b'f' => '\u{c}',
                        b'n' => '\n',
                        b'r' => '\r',
                        b't' => '\t',
                        b'u' => {
                            push_code(&mut found, self.unit()?)?;
                            continue;
                        }
                        _ => return None,
                    });
                }
                _ => return None,
            }
        }
    }

    fn four(&mut self) -> Option<u32> {
        let digits = self.said.get(self.at..self.at + 4)?;
        let found = digits.iter().try_fold(0, |all, &byte| Some(all << 4 | (byte as char).to_digit(16)?))?;
        self.at += 4;
        Some(found)
    }

    fn unit(&mut self) -> Option<u32> {
        let first = self.four()?;
        if !(0xd800..0xe000).contains(&first) {
            return Some(first);
        }
        let before = self.at;
        if first < 0xdc00 && self.takes("\\u") {
            if let Some(second @ 0xdc00..0xe000) = self.four() {
                return Some(0x10000 + ((first - 0xd800) << 10) + second - 0xdc00);
            }
            self.at = before;
        }
        Some(first)
    }

    fn digits(&mut self) -> usize {
        let begins = self.at;
        while self.said.get(self.at).is_some_and(u8::is_ascii_digit) {
            self.at += 1;
        }
        self.at - begins
    }

    fn number(&mut self) -> Option<Value> {
        let begins = self.at;
        self.takes("-");
        let zero = self.takes("0");
        let whole = if zero { 1 } else { self.digits() };
        if whole == 0 {
            return None;
        }
        let (mut end, mut float) = (self.at, false);
        if self.takes(".") && self.digits() > 0 {
            (end, float) = (self.at, true);
        }
        self.at = end;
        if (self.takes("e") || self.takes("E")) && {
            let _ = self.takes("+") || self.takes("-");
            self.digits() > 0
        } {
            (end, float) = (self.at, true);
        }
        self.at = end;
        let said = &self.text[begins..end];
        if float {
            return said.parse().ok().map(Value::Float);
        }
        match said.parse() {
            Ok(value) => Some(Value::Int(value)),
            Err(_) => (whole <= DIGITS).then(|| Value::Big(said.into())),
        }
    }
}

/// The names of a dictionary, each one once: in the place of the first, what the last says.
fn once(items: Vec<(String, Value)>) -> Vec<(String, Value)> {
    let mut places = HashMap::with_capacity(items.len());
    let mut found: Vec<(String, Value)> = Vec::with_capacity(items.len());
    for (name, value) in items {
        match places.get(&name) {
            Some(&place) => found[place] = (name, value),
            None => {
                places.insert(name.clone(), found.len());
                found.push((name, value));
            }
        }
    }
    found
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

/// Append one indented value. On failure leave the original buffer intact.
pub fn pretty(value: &Value, deep: usize, out: &mut String) -> crate::error::Found<()> {
    let start = out.len();
    let mut writer = Pretty { out, left: crate::files::LIST as usize };
    if render(value, deep, &mut writer).is_err() {
        out.truncate(start);
        return crate::error::wrong("pretty JSON exceeds 8 MB or depth 1000");
    }
    Ok(())
}

struct Pretty<'a> {
    out: &'a mut String,
    left: usize,
}

impl Write for Pretty<'_> {
    fn write_str(&mut self, text: &str) -> fmt::Result {
        self.left = self.left.checked_sub(text.len()).ok_or(fmt::Error)?;
        self.out.push_str(text);
        Ok(())
    }
}

fn render(value: &Value, deep: usize, out: &mut Pretty) -> fmt::Result {
    if deep > DEEPEST {
        return Err(fmt::Error);
    }
    let line = |out: &mut Pretty, level: usize| write!(out, "\n{:width$}", "", width = level * 2);
    match value {
        Value::Text(said) => plain(said, out),
        Value::Big(number) => out.write_str(number),
        Value::List(items) if !items.is_empty() => {
            out.write_char('[')?;
            for (place, one) in items.iter().enumerate() {
                if place > 0 {
                    out.write_char(',')?;
                }
                line(out, deep + 1)?;
                render(one, deep + 1, out)?;
            }
            line(out, deep)?;
            out.write_char(']')
        }
        Value::Dict(items) if !items.is_empty() => {
            out.write_char('{')?;
            for (place, (name, one)) in items.iter().enumerate() {
                if place > 0 {
                    out.write_char(',')?;
                }
                line(out, deep + 1)?;
                plain(name, out)?;
                out.write_str(": ")?;
                render(one, deep + 1, out)?;
            }
            line(out, deep)?;
            out.write_char('}')
        }
        _ => out.write_str(&value.to_json()),
    }
}

fn plain(said: &str, out: &mut Pretty) -> fmt::Result {
    out.write_char('"')?;
    for one in said.chars() {
        match escaped(one) {
            Some(said) => out.write_str(said)?,
            None if one < ' ' => write!(out, "\\u{:04x}", one as u32)?,
            None => out.write_char(one)?,
        }
    }
    out.write_char('"')
}

#[cfg(test)]
#[path = "../tests/unit/json.rs"]
mod tests;
