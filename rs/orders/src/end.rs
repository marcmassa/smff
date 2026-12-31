//! How an order ended, in its record.
use std::path::Path;

use base::error::{Found, wrong};
use base::json::Value;
use base::text::path;
use flow::creation;
use held::guard::{Cause, Over, noted};
use kernel::git_state;

use crate::changed::{changed, clean, forget_note};
use crate::complain;
use crate::left;
use crate::new::{self, Before};
use crate::place::{Id, Orders, since_1970};
use crate::record::{May, Record, of, or_null, word};

const ANSWER: usize = 512 * 1024;
const FILES: usize = 1000;
pub const ENDS: [&str; 5] = ["pass", "fail", "stopped", "limit", "cut"];

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Outcome {
    Pass,
    Fail,
    Stopped,
    Limit,
    /// Who followed it was killed.
    Cut,
}

impl Outcome {
    pub fn as_str(self) -> &'static str {
        ENDS[self as usize]
    }

    /// Whether a record says that its order ended.
    pub(crate) fn is_in(record: &Record) -> bool {
        record.get("result").text().is_some_and(|said| ENDS.contains(&said))
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Why {
    /// Something that it started may still run.
    Left,
    Panel,
    Signal,
}

impl Why {
    pub fn as_str(self) -> &'static str {
        match self {
            Self::Left => "left",
            Self::Panel => "panel",
            Self::Signal => "signal",
        }
    }

    pub(crate) fn is_in(self, record: &Record) -> bool {
        record.get("why").text() == Some(self.as_str())
    }
}

pub(crate) struct Ended<'a> {
    pub result: Outcome,
    pub why: Option<Why>,
    /// The exit code of the CLI, or the signal that ended it, below zero.
    pub code: Option<i32>,
    pub answer: Option<String>,
    pub output: &'a [u8],
    /// Of an order of a new feature, only for who saw it begin.
    pub new: Option<&'a Before<'a>>,
}

impl Ended<'_> {
    pub fn new(result: Outcome, why: Option<Why>) -> Self {
        Self { result, why, code: None, answer: None, output: b"", new: None }
    }
}

pub(crate) fn now() -> Found<String> {
    Ok(git_state::moment(since_1970()?.as_secs().cast_signed()))
}

/// Writes how an order ended, once nothing of it works. Its record, and whether it could be written. `root`: its folder; None for one
/// where nothing may be looked at.
pub(crate) fn finish(orders: &Orders, id: &Id, record: Record, root: Option<&Path>, ended: &Ended) -> Found<(Record, bool)> {
    let mut record = record.with([
        ("result", word(ended.result.as_str())),
        ("why", or_null(ended.why.map(Why::as_str))),
        ("code", ended.code.map_or(Value::Null, |code| Value::Int(code.into()))),
        ("to", or_null(now().ok())),
        ("files", Value::Null),
        ("more", Value::Int(0)),
        ("answer", Value::Bool(false)),
    ])?;
    let writes = record.get("may").text() != Some(May::Read.as_str());
    let mut creation = None;
    if writes {
        let over = ended.why != Some(Why::Left);
        creation = creation::end(orders.common(), id.as_str(), record.get("creation").text(), over)
            .unwrap_or_else(|error| Some(format!("the record of the creation is not as it was: {error}")));
        creation.iter().for_each(complain);
    }
    if let Some(root) = root {
        if writes {
            clean(root);
        }
        match orders.read(id, "start").and_then(|start| changed(root, &start)) {
            Ok(mut files) => {
                if creation.is_some() {
                    files.insert(0, format!(".git/{}", creation::RECORD));
                }
                let more = Value::Int(files.len().saturating_sub(FILES) as i64);
                let files = files.into_iter().take(FILES).map(Value::Text).collect();
                record = record.with([("files", Value::List(files)), ("more", more)])?;
                if ended.why != Some(Why::Left) {
                    forget_note(id).unwrap_or_else(complain);
                }
            }
            Err(error) => complain(error),
        }
    }
    if writes {
        let left = root.map_or_else(
            || wrong("its folder is of another repository"),
            |root| left::end(orders, id, root, record.get("commit").text()),
        );
        if let (Err(error), Some(_)) = (&left, root) {
            complain(error);
        }
        record = record.ended(left.as_ref().ok())?;
        if record.get("new").is_true() {
            record = new::end(root, record, ended.new, ended.result == Outcome::Pass && ended.why.is_none())?;
        }
    }
    let answer = ended.answer.as_deref().map(|said| &said[..said.floor_char_boundary(ANSWER)]).unwrap_or_default();
    let output = if ended.result == Outcome::Pass { b"" } else { ended.output };
    for (name, bytes) in [("answer.md", answer.as_bytes()), ("output", output)] {
        if !bytes.is_empty() {
            match orders.write(id, name, bytes) {
                Ok(()) if name == "answer.md" => record = record.with([("answer", Value::Bool(true))])?,
                Ok(()) => (),
                Err(error) => complain(error),
            }
        }
    }
    for _ in 0..2 {
        match orders.save(id, &record) {
            Ok(()) => return Ok((record, true)),
            Err(error) => complain(error),
        }
        // It may fit now.
        record = record.with([("files", Value::Null), ("more", Value::Int(0)), ("answer", Value::Bool(false))])?;
        for name in ["output", "answer.md", "start"] {
            let _ = std::fs::remove_file(orders.at(id).join(name));
        }
    }
    Ok((record, false))
}

/// The end that the guard writes. `more`: the folder, `root`, and the record.
pub(crate) fn guarded(orders: Orders, id: &Id, more: &Value, mut over: Over) -> Found<bool> {
    let root = path(of(more, "root").text().unwrap_or_default());
    // The CLI can have changed the record: only its session is taken from it, and that it ended, if this process is not who says so.
    let saved = orders.record(id).ok();
    let ended = !over.mine && saved.as_ref().is_some_and(Outcome::is_in);
    let session = saved.as_ref().and_then(Record::session);
    let me = i64::from(std::process::id());
    let since = git_state::process_start(me).ok().flatten();
    let mut record = Record::new(of(more, "record").clone())?.with([("pid", Value::Int(me)), ("since", or_null(since))])?;
    if let Some(session) = session {
        record = record.with([("session", word(session.as_str()))])?;
    }
    if let Some((pid, start)) = over.child {
        record = record.with([("child", noted(pid, start))])?;
    }
    if !ended {
        let _ = orders.save(id, &record); // so `--stop` waits for this process
    }
    let left = !over.tree.end(&mut || ());
    if !ended {
        let (outcome, why) = match over.cause {
            Cause::Cut => (Outcome::Cut, None),
            Cause::Limit => (Outcome::Limit, None),
            Cause::Panel => (Outcome::Stopped, Some(Why::Panel)),
        };
        let why = if left { Some(Why::Left) } else { why };
        finish(&orders, id, record, Some(&root), &Ended::new(outcome, why))?;
    }
    Ok(!left)
}
