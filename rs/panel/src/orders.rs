//! The views of orders and of creation, which are optional. Only the list needs CLI capabilities. Other views
//! can read records without starting any CLI or waiting for the help reader.
use std::collections::HashSet;
use std::ffi::OsString;

use super::{Answers, Written};
use crate::files::{is_folder, join, real, responds};
use crate::json::{Json, Object, Value};
use crate::raw::Raw;
use crate::trouble::Found;
use crate::values::dict;
use desk::orders::{Orders, one};

fn place(raw: &Raw) -> Option<&str> {
    if raw.git != Some(true) || raw.worktrees.is_empty() || !responds(&raw.root) {
        return None;
    }
    let log = raw.log.as_deref()?;
    is_folder(&join(log, "orders")).then_some(log)
}

/// Those of a project, when the panel has their view.
pub(super) fn of(raw: &Raw, paths: Option<&OsString>) -> Orders {
    paths.and_then(|paths| place(raw).map(|log| Orders::read(paths, log))).unwrap_or_default()
}

fn folders(raw: &Raw) -> Vec<Value> {
    if raw.git != Some(true) || !responds(&raw.root) {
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
    pub(super) fn creations(&self, project: Option<&str>) -> Found<String> {
        let mut roots = self.projects.roots()?;
        let paths = self.projects.excluded(&roots).paths(&[]);
        roots.retain(|root| project.is_none_or(|one| one == root));
        let name = crate::files::word(crate::list::name()?.as_ref(), 200);
        let rows = self.creation.read(&roots, project.is_some(), &paths);
        Ok(dict!("projects" => rows, "programs" => crate::hooks::CLIS.to_vec(), "name" => name.as_deref()).to_json())
    }

    pub(super) fn order_paths(&self, ones: &[super::One]) -> Option<OsString> {
        self.pages.has("orders").then(|| self.projects.excluded(ones.iter().map(|one| &one.root)).paths(&[]))
    }

    pub(super) fn orders(&self) -> Found<String> {
        let roots = self.projects.roots()?;
        if !roots.iter().any(|root| self.projects.known(root).is_some()) {
            self.projects.each(true)?;
        }
        let excluded = self.projects.excluded(&roots);
        let paths = excluded.paths(&[]);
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
        let excluded = self.projects.excluded(&roots);
        let paths = excluded.paths(&[]);
        let said = one(&paths, log, id)?;
        Ok((said != Value::Null).then(|| said.to_json()))
    }
}
