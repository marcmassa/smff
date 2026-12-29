//! /update describes the last reversible update and today's conflicting files.
//! Only values previously shown may be used by later requests.
use std::collections::HashMap;
use std::sync::{Arc, Mutex};

use super::Answers;
use crate::files::{is_folder, real};
use crate::framework::Origin;
use crate::inventory::{Conflict, different};
use crate::json::{Json, Object};
use crate::open::{Open, fleet, open_in};
use crate::refs::Id;
use crate::sync::locked;
use crate::text::{clean_to, shown, squeezed, visible};
use crate::trouble::{Found, Trouble};

#[path = "difference.rs"]
mod difference;
#[path = "last_update.rs"]
mod last_update;
#[path = "plan.rs"]
mod plan;
use last_update::{Last, last};

#[derive(Default)]
pub(super) struct Given(Mutex<HashMap<String, Issued>>);

#[derive(Default)]
struct Issued {
    names: HashMap<&'static str, Vec<String>>,
    current: HashMap<String, String>,
    plans: Arc<Mutex<plan::Cache>>,
}

struct Source {
    checkout: String,
    paths: Vec<String>,
    stamp: u64,
}

struct Update<'a> {
    project: &'a str,
    open: Vec<Open>,
    why: Option<&'static str>,
    said: Option<String>,
    commit: Option<Id>,
    release: Option<String>,
    command: Option<String>,
    last: Option<Last>,
    different: Vec<Conflict>,
}

impl Json for Update<'_> {
    fn write(&self, out: &mut String) {
        let mut object = Object::new(out);
        self.header(&mut object);
        object.put("last", &self.last).put("different", &self.different);
        object.end();
    }
}

fn command(what: &str, root: &str) -> Option<String> {
    let bootstrap = real(concat!(env!("CARGO_MANIFEST_DIR"), "/../.agents/bootstrap.sh"));
    Some(format!("bash {} {what} {}", shown(&bootstrap)?, shown(root)?))
}

impl<'a> Update<'a> {
    fn new(project: &'a str, fleet: bool) -> Self {
        Self {
            project,
            open: open_in(project, fleet),
            why: None,
            said: None,
            commit: None,
            release: None,
            command: None,
            last: None,
            different: vec![],
        }
    }
    fn header(&self, object: &mut Object) {
        object.put("project", self.project).put("open", &self.open).put("why", &self.why).put("said", &self.said);
        object.put("commit", &self.commit).put("release", &self.release);
        if let Some(command) = &self.command {
            object.put("command", command);
        }
    }

    fn failed(&mut self, why: &'static str, error: Trouble) {
        self.why = Some(why);
        self.said = Some(visible(&clean_to(&squeezed(error.said()), 2000), false));
    }

    /// The release is always from the starting checkout, even when the project
    /// itself has scripts or a catalogue. Return that checkout only if usable.
    fn begin(&mut self, answers: &Answers) -> Found<Option<Source>> {
        let Some(source) = answers.projects.origin() else {
            self.why = Some("checkout");
            return Ok(None);
        };
        if !is_folder(self.project) {
            self.open.clear();
            self.why = Some("folder");
            self.command = command("panel --remove", self.project);
            return Ok(None);
        }
        let mut origin = locked(source);
        let (commit, folder, paths) = match origin.release() {
            Ok(made) => made,
            Err(error) => {
                self.failed("release", error);
                return Ok(None);
            }
        };
        self.commit = Some(commit);
        self.release = Some(folder);
        if origin.own(self.project)? {
            self.why = Some("origin");
            return Ok(None);
        }
        let checkout = origin.checkout().to_owned();
        drop(origin);
        let Some((_, stamp)) = Origin::readable(self.project, &paths)? else {
            self.why = Some("record");
            self.command = command("update-adopt", self.project);
            return Ok(None);
        };
        Ok((!paths.is_empty()).then_some(Source { checkout, paths, stamp }))
    }

    fn read(&mut self, answers: &Answers, fleet: bool) -> Found<()> {
        let source = self.begin(answers)?;
        if fleet && self.why != Some("folder") {
            self.last = last(self.project)?;
        }
        let mut names = HashMap::new();
        if let Some(last) = &self.last {
            names.insert("update", vec![last.id.clone()]);
            names.insert("through", vec![last.through.clone()]);
        }
        if let Some((source, folder)) = source.zip(self.release.as_deref())
            && !self.open.iter().any(|item| item.what == "unfinished")
        {
            self.different = different(self.project, folder, &source.checkout)?;
            names.extend(conflict_names(folder, &self.different));
        }
        let mut given = locked(&answers.updates.0);
        let issued = given.entry(self.project.into()).or_default();
        if issued.names.get("release") != names.get("release") {
            issued.names.remove("plan");
            issued.names.remove("modules plan");
            issued.names.remove("release");
        }
        issued.clear_conflicts();
        for key in ["update", "through"] {
            issued.names.remove(key);
        }
        issued.names.extend(names);
        Ok(())
    }
}

fn conflict_names(release: &str, conflicts: &[Conflict]) -> HashMap<&'static str, Vec<String>> {
    let mut names = HashMap::from([("release", vec![release.to_owned()])]);
    for key in ["different", "take", "keep"] {
        let paths = conflicts
            .iter()
            .filter(|item| match key {
                "take" => item.take,
                "keep" => item.keep,
                _ => true,
            })
            .map(|item| item.path.clone());
        names.insert(key, paths.collect());
    }
    names
}

impl Issued {
    fn clear_conflicts(&mut self) {
        for key in ["different", "take", "keep"] {
            self.names.remove(key);
        }
        self.current.clear();
    }
}

impl Answers {
    pub(super) fn issued_current(&self, root: &str, digest: &str, file: &str) -> bool {
        locked(&self.updates.0).get(root).and_then(|row| row.current.get(digest)).is_some_and(|p| p == file)
    }

    pub fn listed_update(&self, root: &str, kind: &str) -> Vec<String> {
        let given = locked(&self.updates.0);
        let Some(row) = given.get(root) else { return vec![] };
        if kind == "current" {
            return row.current.keys().cloned().collect();
        }
        row.names.get(kind).cloned().unwrap_or_default()
    }

    pub(super) fn update(&self, root: Option<&str>) -> Found<Option<String>> {
        let Some(project) = root else { return Ok(None) };
        if !self.projects.roots()?.iter().any(|listed| listed == project) {
            return Ok(None);
        }
        let fleet = fleet(self.home.as_deref());
        let mut row = Update::new(project, fleet);
        if let Err(error) = row.read(self, fleet) {
            row.failed("plan", error);
            locked(&self.updates.0).remove(project);
        }
        Ok(Some(row.to_json()))
    }
}
