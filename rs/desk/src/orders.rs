//! The orders of a project, as the page and the buttons ask for them.
use std::ffi::OsString;

use crate::bridge;
use crate::files::join;
use crate::json::{Json, Object, Value};
use crate::process::again;
use crate::text::path;
use crate::trouble::{Found, Notes, Problem, wrong};

/// The answer of `records.rs`, which asks `ps` and Git of this `PATH`.
pub fn ask(paths: &OsString, words: [&str; 3], input: Option<Vec<u8>>) -> Found<Value> {
    let mut command = again("orders")?;
    command.env("PATH", paths).args(words.map(path));
    bridge::ask_with_input(command, "orders", 10, input)
}

fn read(paths: &OsString, log: &str, id: &str) -> Found<Value> {
    ask(paths, ["rows", log.rsplit_once('/').map_or("/", |(common, _)| common), id], None)
}

/// All that is shown of an order; `Null` when it is not there.
pub fn one(paths: &OsString, log: &str, id: &str) -> Found<Value> {
    read(paths, log, id)
}

/// The orders of a project, and why some could not be read.
#[derive(Default)]
pub struct Orders {
    pub rows: Vec<Value>,
    pub problems: Vec<Problem>,
}

impl Orders {
    pub fn read(paths: &OsString, log: &str) -> Self {
        let mut notes = Notes::default();
        let directory = join(log, "orders");
        let answer = read(paths, log, "").and_then(|value| {
            if let Value::List(pair) = value
                && let Ok([Value::List(rows), problem]) = <[Value; 2]>::try_from(pair)
            {
                match problem {
                    Value::Null => (),
                    Value::Text(why) => notes.add("orders", &directory, why),
                    _ => return wrong("invalid answer from the orders reader"),
                }
                return Ok(rows);
            }
            wrong("incomplete answer from the orders reader")
        });
        let rows = answer.unwrap_or_else(|error| {
            notes.add("orders", &directory, error.why());
            Vec::new()
        });
        Self { rows, problems: notes.problems }
    }

    pub fn put_problems(&self, object: &mut Object) {
        if !self.problems.is_empty() {
            object.put("problems", &self.problems);
        }
    }
}

/// Whether each feature waits for the person by what an order left. One result per candidate. An empty, truncated or malformed
/// answer proves nothing.
pub fn left(paths: &OsString, log: &str, ids: &[Vec<&str>]) -> Found<Vec<bool>> {
    let common = log.rsplit_once('/').map_or("/", |(common, _)| common);
    let said = ask(paths, ["left", common, ""], Some(ids.to_json().into_bytes()))?;
    let all: Option<Vec<bool>> = said
        .list()
        .and_then(|all| all.iter().map(|one| if let Value::Bool(stale) = one { Some(*stale) } else { None }).collect());
    all.filter(|all| all.len() == ids.len()).map_or_else(|| wrong("incomplete answer from the approval reader"), Ok)
}
