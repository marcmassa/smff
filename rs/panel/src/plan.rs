//! GET /plan: what `update-plan` of this same program says, and which names of it the page can use later. It changes nothing, and runs
//! nothing of the project.
use std::collections::HashSet;

use super::last_update::{File, shown};
use super::{Answers, Conflict, Issued, Origin, Update, conflict_names, fleet};
use crate::files::MANIFEST;
use crate::json::{Json, Object, Value, parse_bytes};
use crate::record::record;
use crate::sync::locked;
use crate::text::{path, visible};
use crate::trouble::{Found, Trouble, wrong};
use crate::values::Said;

#[path = "wanted.rs"]
mod wanted;
use wanted::{Wanted, wanted};

record! {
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
    Trouble::Other("incomplete answer from update-plan".into())
}
fn field<'a>(item: &'a Value, key: &str) -> Found<&'a str> {
    item.get(key).and_then(Value::text).ok_or_else(invalid)
}

/// The plan, or why there is none.
fn read(root: &str, release: &str, names: Option<&str>) -> Found<Result<Value, String>> {
    let places = [path(root).canonicalize()?, path(release).canonicalize()?];
    let mut command = std::process::Command::new(std::env::current_exe()?);
    command.current_dir("/").env("PATH", crate::bridge::listed_paths(root, &places)?);
    command.args(["update-plan", root, "--render", "--json"]);
    command.args([format!("--root={}", crate::checkout::folder()), format!("--release={release}")]);
    command.args(names.map(|names| format!("--modules={names}")));
    let (well, said, errors) = crate::process::COMMANDS.execute(command, "the update plan", 30)?;
    if well {
        return parse_bytes(&said).map(Ok).ok_or_else(invalid);
    }
    let why = String::from_utf8_lossy(&errors);
    let why = why.trim();
    Ok(Err(why.strip_prefix("[FAIL] update-plan: ").unwrap_or(why).into()))
}

impl Plan<'_> {
    fn actions(&mut self, body: &Value) -> Found<()> {
        let record =
            kernel::inventory::load(&path(self.header.project), &path(crate::checkout::folder()))?.ok_or_else(invalid)?;
        let files = record.get("files").and_then(Value::dict).unwrap_or_default().iter().map(|(name, _)| name.as_str());
        let conflicts = record.get("conflicts").and_then(Value::list).unwrap_or_default().iter().filter_map(Value::text);
        let known: HashSet<_> = files.chain(conflicts).collect();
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
            wanted.fields.push(("also".into(), also.said()));
        }
        Ok(())
    }

    fn examine(&mut self, answers: &Answers, put: Option<&str>, take: Option<&str>) -> Found<()> {
        let root = self.header.project;
        let revision = answers.projects.revision(root);
        let Some(source) = self.header.begin(answers)? else { return Ok(()) };
        let origin = answers.projects.origin().ok_or_else(invalid)?;
        let newer = locked(origin).state(root).newer;
        if newer == Some(true) {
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
        let body = match read(root, &release, self.modules.as_ref().map(|wanted| wanted.list.as_str()))? {
            Ok(body) => body,
            Err(why) => {
                self.header.failed("plan", Trouble::Other(why));
                return Ok(());
            }
        };
        self.actions(&body)?;
        let render = body.get("render").ok_or_else(invalid)?;
        self.clis = render.get("clis").cloned().ok_or_else(invalid)?;
        self.from = Some(visible(field(&body, "from")?, false));
        self.to = Some(visible(field(&body, "to")?, false));
        self.unsure = newer.is_none();
        let notes = body.get("notes").and_then(Value::list).unwrap_or_default();
        self.notes = notes.iter().filter_map(Value::text).map(|said| visible(said, false)).collect();
        let (commit, current, _) = locked(origin).release()?;
        if current != release
            || Some(&commit) != self.header.commit.as_ref()
            || revision != answers.projects.revision(root)
            || Origin::readable(root, &source.paths)?.is_none_or(|(_, stamp)| stamp != source.stamp)
        {
            return wrong("the project or the release changed while planning");
        }
        self.digest = Some(field(&body, "plan_digest")?.into());
        let edited = render.get("edited").and_then(Value::dict).ok_or_else(invalid)?;
        self.edited = Some(edited.iter().map(|(name, _)| file(name)).collect());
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
        let _turn = locked(&slot);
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
        if let Err(e) = row.examine(self, put, take) {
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
}
