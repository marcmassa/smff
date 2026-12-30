//! The update of a project: to see its plan, to apply the one that was read, to take or keep a file, and to undo. All of them are
//! commands of this copy of SMFF on another project, with the release of the main line of now.
use std::path::Path;

use super::{Answers, prepare::Made, queue::set, text};
use crate::digest::sha256;
use crate::files::{MANIFEST, plain_path, real};
use crate::json::{Value, parse};
use crate::open::{Open, fleet, open_in};
use crate::seal::{Seal, there};
use crate::sync::locked;
use crate::text::path;
use crate::turns::no;
use crate::values::Said;

/// Where a render writes, with the record of what it wrote.
const RENDERED: [&str; 9] = [
    ".harness/generated.json",
    "opencode.json",
    "GEMINI.md",
    ".gemini",
    "CLAUDE.md",
    ".claude",
    ".cursor",
    ".codex",
    ".agents/hooks.json",
];
/// Bytes of a file that is taken.
const LARGEST: u64 = 128 * 1024 * 1024;

fn is_plan(name: &str) -> bool {
    matches!(name, "plan" | "modules-plan")
}

/// Whether the project is rendered with it, by its own program.
fn renders(name: &str) -> bool {
    is_plan(name) || matches!(name, "update" | "modules")
}

pub(super) fn is_change(name: &str) -> bool {
    renders(name) || matches!(name, "undo" | "take" | "keep")
}

/// The digest of a file of a project, or that there is none.
fn current(root: &str, file: &str) -> Result<String, Value> {
    let place = crate::files::join(root, file);
    match there(&path(&place))? {
        None => Ok("absent".into()),
        Some(_) => {
            crate::files::read_bytes(&place, LARGEST, &[real(root)]).map(|bytes| sha256(&bytes)).map_err(|_| no("changed"))
        }
    }
}

impl Answers {
    /// The page can only name what this panel gave it for this project.
    fn is_given(&self, root: &str, kind: &str, said: &str) -> Result<(), Value> {
        let has = |kind: &str| self.listed_update(root, kind).iter().any(|name| name == said);
        match kind {
            _ if has(kind) => Ok(()),
            "modules" if has("before modules") => Err(no("other")),
            _ => Err(no("name")),
        }
    }

    pub(super) fn changed(&self, name: &str, request: &Value, build: &str) -> Result<Made, Value> {
        let get = |field| text(request, field).unwrap_or_default();
        let root = get("project");
        let has_modules = name.starts_with("modules");
        for field in ["release", "modules", "plan", "update", "through", "file"] {
            let kind = match field {
                "plan" if has_modules => "modules plan",
                "file" => name,
                _ => field,
            };
            if let Some(said) = text(request, field) {
                self.is_given(root, kind, said)?;
            }
        }
        if name == "take" {
            if !self.issued_current(root, get("current"), get("file")) {
                return Err(no("name"));
            }
            if current(root, get("file"))? != get("current") {
                return Err(no("changed"));
            }
        }
        let open = open_in(root, fleet(Some(build)));
        // To undo is what repairs one that was left half done.
        let stops = |one: &&Open| !is_plan(name) && one.stops() && (name != "undo" || one.what != "unfinished");
        if let Some(one) = open.iter().find(stops) {
            return Err(no(one.what));
        }
        let mut made = Made { folder: build.into(), open, ..Made::default() };
        if let Some(release) = text(request, "release") {
            let mut origin = locked(self.projects.origin().ok_or_else(|| no("release"))?);
            made.files = origin.standing(release).map_err(no)?;
            if renders(name) && origin.state(root).newer == Some(true) {
                return Err(no("ahead"));
            }
        }
        let command = match name {
            "plan" | "modules-plan" => "update-plan",
            "update" | "modules" => "update-apply",
            "undo" => "update-restore",
            "take" => "update-accept",
            _ => "update-keep",
        };
        made.words = vec![command.into(), root.into()];
        let options =
            [("release", "release"), ("modules", "modules"), ("plan", "plan"), ("id", "update"), ("through", "through")];
        for (option, field) in options.into_iter().chain([("current", "current")]) {
            made.words.extend(text(request, field).map(|said| format!("--{option}={said}")));
        }
        for (word, is_said) in [("--render", renders(name)), ("--json", is_plan(name))] {
            made.words.extend(is_said.then(|| word.into()));
        }
        if let Some(file) = text(request, "file") {
            made.words.extend(["--".into(), file.into()]);
        }
        Ok(made)
    }

    /// What acts in a change besides this copy of SMFF: the release, and each file that it can read or write in the project.
    pub(super) fn change_inputs(
        seal: &mut Seal,
        name: &str,
        request: &Value,
        build: &str,
        files: &[String],
    ) -> Result<(), Value> {
        let root = text(request, "project").unwrap_or_default();
        let here = path(root);
        let inventory = crate::inventory::load(root, build).map_err(|_| no("changed"))?.ok_or_else(|| no("changed"))?;
        let mut names: Vec<String> = inventory.files.into_keys().collect();
        names.extend(files.iter().cloned());
        names.extend([MANIFEST, ".agents", crate::inventory::INVENTORY].map(String::from));
        names.extend(text(request, "file").map(String::from));
        if let Some(release) = text(request, "release") {
            seal.include(&path(release))?;
        }
        if renders(name) {
            names.extend(RENDERED.map(String::from));
        }
        if name == "undo" {
            names.push(".harness/backups".into());
            for update in crate::open::journals::updates(root, true, false).map_err(|_| no("changed"))? {
                let all = ["actions", "generated"].into_iter().filter_map(|key| update.record.get(key)?.list()).flatten();
                names.extend(all.filter_map(|item| text(item, "path")).map(String::from));
            }
        }
        for name in names {
            if !plain_path(&name) {
                return Err(no("name"));
            }
            seal.include(&here.join(Path::new(&name)))?;
        }
        Ok(())
    }

    /// A plan that was cut is none. An update says its result when all is done, also when its time was
    /// over just then.
    pub(super) fn change_ended(name: &str, mut said: Value) -> Value {
        let last = text(&said, "output").and_then(|output| parse(output.trim_end_matches('\n').rsplit('\n').next()?));
        let last = last.filter(|value| value.dict().is_some());
        if text(&said, "state") == Some("limit") && last.is_some() {
            set(&mut said, "state", "pass".said());
        }
        if is_plan(name) && last.is_none() && text(&said, "state") == Some("pass") {
            set(&mut said, "state", "fail".said());
            set(&mut said, "why", "large".said());
        }
        said
    }
}

#[cfg(test)]
#[path = "../tests/unit/change.rs"]
mod tests;
