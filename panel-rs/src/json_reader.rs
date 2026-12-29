//! Shared grammar. Panel files usually suppress parser details. The list,
//! catalogue and inventory instead report the position in Unicode characters.
use super::{DEEPEST, DIGITS, PREFIX, Value, literal, push_code, units};
use std::collections::HashMap;

fn bad_encoding(data: &[u8], error: std::str::Utf8Error) -> String {
    let at = error.valid_up_to();
    let first = data[at];
    let length = error.error_len().unwrap_or(data.len() - at);
    let bytes = if length == 1 {
        format!("byte 0x{first:02x} in position {at}")
    } else {
        format!("bytes in position {at}-{}", at + length - 1)
    };
    let reason = if error.error_len().is_none() {
        "unexpected end of data"
    } else if (0xc2..=0xf4).contains(&first) {
        "invalid continuation byte"
    } else {
        "invalid start byte"
    };
    format!("'utf-8' codec can't decode {bytes}: {reason}")
}

/// The strict UTF-8 path, corresponding to json.loads(data.decode('utf-8')).
pub fn document(data: &[u8]) -> Result<Value, String> {
    let text = std::str::from_utf8(data).map_err(|why| bad_encoding(data, why))?;
    let mut encoded = String::new();
    let text = if text.contains(PREFIX) {
        literal(&mut encoded, text);
        &encoded
    } else {
        text
    };
    let mut reader = Reader::new(text);
    reader.whole().ok_or_else(|| reader.message())
}

pub(super) fn read(text: &str) -> Option<Value> {
    Reader::new(text).whole()
}

struct Reader<'a> {
    said: &'a [u8],
    text: &'a str,
    at: usize,
    deep: usize,
    problem: Option<(&'static str, usize)>,
}

impl<'a> Reader<'a> {
    fn new(text: &'a str) -> Self {
        Self { said: text.as_bytes(), text, at: 0, deep: 0, problem: None }
    }

    fn whole(&mut self) -> Option<Value> {
        let found = self.value()?;
        self.space();
        if self.at != self.text.len() {
            return self.fail("Extra data", self.at);
        }
        Some(found)
    }

    fn fail<T>(&mut self, reason: &'static str, at: usize) -> Option<T> {
        self.problem = Some((reason, at));
        None
    }

    fn message(&self) -> String {
        if let Some(("depth", _)) = self.problem {
            return "it is not valid JSON".into();
        }
        let (why, at) = self.problem.unwrap_or(("Expecting value", self.at));
        if why == "digits" {
            return format!(
                "Exceeds the limit ({DIGITS} digits) for integer string conversion: value has {at} digits; use sys.set_int_max_str_digits() to increase the limit"
            );
        }
        let why = if self.text.starts_with('\u{feff}') { "Unexpected UTF-8 BOM (decode using utf-8-sig)" } else { why };
        let before = &self.text[..at];
        let line = before.bytes().filter(|&b| b == b'\n').count() + 1;
        let column = units(before.rsplit('\n').next().unwrap_or_default()).count() + 1;
        format!("{why}: line {line} column {column} (char {})", units(before).count())
    }

    fn comma(&mut self, closing: u8, trailing: &'static str) -> Option<()> {
        let at = self.at;
        if !self.takes(",") {
            return self.fail("Expecting ',' delimiter", at);
        }
        self.space();
        if self.said.get(self.at) == Some(&closing) {
            return self.fail(trailing, at);
        }
        Some(())
    }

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
                    return self.fail("depth", self.at);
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
            self.comma(b']', "Illegal trailing comma before end of array")?;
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
            if self.said.get(self.at) != Some(&b'"') {
                return self.fail("Expecting property name enclosed in double quotes", self.at);
            }
            let name = self.string()?;
            self.space();
            if !self.takes(":") {
                return self.fail("Expecting ':' delimiter", self.at);
            }
            found.push((name, self.value()?));
            self.space();
            if self.takes("}") {
                return Some(Value::Dict(once(found)));
            }
            self.comma(b'}', "Illegal trailing comma before end of object")?;
        }
    }

    fn string(&mut self) -> Option<String> {
        let start = self.at;
        self.at += 1;
        let mut found = String::new();
        loop {
            let begins = self.at;
            loop {
                match self.said.get(self.at) {
                    None => return self.fail("Unterminated string starting at", start),
                    Some(b'"' | b'\\' | 0..0x20) => break,
                    _ => self.at += 1,
                }
            }
            found.push_str(&self.text[begins..self.at]);
            let end = self.said[self.at];
            self.at += 1;
            match end {
                b'"' => return Some(found),
                b'\\' => {
                    let Some(&one) = self.said.get(self.at) else {
                        return self.fail("Unterminated string starting at", start);
                    };
                    self.at += 1;
                    found.push(match one {
                        b'"' | b'\\' | b'/' => one as char,
                        b'b' => '\u{8}',
                        b'f' => '\u{c}',
                        b'n' => '\n',
                        b'r' => '\r',
                        b't' => '\t',
                        b'u' => {
                            let at = self.at - 1;
                            let Some(code) = self.unit() else { return self.fail(r"Invalid \uXXXX escape", at) };
                            push_code(&mut found, code)?;
                            continue;
                        }
                        _ => return self.fail(r"Invalid \escape", self.at - 2),
                    });
                }
                _ => return self.fail("Invalid control character at", self.at - 1),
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
            return self.fail("Expecting value", begins);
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
            Err(_) if whole > DIGITS => self.fail("digits", whole),
            Err(_) => Some(Value::Big(said.into())),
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
