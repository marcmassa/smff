//! The record of an order or a talk, and short ways to read and write what is kept as JSON. Fields that this version does not know stay.
//!
//! What may write can write its own record. So what it says of permission, time and folder is never taken as it is:
//! those three are asked here (`permission`, `minutes`, `root`), and each one refuses what the person did not give.
use std::path::{Path, PathBuf};

use base::error::{Found, wrong};
use base::json::Value;
use base::text::{from_os, path};
use kernel::git_state;
use rustix::io::Errno;
use rustix::process::{Pid, test_kill_process};

use crate::copies::{ours, resolved, there};
use crate::left::Ended;
use crate::not;
use crate::place::random;
pub use crate::turn::May;

pub const MINUTES: f64 = 60.0;
pub const LONGEST: f64 = 1440.0;

#[derive(Debug, PartialEq)]
pub enum Root {
    Here(PathBuf),
    /// It is not there any more: its processes can be ended, and there is nothing to look at.
    Gone(PathBuf),
}

#[derive(Clone, Debug, PartialEq)]
pub struct Record(Value);

impl Record {
    /// Refuses one that lacks what is needed to end or to continue its order.
    pub fn new(said: Value) -> Found<Self> {
        let child = match said.get("child") {
            None | Some(Value::Null) => true,
            Some(child) => matches!(child.get("pid"), Some(Value::Int(2..))),
        };
        let text = |name| said.get(name).and_then(Value::text).is_some();
        if child && text("result") && text("folder") && matches!(said.get("pid"), Some(Value::Int(_))) {
            Ok(Self(said))
        } else {
            wrong("it is not a whole record")
        }
    }

    pub fn value(&self) -> &Value {
        &self.0
    }

    pub fn get(&self, name: &str) -> &Value {
        of(&self.0, name)
    }

    pub fn list(&self, name: &str) -> &[Value] {
        self.get(name).list().unwrap_or_default()
    }

    /// The record with other values; it is refused if it is not whole with them.
    pub fn with(self, more: impl IntoIterator<Item = (&'static str, Value)>) -> Found<Self> {
        let Value::Dict(mut fields) = self.0 else { return wrong("it is not a whole record") };
        for (name, value) in more {
            match fields.iter_mut().find(|(field, _)| field == name) {
                Some((_, was)) => *was = value,
                None => fields.push((name.into(), value)),
            }
        }
        Self::new(Value::Dict(fields))
    }

    /// With what the order added and moved; null when it is not known.
    pub fn ended(self, ended: Option<&Ended>) -> Found<Self> {
        let [added, moved] =
            ended.cloned().map_or([Value::Null, Value::Null], |ended| [ended.added, ended.moved].map(Value::List));
        self.with([("added", added), ("moved", moved)])
    }

    pub fn session(&self) -> Option<Session> {
        Session::new(self.get("session").text()?).ok()
    }

    pub fn running(&self) -> bool {
        self.get("result").text() == Some("running")
    }

    /// Whether the process of the record is there, the same one: a number alone can be of another.
    pub fn runs(&self) -> Found<bool> {
        let (Value::Int(pid), Some(since)) = (self.get("pid"), self.get("since").text().and_then(seconds)) else {
            return Ok(false);
        };
        let there = i32::try_from(*pid).ok().filter(|pid| *pid > 0).and_then(Pid::from_raw);
        // Asked before `ps`, which gives an error for a number that no process can have, and `--stop` would end nothing.
        if !self.running() || there.is_none_or(|pid| test_kill_process(pid) == Err(Errno::SRCH)) {
            return Ok(false);
        }
        let now = git_state::process_start(*pid)?.as_deref().and_then(seconds);
        Ok(now.is_some_and(|now| (now - since).abs() <= PLAY))
    }

    /// The permission of an order that continues this one. To write is only what the person says now.
    pub fn permission(&self, asked: Option<May>) -> Found<May> {
        match (asked, self.get("may").text()) {
            (Some(may), _) => Ok(may),
            (None, Some("read")) => Ok(May::Read),
            (None, Some("write")) => wrong(format!("{} could write: say --may=write too", self.id())),
            _ => wrong(format!("the record of {} does not say its permission", self.id())),
        }
    }

    /// Its limit of time, for one that continues it without another.
    pub fn minutes(&self) -> Found<f64> {
        let said = match self.get("minutes") {
            Value::Null => MINUTES,
            Value::Int(said) => *said as f64,
            Value::Float(said) => *said,
            _ => f64::NAN,
        };
        limit(said).or_else(|_| wrong(format!("the minutes of the record of {} are not above 0 and up to {LONGEST}", self.id())))
    }

    /// Its folder, only if it is a copy of this repository. Asked before anything is run, read or deleted there.
    pub fn root(&self, common: &Path) -> Found<Root> {
        let main = git_state::repository(common, Some(&resolved(common)))?;
        let said = self.get("folder").text().unwrap_or_default();
        let folder = resolved(&main.join(path(said)));
        match there(&folder)? {
            None => return Ok(Root::Gone(folder)),
            Some(found) if !found.is_dir() => return not(folder, "is not a folder"),
            _ => (),
        }
        if !ours(&folder, common)? {
            return not(folder, "is not of this repository");
        }
        git_state::require_repository(&folder)?;
        Ok(Root::Here(folder))
    }

    fn id(&self) -> String {
        base::text::clean(self.get("id").text().unwrap_or("this order"))
    }
}

pub fn limit(minutes: f64) -> Found<f64> {
    if minutes > 0.0 && minutes <= LONGEST { Ok(minutes) } else { wrong(format!("give minutes above 0 and up to {LONGEST}")) }
}

/// The name of a session, which has the form of one: so it is never taken as an option.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Session(String);

impl Session {
    pub fn new(said: &str) -> Found<Self> {
        let sizes = said.split('-').map(str::len).eq([8, 4, 4, 4, 12]);
        if sizes && said.bytes().all(|byte| byte == b'-' || byte.is_ascii_hexdigit()) {
            Ok(Self(said.into()))
        } else {
            wrong(format!("{} is not the name of a session", base::text::quoted(said)))
        }
    }

    pub fn fresh() -> Found<Self> {
        let number = u128::from_be_bytes(random()?) & !(0xf << 76 | 0x3 << 62) | 0x4 << 76 | 0x2 << 62; // version 4
        let hex = format!("{number:032x}");
        Self::new(&[&hex[..8], &hex[8..12], &hex[12..16], &hex[16..20], &hex[20..]].join("-"))
    }

    pub fn as_str(&self) -> &str {
        &self.0
    }
}

/// Seconds that two looks of `ps` at the same process can differ.
pub const PLAY: i64 = 2;

pub fn of<'a>(said: &'a Value, name: &str) -> &'a Value {
    said.get(name).unwrap_or(&Value::Null)
}

pub fn dict<const N: usize>(items: [(&str, Value); N]) -> Value {
    Value::Dict(items.map(|(name, value)| (name.into(), value)).into())
}

pub fn word(said: impl Into<String>) -> Value {
    Value::Text(said.into())
}

pub fn named(place: &Path) -> Value {
    word(from_os(place.as_os_str()))
}

pub fn number(said: &Value) -> Option<i32> {
    if let Value::Int(said) = said { i32::try_from(*said).ok() } else { None }
}

pub fn or_null(said: Option<impl Into<String>>) -> Value {
    said.map_or(Value::Null, word)
}

/// Moments are in the order of their texts, so it is looked for by halves. None for a day or an hour that there is not.
pub fn seconds(moment: &str) -> Option<i64> {
    let (mut from, mut to) = (-62_135_596_800_i64, 253_402_300_799); // the years 1 to 9999
    while from < to {
        let half = (from + to).div_euclid(2);
        if *git_state::moment(half) < *moment { from = half + 1 } else { to = half }
    }
    (git_state::moment(from) == moment).then_some(from)
}
