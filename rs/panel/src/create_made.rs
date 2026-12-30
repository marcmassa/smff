//! What a project that is being created lets a person do now, and what the buttons that create one would run. The panel starts its own
//! program, whose `create` looks again with the turn of the folder taken.
use std::ffi::OsString;
use std::os::unix::fs::MetadataExt;
use std::path::Path;

use orders::place::Orders;
use orders::program::Print;

use super::{
    Answers,
    prepare::{Made, is_usable},
    text,
};
use crate::bridge::Excluded;
use crate::files::{LIST, MANIFEST, is_there, join, load, read_bytes, real};
use crate::inventory::INVENTORY;
use crate::json::Value;
use crate::seal::{Seal, there};
use crate::text::{from_os, path};
use crate::turns::no;
use crate::values::dict;

const CREATE: [&str; 4] = ["create", "create-agree", "create-finish", "create-own"];
/// What every project lets begin.
const ANY: [&str; 5] = ["add", "remove", "answer", "order-stop", "create"];
/// What a new project is made of, besides `.agents`.
const SOURCES: [&str; 11] = [
    ".githooks",
    ".gitignore",
    "AGENTS.md",
    "LICENSE",
    "check.sh",
    "docs",
    "hooks",
    "specs/README.md",
    "specs/templates",
    "steering",
    "rs/inputs",
];
const RECORD: &str = ".git/smff/create.json";
/// Where `create` sets the project up before it is put in its place.
const READY: &str = ".git/smff/ready";

pub(super) fn is_create(name: &str) -> bool {
    CREATE.contains(&name)
}

/// Whether a project is being created, or that is not known.
fn is_begun(root: &Path) -> bool {
    let git = root.join(".git");
    let is_link = |place: &Path| there(place).map_or(true, |info| info.is_some_and(|info| info.is_symlink()));
    let smff = git.join("smff");
    is_link(&git) || git.is_dir() && (is_link(&smff) || there(&smff.join("create.json")).map_or(true, |info| info.is_some()))
}

impl Answers {
    /// Refuses what the step of a creation does not ask for, in the project and in the folder where it would run. It gives what that
    /// was decided with, which has to be the same in its turn.
    pub(super) fn gate(&self, name: &str, request: &Value, paths: &dyn Fn() -> OsString) -> Result<Option<Value>, Value> {
        let get = |field| text(request, field).unwrap_or_default();
        if ANY.contains(&name) || !self.pages.has("create") {
            return Ok(None);
        }
        let (root, mut found) = (get("project"), Vec::new());
        for folder in [Some(root), text(request, "folder").filter(|folder| *folder != root)].into_iter().flatten() {
            if !is_create(name) && !is_begun(&path(folder)) {
                continue;
            }
            let Some(said) = self.creation.read(&[folder.to_string()], true, &paths()).pop() else {
                if is_create(name) {
                    return Err(no("begun")); // it is no creation
                }
                continue;
            };
            let step = text(&said, "step").ok_or_else(|| no("unsure"))?;
            let is_open = !matches!(step, "done" | "ended");
            let can = said.get("can").and_then(Value::list).unwrap_or_default();
            if (is_create(name) || is_open) && !can.iter().any(|one| one.text() == Some(name)) {
                return Err(no(if said.get("strange").is_some_and(Value::is_true) { "strange" } else { "begun" }));
            }
            let digest = text(&said, "digest");
            if name == "create-agree" && digest != Some(get("digest")) {
                return Err(no("changed"));
            }
            if is_open && name.starts_with("order") {
                let texts = ["order", "change"].into_iter().filter_map(|kind| text(&said, kind));
                if !texts.into_iter().any(|own| !own.is_empty() && get("text").starts_with(own)) {
                    return Err(no("unasked"));
                }
                // Another page has gone on already.
                if name == "order-more" && self.last_order(root)?.as_deref() != Some(get("order")) {
                    return Err(no("changed"));
                }
            }
            found.push(dict!("folder" => folder, "step" => step, "digest" => digest));
        }
        Ok((!found.is_empty()).then_some(Value::List(found)))
    }

    fn last_order(&self, root: &str) -> Result<Option<String>, Value> {
        let all = Orders::of(&path(&self.shared(root)?)).and_then(|own| own.map_or(Ok(Vec::new()), |own| own.list()));
        Ok(all.map_err(|_| no("unsure"))?.last().map(|(id, _)| id.as_str().to_string()))
    }

    pub(super) fn created(&self, name: &str, request: &Value, build: &str, excluded: &Excluded) -> Result<Made, Value> {
        let get = |field| text(request, field).unwrap_or_default();
        let root = get("project");
        let exe = std::env::current_exe().map_err(|_| no("system"))?;
        let mut words = vec!["create".into(), format!("--root={build}")];
        match name {
            "create" => {
                if !is_usable(get("text")) {
                    return Err(no("value"));
                }
                // Only a place that the person saw free, while the same is said of it.
                let now = self.creation.look(root);
                let is_same = now.get("why") == Some(&Value::Null)
                    && text(&now, "folder") == Some(root)
                    && self.creation.offered(root).as_ref() == now.get("warn");
                if !is_same {
                    return Err(no("gone"));
                }
                words.extend([format!("--root={}", real(&self.projects.started)), format!("--folder={root}")]);
            }
            "create-agree" => {
                if !is_usable(get("by")) {
                    return Err(no("value"));
                }
                words.extend([format!("--agree={root}"), format!("--digest={}", get("digest")), format!("--by={}", get("by"))]);
            }
            "create-finish" => {
                if !get("clis").split(',').all(|cli| crate::hooks::CLIS.contains(&cli)) {
                    return Err(no("value"));
                }
                check_programs(root, build)?;
                words.extend([format!("--finish={root}"), format!("--clis={}", get("clis"))]);
            }
            _ => words.push(format!("--own={root}")),
        }
        let path = Some(from_os(&excluded.paths(&[])));
        Ok(Made { folder: "/".into(), program: Some(from_os(exe.as_os_str())), words, path, ..Made::default() })
    }
}

/// The names below a folder, but for its Git, with their modes.
fn files(folder: &Path) -> std::io::Result<Vec<(String, u32)>> {
    let (mut found, mut left) = (Vec::new(), vec![String::new()]);
    while let Some(here) = left.pop() {
        for one in folder.join(path(&here)).read_dir()? {
            let one = one?;
            let name = here.clone() + &from_os(&one.file_name());
            if !one.file_type()?.is_dir() {
                found.push((name, one.metadata()?.mode()));
            } else if name != ".git" {
                left.push(name + "/");
            }
        }
    }
    Ok(found)
}

/// Setting up runs what the project has, or the copy of one that was cut. An agent can write both, and the record too: each program,
/// script and hook has to be that of this SMFF, and the catalogue cannot name others.
fn check_programs(root: &str, build: &str) -> Result<(), Value> {
    let ready = join(root, READY);
    for folder in [root, &ready].into_iter().filter(|folder| *folder == root || is_there(folder)) {
        for (name, mode) in files(&path(folder)).map_err(|_| no("changed"))? {
            let (place, home) = (join(folder, &name), [folder.to_string()]);
            if name == MANIFEST {
                let said = load(&place, &home).map_err(|_| no("changed"))?;
                if ["quality_checks", "hooks"].iter().any(|key| said.get(key).is_some_and(Value::is_true)) {
                    return Err(no("changed"));
                }
            }
            let is_script = [".sh", ".so", ".dylib", ".py", ".pyc"].iter().any(|end| name.ends_with(end));
            if mode & 0o111 != 0 || is_script || name.starts_with("hooks/") {
                let own = read_bytes(&join(build, &name), LIST, &[build.to_string()]).map_err(|_| no("changed"))?;
                if !read_bytes(&place, LIST, &home).is_ok_and(|said| said == own) {
                    return Err(no("changed"));
                }
            }
        }
    }
    Ok(())
}

/// All that acts in one of these: the program, this SMFF, and what the project has.
pub(super) fn create_inputs(seal: &mut Seal, name: &str, root: &str, build: &str, made: &Made) -> Result<(), Value> {
    let exe = std::env::current_exe().ok().and_then(|exe| Print::of(&exe).ok()).ok_or_else(|| no("system"))?;
    seal.add(dict!("program" => format!("{exe:?}"), "path" => made.path.as_deref()));
    seal.folder(build)?;
    let (smff, here) = (path(build), path(root));
    for name in [".agents", INVENTORY] {
        seal.include(&smff.join(name))?;
    }
    if matches!(name, "create" | "create-finish") {
        for name in SOURCES {
            seal.include(&smff.join(name))?;
        }
        // The new project asks for the program of this source. What was built of it is not looked at.
        for one in smff.join("rs").read_dir().into_iter().flatten().flatten().filter(|one| one.file_name() != "target") {
            seal.include(&one.path())?;
        }
    }
    if name == "create" {
        seal.folder(root.rsplit_once('/').map_or("/", |(holder, _)| if holder.is_empty() { "/" } else { holder }))?;
        return if there(&here)?.is_some() { seal.folder(root) } else { Ok(()) };
    }
    seal.folder(root)?;
    seal.repository(&here, false)?;
    seal.include(&here.join(RECORD))?;
    if name == "create-agree" {
        return seal.include(&here.join("PROJECT.md"));
    }
    if name == "create-finish" {
        seal.include(&here.join(READY))?;
        let mut names: Vec<_> = here.read_dir().map_err(|_| no("gone"))?.flatten().map(|one| one.file_name()).collect();
        names.sort();
        for name in names.iter().filter(|name| *name != ".git") {
            seal.include(&here.join(name))?;
        }
    }
    Ok(())
}
