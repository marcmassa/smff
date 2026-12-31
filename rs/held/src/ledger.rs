//! The ledger of the approvals, `.approvals`: its form, which the Python reads and writes too, and its lock.
use std::collections::BTreeMap;
use std::time::Duration;

use base::digest::sha256;
use base::error::Found;
use base::json::{Json, Value};
use kernel::safe_fs::{self, Name};

use crate::place::Orders;
use crate::record::{of, or_null};

const LEDGER: &str = ".approvals";
const LOCK: &str = ".approvals.lock";
const WAIT: Duration = Duration::from_secs(30);
const BEFORE: [&str; 2] = ["pending", "spec_ready"];

/// Marks of approvals; None is that of a feature that was begun without one.
pub type Marks = Vec<Option<String>>;
pub type States = BTreeMap<String, State>;

#[derive(Clone, Debug, PartialEq)]
pub struct State {
    pub status: Option<String>,
    /// The mark of its approval in the list, and that of the record of its work.
    pub list: Option<String>,
    pub work: Option<String>,
    pub needs: bool,
}

impl State {
    pub fn begun(&self) -> bool {
        self.status.as_deref().is_none_or(|status| !BEFORE.contains(&status))
    }

    pub fn approved(&self) -> bool {
        self.list.is_some() || self.work.is_some()
    }

    /// The marks that it did not have and that are not of the person, and whether an order began it. To begin what is approved is what an
    /// order to build does; one that makes a feature begins none. `was`: None for a feature that was not there.
    pub fn news(&self, was: Option<&State>, new: bool, person: Option<&Vec<String>>) -> (Vec<String>, bool) {
        let had = |mark: &String| {
            was.is_some_and(|was| was.list.as_ref() == Some(mark) || was.work.as_ref() == Some(mark))
                || person.is_some_and(|person| person.contains(mark))
        };
        let marks = [&self.list, &self.work].into_iter().flatten().filter(|mark| !had(mark)).cloned().collect();
        // Nor does one that says now that it needs none.
        let needs = self.needs || was.is_some_and(|was| was.needs);
        let begun = self.begun() && was.is_none_or(|was| !was.begun()) && (new || needs && !self.approved());
        (marks, begun)
    }

    fn read(said: &Value) -> Option<Self> {
        let [status, list, work, Value::Bool(needs)] = said.list()? else { return None };
        Some(Self { status: mark(status)?, list: mark(list)?, work: mark(work)?, needs: *needs })
    }

    fn value(&self) -> Value {
        let texts = [&self.status, &self.list, &self.work].map(value);
        Value::List(texts.into_iter().chain([Value::Bool(self.needs)]).collect())
    }
}

/// The note of an order: for each folder, what there was, or None when that could not be read.
#[derive(Clone, Debug, PartialEq)]
pub struct Item {
    pub new: bool,
    pub folders: BTreeMap<String, Option<States>>,
}

#[derive(Debug, Default, PartialEq)]
pub struct Ledger {
    pub open: BTreeMap<String, Item>,
    pub left: BTreeMap<String, Marks>,
    pub person: BTreeMap<String, Vec<String>>,
    /// One of before could not be read, and it stays so: only `person` counts.
    pub lost: bool,
}

/// The mark of a whole approval: the digest of what `json.dumps(…, sort_keys=True)` writes.
pub fn digest(approval: &Value) -> String {
    let mut approval = approval.clone();
    sort(&mut approval);
    sha256(approval.to_json().as_bytes())[..24].into()
}

fn sort(value: &mut Value) {
    match value {
        Value::List(items) => items.iter_mut().for_each(sort),
        Value::Dict(items) => {
            items.sort_by(|(one, _), (other, _)| one.cmp(other));
            items.iter_mut().for_each(|(_, value)| sort(value));
        }
        _ => (),
    }
}

pub fn distinct<T: PartialEq>(all: &mut Vec<T>, more: impl IntoIterator<Item = T>) {
    for one in more {
        if !all.contains(&one) {
            all.push(one);
        }
    }
}

fn value(mark: &Option<String>) -> Value {
    or_null(mark.as_ref())
}

fn mark(said: &Value) -> Option<Option<String>> {
    match said {
        Value::Null => Some(None),
        Value::Text(said) => Some(Some(said.clone())),
        _ => None,
    }
}

fn each<T>(said: &Value, read: impl Fn(&Value) -> Option<T>) -> Option<BTreeMap<String, T>> {
    said.dict()?.iter().map(|(name, value)| Some((name.clone(), read(value)?))).collect()
}

fn dict<T>(items: &BTreeMap<String, T>, write: impl Fn(&T) -> Value) -> Value {
    Value::Dict(items.iter().map(|(name, item)| (name.clone(), write(item))).collect())
}

impl Ledger {
    /// One that cannot be read, or of another form, is lost, and nothing of it counts.
    pub fn read(orders: &Orders) -> Self {
        match orders.json(LEDGER) {
            Ok(None) => Self::default(),
            Ok(Some(said)) => Self::of(&said).unwrap_or(Self { lost: true, ..Self::default() }),
            Err(_) => Self { lost: true, ..Self::default() },
        }
    }

    fn of(said: &Value) -> Option<Self> {
        let folder = |said: &Value| if *said == Value::Null { Some(None) } else { each(said, State::read).map(Some) };
        let item = |said: &Value| {
            let Value::Bool(new) = said.get("new")? else { return None };
            Some(Item { new: *new, folders: each(said.get("folders")?, folder)? })
        };
        let marks = |said: &Value| said.list()?.iter().map(mark).collect::<Option<Marks>>();
        let given = |said: &Value| marks(said)?.into_iter().collect::<Option<Vec<String>>>();
        Some(Self {
            open: each(said.get("open")?, item)?,
            left: each(said.get("left")?, marks)?,
            person: each(said.get("person")?, given)?,
            lost: of(said, "lost").is_true(),
        })
    }

    fn value(&self) -> Value {
        let folder = |states: &Option<States>| states.as_ref().map_or(Value::Null, |states| dict(states, State::value));
        let item = |item: &Item| {
            Value::Dict(vec![("new".into(), Value::Bool(item.new)), ("folders".into(), dict(&item.folders, folder))])
        };
        let marks = |marks: &Marks| Value::List(marks.iter().map(value).collect());
        let given = |marks: &Vec<String>| Value::List(marks.iter().cloned().map(Value::Text).collect());
        Value::Dict(vec![
            ("open".into(), dict(&self.open, item)),
            ("left".into(), dict(&self.left, marks)),
            ("person".into(), dict(&self.person, given)),
            ("lost".into(), Value::Bool(self.lost)),
        ])
    }
}

/// What `work` gives, once what it did to the ledger is written. With an error, the ledger is as it was.
pub fn change<T>(orders: &Orders, work: impl FnOnce(&mut Ledger) -> Found<T>) -> Found<T> {
    orders.lockable(LOCK, true)?; // only of its owner
    safe_fs::locked(&orders.folder(), &Name::new(LOCK)?, WAIT, || {
        let mut ledger = Ledger::read(orders);
        let found = work(&mut ledger)?;
        ledger.open.retain(|_, item| !item.folders.is_empty());
        orders.put(LEDGER, ledger.value().to_json().as_bytes())?;
        Ok(found)
    })
}
