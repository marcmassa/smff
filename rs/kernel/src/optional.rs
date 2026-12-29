//! `optional.py`: the modules of SMFF, and whether one is installed. A module is installed when all its files are there.
//!
//! In Python `report` and `gate` also bring the code of the module. Here every unit is in the program, so a caller only asks:
//! `installed` for what it can do without, `gate` for a control that the project asked for.
use std::fs::{self, Metadata};
use std::io;
use std::path::{Component, Path, PathBuf};

use base::error::{Found, Trouble, wrong};
use base::json::Value;
use base::text::{from_os, path, quoted, shown};

use crate::python::{Broken, loads, os_error, read_text, repr, str_of};

pub const CATALOGUE: &str = ".agents/schemas/modules.json";
pub const FORMAT: i64 = 1;
/// In the command of a check: the unit `pace` says what they become.
pub const SELECTORS: [&str; 2] = ["{affected:cargo}", "{owners:cargo}"];
pub use base::files::MANIFEST;

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Module {
    pub name: String,
    pub purpose: String,
    /// Files, and folders with a `/` at the end.
    pub paths: Vec<String>,
    pub settings: Vec<String>,
    pub commands: Vec<String>,
    /// Those of `paths` that are told each event.
    pub listeners: Vec<String>,
    pub needs: Vec<String>,
}

/// In the order of the file.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Catalogue {
    pub modules: Vec<Module>,
    /// None in the first two releases with modules, which did not say it: nobody can tell what is on by them.
    pub on_by_default: Option<Vec<String>>,
}

impl Catalogue {
    pub fn get(&self, name: &str) -> Option<&Module> {
        self.modules.iter().find(|module| module.name == name)
    }

    pub fn names(&self) -> impl Iterator<Item = &str> {
        self.modules.iter().map(|module| module.name.as_str())
    }
}

/// All of the file is read first, so an entry of another shape is an error for every module. The Python finds it, and ends with a
/// traceback, only when it needs that entry.
pub fn catalogue(framework: &Path) -> Found<Catalogue> {
    let data = match read_text(&below(framework, &[CATALOGUE]).unwrap_or_default()) {
        Err(Trouble::Missing(_)) => {
            let place = below(framework, &[]).unwrap_or_default();
            let place = from_os(place.as_os_str());
            return wrong(format!("{place} has no {CATALOGUE}: it is from before the framework had modules"));
        }
        said => loads(&said?),
    };
    let data = data.or_else(|why| match why {
        Broken::Deep => wrong(format!("{CATALOGUE} is nested too deep")),
        Broken::Said(why) => wrong(why),
    })?;
    // What Python takes as equal to 1.
    if !matches!(data.get("format_version"), Some(Value::Int(FORMAT) | Value::Bool(true) | Value::Float(1.0))) {
        return wrong(format!("{CATALOGUE} must have format_version {FORMAT}"));
    }
    let Some(modules) = data.get("modules").and_then(Value::dict) else {
        return wrong(format!("{CATALOGUE} must have the object \"modules\""));
    };
    Ok(Catalogue {
        modules: modules.iter().map(|(name, entry)| module_of(name, entry)).collect::<Found<_>>()?,
        on_by_default: data.get("on_by_default").map(|said| texts(said, "on_by_default")).transpose()?,
    })
}

/// `_manifest`: that of a project, an empty dictionary when it has none. One that cannot be read is an error.
pub fn manifest(root: &Path) -> Found<Value> {
    let broken = |why: &str| wrong(format!("{MANIFEST} is not valid JSON: {why}"));
    let said = match read_text(&below(root, &[MANIFEST]).unwrap_or_default()) {
        Err(Trouble::Missing(_)) => return Ok(Value::Dict(Vec::new())),
        Err(Trouble::Other(why)) if why.starts_with("'utf-8' codec") => return broken(&why),
        said => said?,
    };
    match loads(&said) {
        Ok(found @ Value::Dict(_)) => Ok(found),
        Ok(_) => wrong(format!("{MANIFEST} must be an object")),
        Err(Broken::Deep) => wrong(format!("{MANIFEST} is nested too deep")),
        Err(Broken::Said(why)) if why.contains("UTF-8 BOM") => {
            broken("it starts with a byte order mark; save it as UTF-8 without BOM")
        }
        Err(Broken::Said(why)) => broken(&why),
    }
}

/// `_valid`: the names of a list, when they are different modules of the catalogue with those that they need. `place` is how
/// the error begins.
pub fn valid(names: &Value, catalogue: &Catalogue, place: &str) -> Found<Vec<String>> {
    let known = |name: &&Value| name.text().is_some_and(|name| catalogue.get(name).is_some());
    let problem = if let Some(names) = names.list() {
        let strange: Vec<String> = names.iter().filter(|name| !known(name)).map(repr).collect();
        let names: Vec<&str> = names.iter().filter_map(Value::text).collect();
        let alone = || -> Vec<String> {
            let entries = names.iter().filter_map(|name| catalogue.get(name));
            let pairs = entries.flat_map(|entry| entry.needs.iter().map(|need| (&entry.name, need)));
            pairs
                .filter(|(_, need)| !names.contains(&need.as_str()))
                .map(|(name, need)| format!("{} without {}, which it needs", quoted(name), quoted(need)))
                .collect()
        };
        if !strange.is_empty() {
            format!("names no module with {}", strange.join(", "))
        } else if names.iter().enumerate().any(|(place, name)| names[..place].contains(name)) {
            "repeats a module".into()
        } else {
            let alone = alone();
            if alone.is_empty() {
                return Ok(names.into_iter().map(String::from).collect());
            }
            format!("has {}", alone.join(", "))
        }
    } else {
        "is not a list".into()
    };
    wrong(format!("{place} {problem}; valid modules: {}", listed(catalogue)))
}

/// The modules that a project lists, by the catalogue of `framework`; None when it has no list, which is every one.
pub fn selection(root: &Path, framework: &Path) -> Found<Option<Vec<String>>> {
    let manifest = manifest(root)?;
    let Some(names) = manifest.get("modules") else { return Ok(None) };
    valid(names, &catalogue(framework)?, &format!("\"modules\" in {MANIFEST}")).map(Some)
}

/// The module of a path, however it is written; None is the core.
pub fn owner<'a>(relative: &str, catalogue: &'a Catalogue) -> Option<&'a str> {
    let mut named = normal(relative);
    if relative.ends_with('/') {
        named.push('/');
    }
    let has = |path: &String| if path.ends_with('/') { named.starts_with(path.as_str()) } else { named == *path };
    catalogue.modules.iter().find(|module| module.paths.iter().any(has)).map(|module| module.name.as_str())
}

/// The paths of a module that a checkout or a project lacks.
pub fn missing(root: &Path, module: &str) -> Found<Vec<String>> {
    lost(root, known(&catalogue(root)?, module)?)
}

pub fn installed(root: &Path, module: &str) -> Found<bool> {
    Ok(missing(root, module)?.is_empty())
}

/// An error, with what `what` needs and how to have it, when the module is not installed.
pub fn gate(root: &Path, module: &str, what: &str) -> Found<()> {
    require(root, known(&catalogue(root)?, module)?, what)
}

/// `_lacks`: `; missing files: ...` for a module that has only some of its files, else nothing.
pub fn lacks(root: &Path, module: &str) -> Found<String> {
    part(root, known(&catalogue(root)?, module)?)
}

/// The settings of a module that a project turns on.
pub fn settings_on(root: &Path, module: &str, framework: &Path) -> Found<Vec<String>> {
    let manifest = manifest(root)?;
    let catalogue = catalogue(framework)?;
    turned_on(&manifest, &catalogue, known(&catalogue, module)?)
}

/// The same, and each check that names one of `SELECTORS` when the module is the one that knows them.
pub fn needs(root: &Path, module: &str, framework: &Path) -> Found<Vec<String>> {
    let manifest = manifest(root)?;
    let catalogue = catalogue(framework)?;
    asked(&manifest, &catalogue, known(&catalogue, module)?)
}

/// An error for a list of modules that is wrong, or for what a project asks of a module that is not installed.
pub fn require_configured(root: &Path) -> Found<()> {
    selection(root, root)?;
    let (catalogue, manifest) = (catalogue(root)?, manifest(root)?);
    for module in &catalogue.modules {
        if let Some(first) = asked(&manifest, &catalogue, module)?.first() {
            require(root, module, first)?;
        }
    }
    Ok(())
}

/// An error when `name` is a command of a module that is not installed.
pub fn require_command(root: &Path, name: &str) -> Found<()> {
    let catalogue = catalogue(root)?;
    let mut with_it = catalogue.modules.iter().filter(|module| module.commands.iter().any(|command| command == name));
    with_it.try_for_each(|module| require(root, module, name))
}

fn module_of(name: &str, entry: &Value) -> Found<Module> {
    let of = |field: &str| format!("{field} of the module {}", quoted(name));
    let must = |field: &str| texts(entry.get(field).unwrap_or(&Value::Null), &of(field));
    let can = |field: &str| entry.get(field).map_or_else(|| Ok(Vec::new()), |said| texts(said, &of(field)));
    let Some(purpose) = entry.get("purpose").and_then(Value::text) else {
        return wrong(format!("{CATALOGUE}: {} is not a text", of("purpose")));
    };
    Ok(Module {
        name: name.into(),
        purpose: purpose.into(),
        paths: must("paths")?,
        settings: must("settings")?,
        commands: must("commands")?,
        listeners: can("listeners")?,
        needs: can("needs")?,
    })
}

fn texts(said: &Value, what: &str) -> Found<Vec<String>> {
    let found = said.list().and_then(|items| items.iter().map(|item| item.text().map(String::from)).collect());
    found.map_or_else(|| wrong(format!("{CATALOGUE}: {what} is not a list of texts")), Ok)
}

fn listed(catalogue: &Catalogue) -> String {
    catalogue.names().collect::<Vec<_>>().join(", ")
}

fn known<'a>(catalogue: &'a Catalogue, name: &str) -> Found<&'a Module> {
    let none = || wrong(format!("no module {}; valid modules: {}", quoted(name), listed(catalogue)));
    catalogue.get(name).map_or_else(none, Ok)
}

/// `posixpath.normpath`: by its words alone, for a file can be of a module and not be there.
fn normal(said: &str) -> String {
    let root = match said.len() - said.trim_start_matches('/').len() {
        0 => "",
        2 => "//",
        _ => "/",
    };
    let mut parts: Vec<&str> = Vec::new();
    for part in said.split('/').filter(|part| !matches!(*part, "" | ".")) {
        if part != ".." || root.is_empty() && parts.last().is_none_or(|last| *last == "..") {
            parts.push(part);
        } else {
            parts.pop();
        }
    }
    let found = format!("{root}{}", parts.join("/"));
    if found.is_empty() { ".".into() } else { found }
}

/// `Path(root) / part / ...`: without `.` nor repeated `/`, and from the last part that begins with `/`. None for a text with half
/// a character, which no path has.
pub(crate) fn below(root: &Path, parts: &[&str]) -> Option<PathBuf> {
    let mut all = root.to_path_buf();
    for part in parts {
        shown(part)?;
        all.push(path(part));
    }
    let all: PathBuf = all.components().filter(|part| *part != Component::CurDir).collect();
    Some(if all.as_os_str().is_empty() { ".".into() } else { all })
}

/// What `Path.is_file` and its like make of a look: nothing there, or an error when it could not be known.
pub(crate) fn there(look: io::Result<Metadata>, place: &Path) -> Found<Option<Metadata>> {
    use io::ErrorKind::{NotADirectory, NotFound};
    match look {
        Ok(found) => Ok(Some(found)),
        // One without a number is of a name with a NUL.
        Err(error) if error.raw_os_error().is_none_or(|number| number == rustix::io::Errno::LOOP.raw_os_error()) => Ok(None),
        Err(error) if matches!(error.kind(), NotFound | NotADirectory) => Ok(None),
        Err(error) => Err(os_error(&error, place)),
    }
}

/// An empty folder is not there: Git does not keep it.
fn lost(root: &Path, module: &Module) -> Found<Vec<String>> {
    let mut found = Vec::new();
    for said in &module.paths {
        let here = match below(root, &[said]) {
            None => false,
            Some(place) if said.ends_with('/') => {
                fs::read_dir(place).is_ok_and(|mut entries| entries.next().is_some_and(|entry| entry.is_ok()))
            }
            Some(place) => there(fs::metadata(&place), &place)?.is_some_and(|found| found.is_file()),
        };
        if !here {
            found.push(said.clone());
        }
    }
    Ok(found)
}

/// A folder does not say that the module is here: a project may keep files of its own in it.
fn part(root: &Path, module: &Module) -> Found<String> {
    let lost = lost(root, module)?;
    let partial = module.paths.iter().any(|path| !path.ends_with('/') && !lost.contains(path));
    Ok(if partial && !lost.is_empty() { format!("; missing files: {}", lost.join(", ")) } else { String::new() })
}

/// When the list of the project leaves the module out, naming it there brings its files with the next update. In any other project
/// they are missing: a list would not restore them, and one with this name alone would take the other modules out.
fn require(root: &Path, module: &Module, what: &str) -> Found<()> {
    if lost(root, module)?.is_empty() {
        return Ok(());
    }
    let manifest = manifest(root).unwrap_or(Value::Null); // not the place to refuse it
    let names = manifest.get("modules").and_then(Value::list);
    let remedy = if names.is_some_and(|names| !names.iter().any(|name| name.text() == Some(&module.name))) {
        format!("add it to \"modules\" in {MANIFEST} and run update-plan from the SMFF checkout")
    } else {
        "in the SMFF checkout run update-plan <project>, then update-apply for the files it adds and update-accept for its \
         conflicts, or restore them from git"
            .into()
    };
    let (name, part) = (quoted(&module.name), part(root, module)?);
    wrong(format!("{what} needs the module {name}, which is not installed: {remedy}{part}"))
}

/// Whether a manifest turns a setting on, as the code that reads it decides.
fn is_on(manifest: &Value, setting: &str, default: bool) -> bool {
    let (holders, name) = setting.rsplit_once('.').map_or((None, setting), |(holders, name)| (Some(holders), name));
    let mut value = manifest;
    for holder in holders.into_iter().flat_map(|holders| holders.split('.')) {
        value = value.get(holder).unwrap_or(&Value::Null);
        if value.dict().is_none() {
            return value.is_true();
        }
    }
    match value.get(name) {
        None => default,
        // An object counts by its members: `"telemetry": {"posthog": {}}` is on, and with null it is off.
        Some(Value::Dict(members)) => members.iter().any(|(_, member)| member.is_true() || member.dict().is_some()),
        Some(value) => value.is_true(),
    }
}

fn turned_on(manifest: &Value, catalogue: &Catalogue, module: &Module) -> Found<Vec<String>> {
    if module.settings.is_empty() {
        return Ok(Vec::new());
    }
    let Some(defaults) = &catalogue.on_by_default else {
        return wrong(format!("{CATALOGUE} has no \"on_by_default\", so what is on cannot be known"));
    };
    Ok(module.settings.iter().filter(|setting| is_on(manifest, setting, defaults.contains(setting))).cloned().collect())
}

fn asked(manifest: &Value, catalogue: &Catalogue, module: &Module) -> Found<Vec<String>> {
    let mut found = turned_on(manifest, catalogue, module)?;
    if !module.paths.iter().any(|path| path == ".agents/lib/affected.py") {
        return Ok(found);
    }
    for check in manifest.get("quality_checks").and_then(Value::list).unwrap_or_default() {
        for part in check.get("command").and_then(Value::list).unwrap_or_default().iter().filter_map(Value::text) {
            if SELECTORS.contains(&part) {
                found.push(format!("{}: {part}", str_of(check.get("id").unwrap_or(&Value::Null))));
            }
        }
    }
    Ok(found)
}

#[cfg(test)]
#[path = "../tests/unit/optional.rs"]
mod tests;
