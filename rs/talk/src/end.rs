//! How the CLI of a talk ended, by who follows it or by its guard, and how a talk is deleted.
//!
//! In its record, `result` is `running` while somebody follows it, and `over` when it rests: then it can be continued.
use std::fs::TryLockError;
use std::path::Path;

use base::error::{Found, wrong};
use base::json::Value;
use base::text::path;
use flow::creation;
use held::changed::{clean, forget_note, start};
use held::guard::{Cause, Over};
use held::place::{Id, KEEP, Orders};
use held::record::{Record, of, seconds, word};
use held::turn::Turn;
use held::{complain, left};

use crate::lines::{Lines, now};
use crate::may::May;
use crate::may_checks::forget;
use crate::{Talk, Talks, text};

/// What a CLI that may write could change in the record of its talk, and is never taken from it.
const OURS: [&str; 6] = ["folder", "may", "commit", "creation", "cli", "session"];

/// Holds a talk: nobody else follows it, nor deletes it.
pub fn hold(talks: &Talks, id: &Id) -> Found<Turn> {
    let Some(file) = talks.lockable(&format!("{id}/turn"), true)? else { return wrong(format!("{id} is not there")) };
    match file.try_lock() {
        Ok(()) => Ok(Turn::given(file.into())),
        Err(TryLockError::WouldBlock) => wrong(format!("{id} is open already")),
        Err(TryLockError::Error(error)) => Err(error.into()),
    }
}

/// Writes that a talk rests, once nothing of it works. `why`: a word. `left`: something of it may still run.
pub fn finish(talks: &Talks, id: &Id, record: Record, root: &Path, why: &str, left: bool) -> Found<Record> {
    let mut record = record.with([
        ("result", word("over")),
        ("state", word("rests")),
        ("question", Value::Null),
        ("why", word(if left { "left" } else { why })),
        ("to", now()?),
        ("at", now()?),
    ])?;
    if May::new(record.get("may").text().unwrap_or_default()).map_or(true, May::writes) {
        let orders = Orders::required(talks.common())?;
        match creation::end(talks.common(), id.as_str(), record.get("creation").text(), !left) {
            Ok(said) => said.iter().for_each(complain),
            Err(error) => complain(error),
        }
        clean(root);
        let moved = left::end(&orders, id, root, record.get("commit").text());
        record = record.ended(moved.as_ref().ok())?;
        moved.map(drop).unwrap_or_else(complain);
        // It looks whether Git would run something new there: until then the note stays, and Git is not asked.
        if !left {
            start(root).and_then(|_| forget_note(id)).unwrap_or_else(complain);
        }
    }
    talks.save(id, &record)?;
    Ok(record)
}

/// The end that the guard writes. `more`: the folder, `root`, and the record as it began.
pub(crate) fn guarded(talks: Talks, id: &Id, more: &Value, mut over: Over) -> Found<bool> {
    let began = Record::new(of(more, "record").clone())?;
    let saved = talks.record(id).unwrap_or_else(|_| began.clone());
    let left = !over.tree.end(&mut || ());
    if over.mine || saved.running() {
        // Codex names the session once it works.
        let named = began.get("cli").text() == Some("codex") && !began.get("known").is_true();
        let was = |name| if named && name == "session" { saved.get(name) } else { began.get(name) };
        let own = OURS.map(|name| (name, was(name).clone()));
        let record = saved.with(own)?;
        let (why, said) = match over.cause {
            Cause::Cut => ("cut", "who followed this talk was killed, so the CLI was ended"),
            Cause::Limit => ("limit", "this talk was open for too long, so the CLI was ended"),
            Cause::Panel => ("panel", "the panel ended, so the CLI was ended"),
        };
        Lines::open(&talks, id).and_then(|mut lines| lines.add("note", vec![("text", word(said))])).unwrap_or_else(complain);
        finish(&talks, id, record, &path(text(more, "root")), why, left)?;
    }
    Ok(!left)
}

/// The person looked at one that rests.
pub fn dismiss(common: &Path, name: &str) -> Found<bool> {
    let talks = Talks::required(common)?;
    let (id, record) = talks.find(name)?;
    let _held = hold(&talks, &id)?;
    let over = [("result", word("over")), ("state", word("rests")), ("why", word("rest"))];
    talks.save(&id, &record.with(over)?).map(|()| true)
}

/// Deletes what is kept of a talk that nobody follows. The CLI keeps its own copy.
pub fn delete(common: &Path, name: &str) -> Found<()> {
    let (talks, id) = (Talks::required(common)?, Id::of::<Talk>(name)?);
    if !talks.at(&id).is_dir() {
        return wrong(format!("{id} is not there"));
    }
    let _held = hold(&talks, &id)?;
    if Orders::of(common)?.map_or(Ok(false), |orders| orders.held(id.as_str()))? {
        return wrong(format!("something of {id} still works"));
    }
    talks.forget(&id)?;
    forget(&id);
    Ok(())
}

/// Leaves those that ended last, and always `own`. One that somebody took up meanwhile is held, and stays.
pub fn prune(talks: &Talks, own: &Id) -> Found<()> {
    let all = talks.list()?.into_iter().filter(|(id, _)| id != own);
    let mut ended: Vec<_> = all
        .filter_map(|(id, record)| record.ok().filter(|one| !one.running()).map(|one| (seconds(text(one.value(), "at")), id)))
        .collect();
    ended.sort();
    for (_, id) in &ended[..(ended.len() + 1).saturating_sub(KEEP)] {
        let _ = delete(talks.common(), id.as_str()); // what cannot be deleted now is looked at again after the next one
    }
    Ok(())
}
