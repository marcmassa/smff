//! The optional orders view. Only the list needs CLI capabilities. Other views
//! can read records without starting any CLI or waiting for the help reader.
use std::collections::HashSet;
use std::ffi::OsString;

use super::{Answers, Written};
use crate::bridge;
use crate::files::{is_folder, join, real};
use crate::json::{Json, Object, Value};
use crate::raw::Raw;
use crate::text::path;
use crate::trouble::{Found, Notes, Problem, wrong};
use crate::values::dict;

#[path = "cli_help.rs"]
mod cli_help;
pub(super) use cli_help::Help;

fn place(raw: &Raw) -> Option<&str> {
    if raw.git != Some(true) || raw.worktrees.is_empty() {
        return None;
    }
    let log = raw.log.as_deref()?;
    is_folder(&join(log, "orders")).then_some(log)
}

fn read(paths: &OsString, log: &str, number: Option<&str>) -> Found<Value> {
    let mut command = bridge::reader(include_str!("order_read.py"), paths);
    command.arg(path(log).parent().unwrap_or_else(|| std::path::Path::new("/"))).args(number.map(path));
    bridge::ask(command, "orders", 10)
}

#[derive(Default)]
pub(super) struct Orders {
    pub rows: Vec<Value>,
    pub problems: Vec<Problem>,
}

impl Orders {
    pub fn of(raw: &Raw, paths: Option<&OsString>) -> Self {
        let Some(paths) = paths else { return Self::default() };
        place(raw).map(|log| Self::read(paths, log)).unwrap_or_default()
    }

    fn read(paths: &OsString, log: &str) -> Self {
        let mut notes = Notes::default();
        let directory = join(log, "orders");
        let answer = read(paths, log, None).and_then(|value| {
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

fn folders(raw: &Raw) -> Vec<Value> {
    if raw.git != Some(true) {
        return Vec::new();
    }
    let mut copies: Vec<_> = raw.worktrees.iter().filter(|tree| tree.there).map(|tree| (real(&tree.path), tree)).collect();
    let root = real(&raw.root);
    copies.sort_by_key(|(path, _)| *path != root);
    copies
        .into_iter()
        .map(|(path, tree)| dict!("path" => &path, "name" => &tree.name, "branch" => tree.branch.as_ref()))
        .collect()
}

impl Answers {
    pub(super) fn order_paths(&self, ones: &[super::One]) -> Option<OsString> {
        self.pages.has("orders").then(|| bridge::for_roots(ones.iter().map(|one| &one.root), Some(&self.projects), &[]).paths())
    }

    pub(super) fn orders(&self) -> Found<String> {
        let roots = self.projects.roots()?;
        if !roots.iter().any(|root| self.projects.known(root).is_some()) {
            self.projects.each(true)?;
        }
        let excluded = bridge::for_roots(&roots, Some(&self.projects), &[]);
        let paths = excluded.paths();
        let mut seen = HashSet::new();
        let projects: Vec<_> = roots
            .iter()
            .map(|root| {
                let known = self.projects.known(root);
                let log = known.as_ref().and_then(|read| place(&read.raw)).filter(|log| seen.insert(log.to_string()));
                (root, log.map(str::to_owned), known)
            })
            .collect();
        let projects = crate::sync::each(&projects, |(root, log, known)| {
            let mine = log.as_ref().map(|log| Orders::read(&paths, log)).unwrap_or_default();
            let folders = known.as_ref().map(|read| folders(&read.raw)).unwrap_or_default();
            let mut row = String::new();
            let mut object = Object::new(&mut row);
            object.put("root", root).put("folders", &folders).put("orders", &mine.rows);
            mine.put_problems(&mut object);
            object.end();
            row
        });
        let mut answer = String::new();
        let mut object = Object::new(&mut answer);
        object.put("projects", &projects.iter().map(|row| Written(row)).collect::<Vec<_>>());
        object.put("clis", &self.help.known(excluded)).put("minutes", &60_i64).put("longest", &1440_i64);
        object.end();
        Ok(answer)
    }

    pub(super) fn order(&self, root: Option<&str>, id: Option<&str>) -> Found<Option<String>> {
        let Some((root, id)) = root.zip(id) else { return Ok(None) };
        let roots = self.projects.roots()?;
        if !roots.iter().any(|one| one == root) {
            return Ok(None);
        }
        let Some(known) = self.projects.known(root) else { return Ok(None) };
        let Some(log) = place(&known.raw) else { return Ok(None) };
        if id.contains('\0') || id.chars().count() != 22 {
            return Ok(None);
        }
        let excluded = bridge::for_roots(&roots, Some(&self.projects), &[]);
        let paths = excluded.paths();
        let said = read(&paths, log, Some(id))?;
        Ok((said != Value::Null).then(|| said.to_json()))
    }
}
