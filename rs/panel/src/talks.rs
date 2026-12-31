//! The talks. `talk::panel` does the work.
use std::path::PathBuf;

use super::{Answers, ordered::time};
use crate::files::{real, responds};
use crate::json::{Json, Value};
use crate::moments::Waiting;
use crate::open::{fleet, journals::unfinished};
use crate::text::path;
use crate::trouble::{Found, wrong};
use crate::values::{dict, set, text};

impl Answers {
    /// Unless its Git folder was `seen`.
    fn rows(&self, root: &str, seen: &mut Vec<PathBuf>) -> Vec<Value> {
        let common = responds(root).then(|| self.shared(root).ok()).flatten().map(|one| path(&one));
        let Some(common) = common.filter(|one| !seen.contains(one)) else { return vec![] };
        let mut rows = self.held.rows(&common).unwrap_or_default();
        rows.iter_mut().for_each(|row| set(row, "project", Value::Text(root.into())));
        seen.push(common);
        rows
    }

    pub(super) fn talks(&self) -> Found<String> {
        let (mut seen, roots) = (vec![], self.projects.roots()?);
        let all: Vec<_> = roots.iter().flat_map(|root| self.rows(root, &mut seen)).collect();
        Ok(dict!("talks" => all, "clis" => self.help.known(self.projects.excluded(&roots)), "stops" => talk::stops()).to_json())
    }

    pub(super) fn talk(&self, root: &str, values: &[Option<String>]) -> Found<Option<String>> {
        let ([_, Some(id), after, mark], Ok(common)) = (values, self.shared(root)) else { return Ok(None) };
        let after = after.as_ref().and_then(|after| after.parse().ok()).unwrap_or_default();
        Ok(self.held.one(&path(&common), id, after, mark.as_deref().unwrap_or_default())?.map(|said| said.to_json()))
    }

    pub(super) fn talks_wait(&self, root: &str, seen: &mut Vec<PathBuf>) -> Vec<Waiting> {
        let rows = if self.pages.has("talk") { self.rows(root, seen) } else { vec![] };
        let one = |row: &Value| {
            let [branch, title] = ["id", "title"].map(|name| text(row, name).map(Into::into));
            Waiting { branch, title, ..Waiting::new("ask", time(row, "since")) }
        };
        rows.iter().filter(|row| row.get("person") == Some(&Value::Bool(true))).map(one).collect()
    }

    pub(super) fn talked(&self, asked: &Value) -> Found<Value> {
        let (root, roots) = (text(asked, "project").unwrap_or_default(), self.projects.roots()?);
        let folder = real(text(asked, "folder").unwrap_or(root));
        let is_copy = self
            .last_read(root)?
            .is_some_and(|one| one.raw.worktrees.iter().any(|tree| tree.there && real(&tree.path) == folder));
        let Some(common) = self.shared(root).ok().filter(|_| is_copy) else { return wrong("name") };
        if !matches!(text(asked, "may"), None | Some("read"))
            && !unfinished(root, fleet(self.home.as_deref())).is_ok_and(|cut| cut.is_empty())
        {
            return wrong("unfinished");
        }
        self.held.act(&path(&common), &path(&folder), &self.projects.excluded(&roots).paths(&[]), asked)
    }
}
