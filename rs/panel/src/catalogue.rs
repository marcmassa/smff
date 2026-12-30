//! The core and the modules of the framework, from the catalogue of a checkout, and which of them each project has. A module
//! that is added to the catalogue is here without a change in this file.
use std::fs;

use crate::files::{LIST, MANIFEST, is_file, is_folder, is_link, join, read_bytes, real};
use crate::inventory::{INVENTORY, files_of};
use crate::json::{Json, Object, Value};
use crate::record::record;
use crate::text::{from_os, path};
use crate::trouble::{Found, Trouble, wrong};

pub use kernel::optional::{self, CATALOGUE};
/// Of a checkout, what the framework is made of.
const FOLDERS: [&str; 4] = [".agents", ".githooks", "docs", "hooks"];
const FILES: [&str; 2] = ["AGENTS.md", "check.sh"];
const SKIPPED: [&str; 4] = [".git", ".harness", "__pycache__", "node_modules"];

/// A module, with its entry of the catalogue.
#[derive(Clone, Debug)]
pub struct Module {
    pub name: String,
    /// Exact paths, or `folder/`.
    pub paths: Vec<String>,
    pub(crate) settings: Vec<(String, bool)>,
    pub(crate) needs: Vec<String>,
    pub(crate) entry: Value,
}

/// The modules, in the order in which a checkout or a release declares them.
pub fn catalogue(root: &str) -> Found<Vec<Module>> {
    let said = match read_bytes(&join(root, CATALOGUE), LIST, &[real(root)]) {
        Err(Trouble::Missing(_)) => {
            return wrong(format!("{root} has no {CATALOGUE}: it is from before the framework had modules"));
        }
        said => crate::values::document(&said?).map_err(Trouble::Other)?,
    };
    if said.get("format_version") != Some(&Value::Int(1)) {
        return wrong(format!("{CATALOGUE} must have format_version 1"));
    }
    let modules = said.get("modules").and_then(Value::dict).unwrap_or_default();
    let defaults = said.get("on_by_default").and_then(Value::list).unwrap_or_default();
    let module = |(name, entry): &(String, Value)| {
        let strings = |key| {
            let items = entry.get(key).and_then(Value::list).unwrap_or_default();
            items.iter().filter_map(Value::text).map(str::to_string)
        };
        let settings = strings("settings")
            .map(|key| {
                let on = defaults.iter().any(|one| one.text() == Some(&key));
                (key, on)
            })
            .collect();
        Module {
            name: name.clone(),
            paths: strings("paths").collect(),
            settings,
            needs: strings("needs").collect(),
            entry: entry.clone(),
        }
    };
    Ok(modules.iter().map(module).collect())
}

/// Whether a project is of this version, whose commands are in the program. One of before has them in `.agents/lib/`. None: the module
/// is not in it.
pub(crate) fn of_program(root: &str, module: Option<&str>) -> Option<bool> {
    let said = crate::files::load(&join(root, CATALOGUE), &[real(root)]).unwrap_or(Value::Null);
    let is_new = said.get("gates") == Some(&Value::Int(1));
    let has = |module: &str| {
        let modules = catalogue(root).ok()?;
        let on = crate::inventory::selection(root, &modules).ok()?;
        let is_there = modules.iter().any(|one| one.name == module);
        (is_there && on.is_none_or(|on| on.iter().any(|one| one == module))).then_some(())
    };
    if let (true, Some(module)) = (is_new, module) {
        has(module)?;
    }
    Some(is_new)
}

/// The same modules for `kernel::optional`, which says what is wrong in a list of them and what a project asks of each one.
pub(crate) fn listed(modules: &[Module]) -> optional::Catalogue {
    let on = modules.iter().flat_map(|module| &module.settings).filter(|(_, on)| *on).map(|(name, _)| name.clone());
    let modules = modules.iter().map(|module| optional::Module {
        name: module.name.clone(),
        paths: module.paths.clone(),
        settings: module.settings.iter().map(|(name, _)| name.clone()).collect(),
        needs: module.needs.clone(),
        ..Default::default()
    });
    optional::Catalogue { modules: modules.collect(), on_by_default: Some(on.collect()) }
}

/// The module that a path is of; None: the core.
pub fn owner<'a>(relative: &str, modules: &'a [Module]) -> Option<&'a Module> {
    let holds = |path: &String| if path.ends_with('/') { relative.starts_with(path.as_str()) } else { relative == path };
    modules.iter().find(|module| module.paths.iter().any(holds))
}

/// The files below a folder, each one from there; a link is never of the framework.
fn payload(top: &str, inner: &str, found: &mut Vec<String>) {
    let Ok(entries) = fs::read_dir(path(&join(top, inner))) else { return };
    for name in entries.flatten().map(|entry| from_os(&entry.file_name())) {
        let relative = join(inner, &name);
        let there = join(top, &relative);
        if is_link(&there) {
            continue;
        }
        if is_folder(&there) {
            if !SKIPPED.contains(&name.as_str()) {
                payload(top, &relative, found);
            }
        } else if is_file(&there) && !name.ends_with(".pyc") {
            found.push(relative);
        }
    }
}

/// The paths of the framework: those of its record where it was installed, and those of the folders in its origin.
fn files(root: &str) -> Found<Vec<String>> {
    if is_file(&join(root, INVENTORY)) {
        return Ok(files_of(root, root)?.unwrap_or_default());
    }
    let mut found: Vec<String> = FILES.map(str::to_string).into();
    for folder in FOLDERS {
        let mut inner = Vec::new();
        payload(&join(root, folder), "", &mut inner);
        inner.sort_unstable();
        inner.retain(|path| !(folder == ".agents" && path.starts_with("skills/") && path.matches('/').count() > 1)); // of others
        found.extend(inner.into_iter().map(|path| format!("{folder}/{path}")));
    }
    Ok(found)
}

record! {
    Part { name: String, size: u64, files: usize }
}

record! {
    /// The parts of the core are its folders, the largest first.
    Core { size: u64, files: usize, parts: Vec<Part> }
}

/// A module with the size of its files.
pub struct Sized(Module, u64, usize);

impl Json for Sized {
    fn write(&self, out: &mut String) {
        let mut object = Object::new(out);
        for name in ["purpose", "commands", "settings"] {
            object.put(name, &self.0.entry.get(name));
        }
        object.put("name", &self.0.name).put("size", &self.1).put("files", &self.2);
        object.end();
    }
}

/// The framework of a checkout, with sizes in bytes.
pub fn drawn(root: &str) -> Found<(Core, Vec<Sized>)> {
    let modules = catalogue(root)?;
    let mut sizes: Vec<(u64, usize)> = vec![(0, 0); modules.len()];
    let mut parts: Vec<Part> = Vec::new();
    for relative in files(root)? {
        let Ok(size) = fs::metadata(path(&join(root, &relative))).map(|said| said.len()) else { continue };
        if let Some(place) = owner(&relative, &modules).and_then(|own| modules.iter().position(|one| one.name == own.name)) {
            sizes[place] = (sizes[place].0 + size, sizes[place].1 + 1);
            continue;
        }
        let folders: Vec<&str> = relative.split('/').collect();
        let deep = if relative.starts_with(".agents/") { 2 } else { 1 };
        let name = folders[..deep.min(folders.len() - 1)].join("/");
        let name = if name.is_empty() { ".".into() } else { name };
        match parts.iter_mut().find(|part| part.name == name) {
            Some(part) => (part.size, part.files) = (part.size + size, part.files + 1),
            None => parts.push(Part { name, size, files: 1 }),
        }
    }
    parts.sort_by_key(|part| std::cmp::Reverse(part.size));
    let core = Core { size: parts.iter().map(|one| one.size).sum(), files: parts.iter().map(|one| one.files).sum(), parts };
    Ok((core, modules.into_iter().zip(sizes).map(|(module, (size, files))| Sized(module, size, files)).collect()))
}

/// Whether a path of a module is in a project. An empty folder is not there: Git does not keep it.
fn is_there(place: &str) -> bool {
    if place.ends_with('/') { fs::read_dir(path(place)).is_ok_and(|mut inner| inner.next().is_some()) } else { is_file(place) }
}

/// Of each module, how many of its paths a project has, and how many there are.
pub struct Present(pub(crate) Vec<(String, [usize; 2])>);

impl Json for Present {
    fn write(&self, out: &mut String) {
        let mut object = Object::new(out);
        self.0.iter().for_each(|(name, counts)| {
            object.put(name, &counts[..]);
        });
        object.end();
    }
}

/// None for a folder without the framework.
pub fn present(project: &str, modules: &[Module]) -> Option<Present> {
    let count = |module: &Module| module.paths.iter().filter(|path| is_there(&join(project, path))).count();
    let each = modules.iter().map(|module| (module.name.clone(), [count(module), module.paths.len()]));
    is_file(&join(project, MANIFEST)).then(|| Present(each.collect()))
}
