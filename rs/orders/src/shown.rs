//! What the panel showed before a person agreed. It comes before the text, in a line of JSON, and what starts must be the same:
//! `folder` [path, device, inode]; `program` [path, real path, [device, inode, size, time of its content, time of its file]], in
//! nanoseconds; `brief`, its digest, for a new feature; `order` and `prior`, the digest of its record, for one that is continued;
//! `prompt` [length, digest], of all that the CLI gets. To stop: `folder`, `stop` [common folder, device, inode] and `directory`
//! [device, inode], that of the order.
use std::cell::RefCell;
use std::os::unix::fs::MetadataExt;
use std::path::Path;

use base::digest::sha256;
use base::error::{Found, wrong};
use base::json::{Json, Value, parse_bytes};

use crate::not;
use crate::place::{Id, Orders};
use crate::program::Checked;
use crate::record::{Record, named, word};

pub enum Shown {
    /// As in a terminal.
    Nothing,
    Was(Value),
    /// What the panel is going to show.
    Is(RefCell<Vec<(String, Value)>>),
}

fn number(said: i128) -> Value {
    i64::try_from(said).map_or_else(|_| Value::Big(said.to_string()), Value::Int)
}

fn folder(place: &Path) -> Found<[Value; 2]> {
    let said = place.symlink_metadata()?;
    if said.is_dir() { Ok([number(said.dev().into()), number(said.ino().into())]) } else { not(place, "is not a folder") }
}

fn known(place: &Path) -> Found<Value> {
    let [device, inode] = folder(place)?;
    Ok(Value::List(vec![named(place), device, inode]))
}

impl Shown {
    /// What the first line says, and the rest.
    pub fn read(mut said: Vec<u8>) -> Found<(Self, Vec<u8>)> {
        let end = said.iter().position(|byte| *byte == b'\n').map_or(0, |end| end + 1);
        let rest = said.split_off(end);
        match parse_bytes(&said).filter(|said| said.dict().is_some()) {
            Some(said) => Ok((Self::Was(said), rest)),
            None => wrong("what was shown did not come before the text"),
        }
    }

    fn check(&self, name: &str, is: impl FnOnce() -> Found<Value>) -> Found<()> {
        match self {
            Self::Nothing => (),
            Self::Is(all) => all.borrow_mut().push((name.into(), is()?)),
            Self::Was(said) if said.get(name) == Some(&is()?) => (),
            Self::Was(_) => return wrong(format!("this is not what was shown: {name} is another. Look at it again")),
        }
        Ok(())
    }

    pub fn folder(&self, root: &Path) -> Found<()> {
        self.check("folder", || known(root))
    }

    pub fn program(&self, checked: &Checked) -> Found<()> {
        self.check("program", || {
            let print = &checked.print;
            Ok(Value::List(vec![named(checked.path()), named(&print.real), Value::List(print.is.map(number).into())]))
        })
    }

    pub fn brief(&self, said: &str) -> Found<()> {
        self.check("brief", || Ok(word(sha256(said.as_bytes()))))
    }

    pub fn prior(&self, id: &Id, record: &Record) -> Found<()> {
        self.check("order", || Ok(word(id.as_str())))?;
        self.check("prior", || Ok(word(sha256(record.value().to_json().as_bytes()))))
    }

    pub fn prompt(&self, given: &[u8]) -> Found<()> {
        self.check("prompt", || Ok(Value::List(vec![number(given.len() as i128), word(sha256(given))])))
    }

    pub fn stop(&self, orders: &Orders, id: &Id) -> Found<()> {
        self.check("stop", || known(orders.common()))?;
        self.check("directory", || folder(&orders.at(id)).map(|is| Value::List(is.into())))
    }
}
