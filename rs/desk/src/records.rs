//! What is asked of the orders of a repository before a button, in a process apart whose `PATH` is out of every project: `ps` and Git
//! come from it.
use orders::end::ENDS;
use orders::left::{Left, left};
use orders::place::{Id, Orders};
use orders::record::{Record, Root};
use orders::stop::followed;

use crate::files::{LIST, join, load, real};
use crate::json::{Json, Value, parse_bytes};
use crate::text::{from_os, path};
use crate::trouble::{Found, Trouble, wrong};
use crate::values::{dict, text};

/// The feature of a list with this id, that is one alone and can name a file.
pub fn entry<'a>(list: &'a Value, id: Option<&str>) -> Found<&'a Value> {
    let Some(items) = list.get("features").and_then(Value::list).filter(|v| v.iter().all(|i| i.dict().is_some())) else {
        return wrong("feature_list.json must be an object with a features array of objects");
    };
    let mut matching = items.iter().filter(|item| text(item, "id") == id);
    let Some(item) = matching.next().filter(|_| matching.next().is_none()) else {
        return wrong(format!("feature not found or duplicated: {}", id.unwrap_or("None")));
    };
    for key in ["id", "name"] {
        if !text(item, key).is_some_and(|s| {
            s.as_bytes().first().is_some_and(u8::is_ascii_alphanumeric)
                && s.bytes().all(|b| b.is_ascii_alphanumeric() || b"._-".contains(&b))
        }) {
            return wrong(format!("feature {key} is not a safe identifier"));
        }
    }
    Ok(item)
}

pub fn list(folder: &str) -> Found<Value> {
    load(&join(folder, "feature_list.json"), &[real(folder)])
}

/// How it is, and whether something of it may still run. One that cannot be looked at may. An order can write its record: while
/// somebody follows it, it has not ended.
pub(crate) fn state(orders: &Orders, id: &Id, record: Result<&Record, &Trouble>) -> Found<(&'static str, bool)> {
    if followed(orders, id, record).map_or(true, |who| who.is_some()) {
        return Ok(("running", false));
    }
    // It can have ended after its record was read.
    let now = orders.record(id);
    let (record, is_held) = (now.as_ref().or(record).map_err(Clone::clone)?, orders.held(id.as_str()).unwrap_or(true));
    let end = ENDS.into_iter().find(|end| record.get("result").text() == Some(end));
    Ok((end.unwrap_or("cut"), is_held || end.is_some() && is_left(record)))
}

fn is_left(record: &Record) -> bool {
    record.get("why").text() == Some("left")
}

/// Whether an order works in a folder. An error when it cannot be known.
fn is_taken(orders: &Orders, folder: &str) -> Found<bool> {
    if orders.holder(&path(folder))?.is_some() {
        return Ok(true);
    }
    for (id, record) in orders.list()? {
        let file = orders.folder().join(id.as_str()).join("order.json");
        if file.symlink_metadata().is_ok_and(|said| said.len() > LIST) {
            return wrong(format!("{} is too large", id.as_str()));
        }
        // The page leaves out one that is broken, and `order` still finds its folder taken.
        let Ok(record) = record else { continue };
        if !record.running() && !is_left(&record) {
            continue; // nothing of it has the turn of the folder
        }
        let (state, is_left) = state(orders, &id, Ok(&record))?;
        if (state == "running" || is_left) && matches!(record.root(orders.common())?, Root::Here(root) if root == path(folder)) {
            return Ok(true);
        }
    }
    Ok(false)
}

/// `state` of an order, and its `folder` or null; whether a folder is `taken`; `left`, whether each feature that comes by its input
/// waits for the person; the `brief` of a folder; or the `rows` that the page shows, or all of one.
fn answer(what: &str, place: &str, more: &str, running: Option<&str>) -> Found<Value> {
    if what == "brief" {
        return briefs::brief(place, running).map(Value::Text);
    }
    if what == "rows" {
        return crate::rows::tell(place, more);
    }
    if what == "left" {
        let mut said = Vec::new();
        std::io::Read::read_to_end(&mut std::io::stdin(), &mut said)?;
        // Those of a folder come together, and its list is long.
        let (mut found, mut last) = (Vec::new(), (String::new(), Value::Null));
        for pair in parse_bytes(&said).as_ref().and_then(Value::list).unwrap_or_default() {
            let [Value::Text(folder), Value::Text(id)] = pair.list().unwrap_or_default() else {
                return wrong("it is not a feature");
            };
            if last.0 != *folder {
                last = (folder.clone(), list(folder)?);
            }
            let left = left(&path(place), &path(folder), entry(&last.1, Some(id))?)?;
            found.push(Value::Bool(left == Some(Left::Moved)));
        }
        return Ok(Value::List(found));
    }
    let orders = Orders::of(&path(place))?;
    if what == "taken" {
        return orders.map_or(Ok(false), |orders| is_taken(&orders, more)).map(Value::Bool);
    }
    let Some(orders) = orders else { return wrong("there is no order") };
    let id = Id::new(more)?;
    let record = orders.record(&id);
    if what == "folder" {
        let root = record?.root(orders.common())?;
        return Ok(if let Root::Here(root) = root { Value::Text(from_os(root.as_os_str())) } else { Value::Null });
    }
    let (state, left) = state(&orders, &id, record.as_ref())?;
    Ok(dict!("state" => state, "left" => left))
}

pub fn tell(args: &[String], running: Option<&str>) -> u8 {
    let [what, place, more] = args else { return 2 };
    match answer(what, place, more, running) {
        Ok(said) => {
            println!("{}", said.to_json());
            0
        }
        Err(_) => 1,
    }
}
