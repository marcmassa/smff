//! What Python says of a value or of a file that is broken. Messages of today have these words in them.
use std::fs::OpenOptions;
use std::io::{self, Read};
use std::os::unix::fs::OpenOptionsExt;
use std::path::Path;

use base::error::{Found, Trouble, words, wrong};
use base::files::LIST;
use base::json::{Json, Value, parse};
use base::text::{from_os, quoted};
use rustix::fs::OFlags;

/// Digits of a whole number that `int` takes.
const DIGITS: usize = 4300;
/// How deep `base::json` reads.
const DEEPEST: usize = 1000;

/// `repr` of what `json.loads` gave.
pub fn repr(value: &Value) -> String {
    let all = |items: Vec<String>| items.join(", ");
    match value {
        Value::Null => "None".into(),
        Value::Bool(true) => "True".into(),
        Value::Bool(false) => "False".into(),
        Value::Int(number) => number.to_string(),
        Value::Big(number) => number.clone(),
        Value::Float(number) if number.is_nan() => "nan".into(),
        Value::Float(number) if number.is_infinite() => if *number > 0.0 { "inf" } else { "-inf" }.into(),
        Value::Float(number) => number.to_json(),
        Value::Text(said) => quoted(said),
        Value::List(items) => format!("[{}]", all(items.iter().map(repr).collect())),
        Value::Dict(items) => {
            format!("{{{}}}", all(items.iter().map(|(name, value)| format!("{}: {}", quoted(name), repr(value))).collect()))
        }
    }
}

/// `str` of the same.
pub fn str_of(value: &Value) -> String {
    if let Value::Text(said) = value { said.clone() } else { repr(value) }
}

/// `str` of an `OSError` about a path. What is missing stays apart from the rest.
pub fn os_error(error: &io::Error, path: &Path) -> Trouble {
    let said = match error.raw_os_error() {
        Some(number) => format!("[Errno {number}] {}: {}", words(error), quoted(&from_os(path.as_os_str()))),
        None => words(error),
    };
    if error.kind() == io::ErrorKind::NotFound { Trouble::Missing(said) } else { Trouble::Other(said) }
}

/// `bytes.decode('utf-8')`.
pub fn utf8(said: Vec<u8>) -> Found<String> {
    let error = match String::from_utf8(said) {
        Ok(text) => return Ok(text),
        Err(error) => error,
    };
    let (from, size, said) = (error.utf8_error().valid_up_to(), error.utf8_error().error_len(), error.as_bytes());
    let end = size.map_or(said.len(), |size| from + size);
    let why = match (size, said[from]) {
        (None, _) => "unexpected end of data",
        (_, 0xc2..=0xf4) => "invalid continuation byte",
        _ => "invalid start byte",
    };
    wrong(if end - from == 1 {
        format!("'utf-8' codec can't decode byte 0x{:02x} in position {from}: {why}", said[from])
    } else {
        format!("'utf-8' codec can't decode bytes in position {from}-{}: {why}", end - 1)
    })
}

/// `Path.read_text(encoding='utf-8')`, which gives every end of a line as `\n`. It follows links, as there, but takes only a regular
/// file of at most `LIST` bytes: a project can bring a link to `/dev/zero`.
pub fn read_text(path: &Path) -> Found<String> {
    let failed = |error: io::Error| os_error(&error, path);
    let refused = |why: &str| Err(Trouble::Refused(format!("{} is {why}", quoted(&from_os(path.as_os_str())))));
    // A pipe is opened without waiting for who writes in it.
    let flags = (OFlags::NONBLOCK | OFlags::NOCTTY).bits() as i32;
    let file = OpenOptions::new().read(true).custom_flags(flags).open(path).map_err(failed)?;
    let kind = file.metadata().map_err(failed)?;
    // To read a folder gives the error of Python.
    if !kind.is_file() && !kind.is_dir() {
        return refused("not a regular file");
    }
    let mut said = Vec::new();
    file.take(LIST + 1).read_to_end(&mut said).map_err(failed)?;
    if said.len() as u64 > LIST {
        return refused(&format!("larger than {} MB", LIST / 1_000_000));
    }
    let said = utf8(said)?;
    Ok(if said.contains('\r') { said.replace("\r\n", "\n").replace('\r', "\n") } else { said })
}

/// Why `json.loads` refuses a text.
#[derive(Clone, Debug, PartialEq)]
pub enum Broken {
    /// `RecursionError`, which is no `ValueError`.
    Deep,
    /// `ValueError`, with its words in Python 3.13. Those before it say another thing of a comma before the end.
    Said(String),
}

/// `json.loads` of a text.
pub fn loads(text: &str) -> Result<Value, Broken> {
    parse(text).ok_or_else(|| {
        let said: Vec<char> = text.chars().collect();
        match (Scan { said: &said, at: 0, deep: 0 }).whole() {
            Err(Fault::Deep) => Broken::Deep,
            Err(Fault::Digits(size)) => Broken::Said(format!(
                "Exceeds the limit ({DIGITS} digits) for integer string conversion: value has {size} digits; \
                 use sys.set_int_max_str_digits() to increase the limit"
            )),
            Err(Fault::At(why, place)) => {
                let line = said[..place].iter().filter(|one| **one == '\n').count() + 1;
                let column = place - said[..place].iter().rposition(|one| *one == '\n').map_or(0, |end| end + 1) + 1;
                Broken::Said(format!("{why}: line {line} column {column} (char {place})"))
            }
            Ok(()) => Broken::Said("it is not valid JSON".into()),
        }
    })
}

enum Fault {
    Deep,
    Digits(usize),
    At(&'static str, usize),
}

/// The way of `json.scanner` to the first thing that is wrong.
struct Scan<'a> {
    said: &'a [char],
    at: usize,
    deep: usize,
}

impl Scan<'_> {
    fn here(&self) -> Option<char> {
        self.said.get(self.at).copied()
    }

    fn space(&mut self) {
        while matches!(self.here(), Some(' ' | '\t' | '\n' | '\r')) {
            self.at += 1;
        }
    }

    fn takes(&mut self, one: char) -> bool {
        let there = self.here() == Some(one);
        self.at += usize::from(there);
        there
    }

    fn whole(&mut self) -> Result<(), Fault> {
        if self.here() == Some('\u{feff}') {
            return Err(Fault::At("Unexpected UTF-8 BOM (decode using utf-8-sig)", 0));
        }
        self.space();
        self.value()?;
        self.space();
        if self.at < self.said.len() { Err(Fault::At("Extra data", self.at)) } else { Ok(()) }
    }

    fn value(&mut self) -> Result<(), Fault> {
        match self.here() {
            Some('"') => self.string(),
            Some(open @ ('{' | '[')) => {
                self.deep += 1;
                if self.deep > DEEPEST {
                    return Err(Fault::Deep);
                }
                self.many(open == '{')?;
                self.deep -= 1;
                Ok(())
            }
            _ => self.word(),
        }
    }

    fn many(&mut self, named: bool) -> Result<(), Fault> {
        let end = if named { '}' } else { ']' };
        self.at += 1;
        self.space();
        if self.takes(end) {
            return Ok(());
        }
        loop {
            if named {
                if self.here() != Some('"') {
                    return Err(Fault::At("Expecting property name enclosed in double quotes", self.at));
                }
                self.string()?;
                self.space();
                if !self.takes(':') {
                    return Err(Fault::At("Expecting ':' delimiter", self.at));
                }
                self.space();
            }
            self.value()?;
            self.space();
            if self.takes(end) {
                return Ok(());
            }
            let comma = self.at;
            if !self.takes(',') {
                return Err(Fault::At("Expecting ',' delimiter", comma));
            }
            self.space();
            if self.here() == Some(end) {
                let why = if named {
                    "Illegal trailing comma before end of object"
                } else {
                    "Illegal trailing comma before end of array"
                };
                return Err(Fault::At(why, comma));
            }
        }
    }

    fn string(&mut self) -> Result<(), Fault> {
        let begins = self.at;
        let open = Fault::At("Unterminated string starting at", begins);
        self.at += 1;
        loop {
            let Some(one) = self.here() else { return Err(open) };
            self.at += 1;
            match one {
                '"' => return Ok(()),
                '\0'..='\u{1f}' => return Err(Fault::At("Invalid control character at", self.at - 1)),
                '\\' => {
                    let slash = self.at - 1;
                    match self.here() {
                        None => return Err(open),
                        Some('u') => {
                            let digits = self.said.get(self.at + 1..self.at + 5).unwrap_or_default();
                            if digits.len() < 4 || !digits.iter().all(char::is_ascii_hexdigit) {
                                return Err(Fault::At("Invalid \\uXXXX escape", self.at));
                            }
                            self.at += 5;
                        }
                        Some('"' | '\\' | '/' | 'b' | 'f' | 'n' | 'r' | 't') => self.at += 1,
                        Some(_) => return Err(Fault::At("Invalid \\escape", slash)),
                    }
                }
                _ => {}
            }
        }
    }

    fn word(&mut self) -> Result<(), Fault> {
        for word in ["null", "true", "false", "NaN", "Infinity", "-Infinity"] {
            if self.said[self.at..].iter().copied().take(word.len()).eq(word.chars()) {
                self.at += word.len();
                return Ok(());
            }
        }
        let begins = self.at;
        self.takes('-');
        let size = if self.takes('0') { 1 } else { self.digits() };
        if size == 0 {
            return Err(Fault::At("Expecting value", begins));
        }
        let whole = self.at;
        if !(self.takes('.') && self.digits() > 0) {
            self.at = whole;
        }
        let part = self.at;
        if !((self.takes('e') || self.takes('E')) && {
            let _ = self.takes('+') || self.takes('-');
            self.digits() > 0
        }) {
            self.at = part;
        }
        if self.at == whole && size > DIGITS { Err(Fault::Digits(size)) } else { Ok(()) }
    }

    fn digits(&mut self) -> usize {
        let begins = self.at;
        while self.here().is_some_and(|one| one.is_ascii_digit()) {
            self.at += 1;
        }
        self.at - begins
    }
}

#[cfg(test)]
#[path = "../tests/unit/python.rs"]
mod tests;
