//! GET /plan. Fleet owns the exact action reasons, manifest rewrite and
//! notes. The panel owns what the page is shown and which names it issued.
use std::collections::HashSet;

use super::last_update::{File, shown};
use super::{Answers, Conflict, Issued, Origin, Update, conflict_names, fleet};
use crate::bridge;
use crate::files::{MANIFEST, join, mark};
use crate::json::{Json, Object, Value};
use crate::record::told;
use crate::sync::locked;
use crate::text::{path, visible};
use crate::trouble::{Found, Trouble, wrong};

#[path = "wanted.rs"]
mod wanted;
use wanted::{Wanted, wanted};
#[path = "plan_digest.rs"]
mod digest;
pub(super) use digest::Cache;
use digest::State;

told! {
    #[derive(Default)]
    Files { change: Vec<File>, new: Vec<File>, gone: Vec<File>, different: Vec<Conflict> }
}

struct Plan<'a> {
    header: Update<'a>,
    digest: Option<String>,
    files: Files,
    clis: Value,
    edited: Option<Vec<File>>,
    notes: Vec<String>,
    unsure: bool,
    from: Option<String>,
    to: Option<String>,
    modules: Option<Wanted>,
}

impl Json for Plan<'_> {
    fn write(&self, out: &mut String) {
        let mut object = Object::new(out);
        self.header.header(&mut object);
        object.put("plan", &self.digest).put("files", &self.files).put("clis", &self.clis).put("edited", &self.edited);
        object.put("notes", &self.notes).put("unsure", &self.unsure).put("from", &self.from).put("to", &self.to);
        if let Some(wanted) = &self.modules {
            object.put("modules", &Value::Dict(wanted.fields.clone()));
        }
        object.end();
    }
}

fn file(path: &str) -> File {
    File { path: path.into(), shown: visible(path, false) }
}

fn invalid() -> Trouble {
    Trouble::Other("incomplete answer from the fleet reader".into())
}
fn field<'a>(item: &'a Value, key: &str) -> Found<&'a str> {
    item.get(key).and_then(Value::text).ok_or_else(invalid)
}

fn read(root: &str, release: &str, names: Option<&[String]>) -> Found<Value> {
    let places = [path(root).canonicalize()?, path(release).canonicalize()?];
    let mut command = bridge::reader(include_str!("plan_read.py"), &bridge::listed_paths(root, &places)?);
    command.arg(&places[0]).arg(&places[1]).arg(names.to_json());
    bridge::ask(command, "the update plan", 30)
}

impl Plan<'_> {
    fn actions(&mut self, body: &Value, known: &Value) -> Found<()> {
        let known = known.list().ok_or_else(invalid)?.iter().filter_map(Value::text).collect::<HashSet<_>>();
        let mut also = 0usize;
        for item in body.get("actions").and_then(Value::list).ok_or_else(invalid)? {
            let path = field(item, "path")?;
            let reason = field(item, "reason")?;
            match field(item, "action")? {
                "replace" => self.files.change.push(file(path)),
                "add" => self.files.new.push(file(path)),
                "remove" => self.files.gone.push(file(path)),
                "conflict" => {
                    let blocked = matches!(reason, "symlink in path" | "parent is not a directory" | "not a regular file");
                    self.files.different.push(Conflict {
                        path: path.into(),
                        shown: visible(path, false),
                        reason: reason.into(),
                        take: !blocked && item.get("new").and_then(Value::text).is_some(),
                        keep: known.contains(path),
                    });
                    continue;
                }
                "current" | "keep" | "forget" => continue,
                _ => return Err(invalid()),
            }
            if path != MANIFEST && !reason.starts_with("module ") {
                also += 1;
            }
        }
        if let Some(wanted) = &mut self.modules {
            let modules = body.get("modules").ok_or_else(invalid)?;
            for key in ["come", "leave", "commands"] {
                wanted.fields.push((key.into(), shown(modules.get(key).ok_or_else(invalid)?)));
            }
            wanted.fields.push(("also".into(), also.into()));
        }
        Ok(())
    }

    fn examine(&mut self, answers: &Answers, put: Option<&str>, take: Option<&str>, cache: &mut Cache) -> Found<()> {
        let root = self.header.project;
        let revision = answers.projects.revision(root);
        let Some(source) = self.header.begin(answers)? else {
            *cache = Cache::default();
            return Ok(());
        };
        let origin = answers.projects.origin().ok_or_else(invalid)?;
        let newer = locked(origin).state(root).newer;
        if newer == Some(true) {
            *cache = Cache::default();
            self.header.why = Some("ahead");
            return Ok(());
        }
        let release = self.header.release.clone().ok_or_else(invalid)?;
        if put.is_some() || take.is_some() {
            let choice = wanted(root, &release, put, take)?;
            let blocked = choice.blocked;
            self.modules = Some(choice);
            if blocked {
                self.header.why = Some("needs");
                return Ok(());
            }
        }
        let record = join(root, ".harness/generated.json");
        let before = mark(&record);
        if before.is_some_and(|m| m[1] > crate::files::LIST as i64) {
            return wrong("the record of generated files is too large");
        }
        let result = read(root, &release, self.modules.as_ref().map(|w| w.names.as_slice()))?;
        if let Some(error) = result.get("error").and_then(Value::text) {
            self.header.why = Some("plan");
            self.header.said = Some(error.into());
        }
        let Some(body) = result.get("body") else {
            return if self.header.why.is_some() { Ok(()) } else { Err(invalid()) };
        };
        self.actions(body, result.get("known").ok_or_else(invalid)?)?;
        let Some(clis) = result.get("clis") else {
            return if self.header.why.is_some() { Ok(()) } else { Err(invalid()) };
        };
        self.clis = clis.clone();
        self.from = Some(visible(field(body, "from")?, false));
        self.to = Some(visible(field(body, "to")?, false));
        self.unsure = newer.is_none();
        if self.header.why.is_some() {
            return Ok(());
        }
        let notes = result.get("notes").and_then(Value::list).ok_or_else(invalid)?;
        self.notes = notes.iter().filter_map(Value::text).map(|s| visible(s, false)).collect();
        let (commit, current, _) = locked(origin).release()?;
        let generated = digest::generated(root, result.get("generated").ok_or_else(invalid)?);
        if generated.is_none()
            || current != release
            || Some(&commit) != self.header.commit.as_ref()
            || revision != answers.projects.revision(root)
            || before != mark(&record)
            || Origin::readable(root, &source.paths)?.is_none_or(|(_, stamp)| stamp != source.stamp)
        {
            *cache = Cache::default();
            return wrong("the project or the release changed while planning");
        }
        let state = State { commit, stamp: source.stamp, revision, generated: generated.ok_or_else(invalid)? };
        if let Some((digest, edited)) = cache.digest(state, body, clis) {
            self.digest = Some(digest);
            self.edited = Some(edited.iter().map(|name| file(name)).collect());
        }
        Ok(())
    }

    fn publish(&self, issued: &mut Issued, kind: &'static str) {
        if let Some(wanted) = &self.modules {
            if let Some(names) = issued.names.remove("modules") {
                let before = issued.names.entry("before modules").or_default();
                for name in names {
                    if !before.contains(&name) {
                        before.push(name)
                    }
                }
            }
            issued.names.insert("modules", vec![wanted.list.clone()]);
        }
        if let Some(release) = &self.header.release
            && self.header.why.is_none()
        {
            if issued.names.get("release").is_some_and(|old| old.first() != Some(release)) {
                issued.clear_conflicts();
                issued.names.remove("plan");
                issued.names.remove("modules plan");
            }
            if self.modules.is_none() {
                issued.clear_conflicts();
                issued.names.extend(conflict_names(release, &self.files.different));
            } else {
                issued.names.insert("release", vec![release.clone()]);
            }
            if let Some(digest) = &self.digest {
                issued.names.insert(kind, vec![digest.clone()]);
            }
        }
    }
}

impl Answers {
    pub(in crate::answers) fn plan(&self, project: Option<&str>, put: Option<&str>, take: Option<&str>) -> Found<Option<String>> {
        let Some(root) = project else { return Ok(None) };
        if !self.projects.roots()?.iter().any(|r| r == root) {
            return Ok(None);
        }
        let kind = if put.is_some() || take.is_some() { "modules plan" } else { "plan" };
        let slot = locked(&self.updates.0).entry(root.into()).or_default().plans.clone();
        let mut cache = locked(&slot);
        if let Some(issued) = locked(&self.updates.0).get_mut(root) {
            issued.names.remove(kind);
        }
        let mut row = Plan {
            header: Update::new(root, fleet(self.home.as_deref())),
            digest: None,
            files: Files::default(),
            clis: Value::List(vec![]),
            edited: None,
            notes: vec![],
            unsure: false,
            from: None,
            to: None,
            modules: None,
        };
        if let Err(e) = row.examine(self, put, take, &mut cache) {
            row.header.failed("plan", e);
        }
        if let Some(issued) = locked(&self.updates.0).get_mut(root)
            && std::sync::Arc::ptr_eq(&issued.plans, &slot)
        {
            row.publish(issued, kind);
        } else {
            row.digest = None;
            row.edited = None;
        }
        Ok(Some(row.to_json()))
    }

    #[cfg(feature = "probe")]
    pub fn render_for_probe(&self, root: &str, answer: &Value, seconds: u64) {
        self.keep_render(root, answer, seconds);
    }

    pub(crate) fn keep_render(&self, root: &str, answer: &Value, seconds: u64) {
        use std::time::{Duration, SystemTime};
        let slot = locked(&self.updates.0).get(root).map(|issued| issued.plans.clone());
        if let Some(slot) = slot {
            locked(&slot).remember(answer, SystemTime::now() - Duration::from_secs(seconds.min(3600)));
        }
    }
}
