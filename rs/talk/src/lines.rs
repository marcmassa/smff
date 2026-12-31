//! What was said in a talk, `lines.jsonl`: `{ n, at, kind, ... }`, one line for each thing, only for its owner.
//!
//! `kind`: person, agent, tool, result, question, answer, file or note. A line with `part` has a piece of what the agent is saying, and goes
//! when the turn ends, for all of it came later. When there is too much, the oldest lines go: `n` never goes back.
use std::fs::File;
use std::os::unix::fs::{FileExt, MetadataExt};
use std::path::Path;

use base::error::{Found, Trouble, wrong};
use base::json::{Json, Value, parse_bytes};
use base::text::cut;
use held::place::{Id, since_1970};
use held::record::{of, word};
use kernel::git_state::moment;
use kernel::look;

use crate::Talks;
use crate::channel::Fields;

/// Bytes of a talk, those that stay when it has more, and those of a line.
const MOST: usize = 5_000_000;
const STAY: usize = 4_000_000;
const LINE: usize = 1_000_000;
/// Characters of a text.
const LONG: usize = 100_000;
pub const FILE: &str = "lines.jsonl";

pub struct Lines<'a> {
    talks: &'a Talks,
    id: &'a Id,
    file: File,
    size: usize,
    next: i64,
    /// Whether there are pieces.
    parts: bool,
}

pub fn now() -> Found<Value> {
    Ok(word(moment(since_1970()?.as_secs().cast_signed())))
}

/// Cuts each long text, and says whether it did.
fn shorten(said: &mut Value) -> bool {
    match said {
        Value::Text(text) => {
            let size = cut(text, LONG).len();
            let long = size < text.len();
            text.truncate(size);
            long
        }
        Value::List(all) => all.iter_mut().fold(false, |long, one| shorten(one) | long),
        Value::Dict(all) => all.iter_mut().fold(false, |long, (_, one)| shorten(one) | long),
        _ => false,
    }
}

/// Whether all of it can be kept, and so be shown.
pub fn whole(said: &Value) -> bool {
    said.to_json().len() < LINE - 1000 && !shorten(&mut said.clone())
}

fn number(line: &[u8]) -> i64 {
    match parse_bytes(line).as_ref().map(|line| of(line, "n")) {
        Some(Value::Int(n)) => *n,
        _ => 0,
    }
}

/// What is kept in the folder of a talk after the number `last`, and whether there is more than what one answer gives.
pub fn after(place: &Path, last: i64) -> Found<(Vec<Value>, bool)> {
    let bytes = look::read(&place.join(FILE), 2 * MOST as u64)?.unwrap_or_default();
    // One that is being written has no end yet.
    let whole = bytes.split_inclusive(|byte| *byte == b'\n').rev().filter(|line| line.ends_with(b"\n"));
    let mut new: Vec<&[u8]> = whole.take_while(|line| number(line) > last).collect();
    new.reverse();
    let (count, mut left) = (new.len(), 2 * LINE);
    new.retain(|line| {
        left = left.saturating_sub(line.len());
        left > 0
    });
    Ok((new.iter().filter_map(|line| parse_bytes(line)).collect(), new.len() < count))
}

impl<'a> Lines<'a> {
    pub fn open(talks: &'a Talks, id: &'a Id) -> Found<Self> {
        let name = format!("{id}/{FILE}");
        let Some(file) = talks.lockable(&name, true)? else { return wrong(format!("{name} cannot be made")) };
        let mut lines = Self { talks, id, file, size: 0, next: 1, parts: false };
        let bytes = lines.bytes()?;
        // One that was cut in the middle goes.
        lines.size = bytes.iter().rposition(|byte| *byte == b'\n').map_or(0, |end| end + 1);
        lines.file.set_len(lines.size as u64)?;
        lines.next += bytes[..lines.size].split(|byte| *byte == b'\n').map(number).max().unwrap_or_default();
        Ok(lines)
    }

    fn bytes(&self) -> Found<Vec<u8>> {
        // What works in the folder can write here too, and nothing says how much.
        let mut bytes = vec![0; self.file.metadata()?.len().min(2 * MOST as u64) as usize];
        self.file.read_exact_at(&mut bytes, 0)?;
        Ok(bytes)
    }

    pub fn add(&mut self, kind: &str, fields: Fields) -> Found<()> {
        let mut said = Value::Dict(fields.into_iter().map(|(name, value)| (name.to_owned(), value)).collect());
        let mut long = shorten(&mut said);
        if said.to_json().len() > LINE {
            (said, long) = (Value::Dict(Vec::new()), true);
        }
        let Value::Dict(said) = said else { return wrong("a line has no fields") };
        self.parts |= said.iter().any(|(name, _)| name == "part");
        let mut line = vec![("n".into(), Value::Int(self.next)), ("at".into(), now()?), ("kind".into(), word(kind))];
        line.extend(said);
        line.extend(long.then(|| ("cut".into(), Value::Bool(true))));
        let line = format!("{}\n", Value::Dict(line).to_json());
        if self.size + line.len() > MOST {
            self.fold()?;
        }
        self.file.write_all_at(line.as_bytes(), self.size as u64)?;
        self.size += line.len();
        self.next += 1;
        Ok(())
    }

    /// The turn ended: the pieces go.
    pub fn over(&mut self) -> Found<()> {
        if self.parts { self.fold() } else { Ok(()) }
    }

    /// Leaves what is not a piece, and of that the newest.
    fn fold(&mut self) -> Found<()> {
        let bytes = self.bytes()?;
        let whole = |line: &&[u8]| parse_bytes(line).is_some_and(|line| line.get("part").is_none());
        let mut left = STAY;
        let newest = bytes.split_inclusive(|byte| *byte == b'\n').rev().filter(whole).take_while(|line| {
            let fits = line.len() <= left;
            left = left.saturating_sub(line.len());
            fits
        });
        let mut stay: Vec<&[u8]> = newest.collect();
        stay.reverse();
        self.talks.write(self.id, FILE, &stay.concat())?;
        self.again()
    }

    fn again(&mut self) -> Found<()> {
        let next = self.next;
        *self = Self::open(self.talks, self.id)?;
        self.next = next;
        Ok(())
    }

    /// What works in the folder can delete what is kept: then it begins again, and says so.
    pub fn look(&mut self) -> Found<()> {
        let (place, is) = (self.talks.at(self.id), |said: std::fs::Metadata| (said.dev(), said.ino()));
        if place.join(FILE).symlink_metadata().map(is).ok() == self.file.metadata().map(is).ok() {
            return Ok(());
        }
        let _ = std::fs::create_dir(&place);
        self.talks.write(self.id, FILE, b"").map_err(|error| Trouble::Other(format!("nothing can be kept: {error}")))?;
        self.again()?;
        self.add("note", vec![("text", word("what was kept of this talk was deleted by something else"))])
    }
}

#[cfg(test)]
#[path = "../tests/unit/lines.rs"]
mod tests;
