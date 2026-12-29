//! Which phases of a `tasks.md` are complete, and where its feature is built. Then, what to declare for the stack of a project.
use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};

use base::chars::{digit, is_space};
use base::error::{Found, Trouble, wrong};
use base::files::{LIST, real};
use base::json::{Value, parse, parse_bytes};
use base::text::{from_os, lines, path, quoted};
use kernel::git_state::{Env, git_as};
use kernel::python::{os_error, str_of};
use kernel::safe_fs::{self, Name};
use kernel::{look, optional, spec_paths};

use crate::{Check, Judge, cache, inputs, quality, records};

const PHASES: &str = ".harness/phase-state.json";

/// The folder of a spec when a path is that of its `tasks.md`.
pub fn folder(relative: &str) -> Option<&str> {
    let of = |base: &&str| relative.strip_prefix(base)?.strip_prefix('/')?.strip_suffix("/tasks.md");
    spec_paths::SPEC_BASES.iter().find_map(of).filter(|name| !name.is_empty() && !name.contains('/'))
}

fn heading(line: &str) -> Option<&str> {
    let rest = line.trim_start_matches('#');
    let title = rest.trim_matches(is_space);
    ((1..=6).contains(&(line.len() - rest.len())) && rest.starts_with(is_space) && !title.is_empty()).then_some(title)
}

// After the mark of an item of a list, which a number can be.
fn item(line: &str) -> Option<&str> {
    let line = line.trim_start_matches(is_space);
    let rest = line.strip_prefix(['-', '*', '+']).or_else(|| {
        let rest = line.trim_start_matches(|c| digit(c).is_some());
        rest.strip_prefix(['.', ')']).filter(|_| rest.len() < line.len())
    })?;
    Some(rest.trim_start_matches(is_space))
}

fn task(line: &str) -> Option<bool> {
    let rest = item(line)?.strip_prefix('[')?;
    let done = rest.starts_with(['x', 'X']);
    (done || rest.starts_with(' ')).then(|| rest[1..].strip_prefix(']')).flatten()?.starts_with(is_space).then_some(done)
}

/// The phases whose tasks are all ticked, in their order. One without tasks is not complete.
pub fn complete(text: &str) -> Found<Vec<String>> {
    let mut phases: Vec<(&str, bool)> = vec![];
    let mut title = None;
    for line in lines(text) {
        if let Some(name) = heading(line) {
            title = Some(name);
        } else if let (Some(done), Some(title)) = (task(line), title) {
            match phases.iter_mut().find(|(name, _)| *name == title) {
                Some((_, all)) => *all &= done,
                None => phases.push((title, done)),
            }
        }
    }
    // Without the end of its line, half a task would leave the others as the whole phase.
    if !text.ends_with('\n')
        && let Some(last) = lines(text).last()
        && item(last).is_some_and(|s| ["", "[", "[ ", "[x", "[X", "[ ]", "[x]", "[X]"].contains(&s))
    {
        return wrong(format!("tasks.md is cut: its last line is {}", quoted(last)));
    }
    Ok(phases.into_iter().filter(|(_, all)| *all).map(|(name, _)| name.into()).collect())
}

// What was said of before is only not to say it again: if it is lost, the checks run once more.
fn kept(root: &Path) -> Vec<(String, Value)> {
    state(root, PHASES).ok().flatten().unwrap_or_default()
}

/// A record of `.harness`. None when there is none.
pub(crate) fn state(root: &Path, name: &str) -> Found<Option<Vec<(String, Value)>>> {
    match safe_fs::read(root, &Name::new(name)?, Some(LIST))?.map(|bytes| parse_bytes(&bytes)) {
        None => Ok(None),
        Some(Some(Value::Dict(items))) => Ok(Some(items)),
        Some(_) => wrong(format!("{name} is not a JSON object")),
    }
}

/// The feature of a `tasks.md`, and its phases that are complete now and were not at the previous look. It is read in `tree`,
/// the worktree where it was edited; the look is kept in `home`. One that was deleted has none; one that is not seen, an error.
pub fn finished(home: &Judge, relative: &str, tree: &Path) -> Found<(String, Vec<String>)> {
    let root = home.root();
    let Some(folder) = folder(relative) else { return wrong(format!("{} is no tasks.md of a spec", quoted(relative))) };
    let features = spec_paths::load_features(root)?;
    let entry = spec_paths::feature_for_dir(&features, folder).and_then(|f| f.get("name")).and_then(Value::text);
    let feature = entry.unwrap_or(folder).to_owned();
    let _guard = cache::lock(home)?;
    let place = tree.join(path(relative));
    let Some(bytes) = look::read(&place, LIST)? else {
        return match look::entry(&place)? {
            None => Ok((feature, vec![])),
            Some(_) => wrong(format!("{relative} is a link to nothing")),
        };
    };
    let done = complete(&String::from_utf8_lossy(&bytes)).map_err(|e| Trouble::Other(format!("{relative}: {e}")))?;
    let mut state = kept(root);
    let before = state.iter().position(|(name, _)| *name == feature);
    let list = Value::List(done.iter().cloned().map(Value::Text).collect());
    let old = before.map(|at| state.remove(at).1);
    let known = |name: &String| old.as_ref().and_then(Value::list).is_some_and(|v| v.iter().any(|s| s.text() == Some(name)));
    let new = done.iter().filter(|name| !known(name)).cloned().collect();
    if old.as_ref() != Some(&list) {
        state.push((feature.clone(), list));
        cache::touch(home)?;
        said(root, state);
    }
    Ok((feature, new))
}

fn said(root: &Path, state: Vec<(String, Value)>) {
    if let Err(e) = Name::new(PHASES).and_then(|name| records::write(root, &name, &Value::Dict(state), true)) {
        quality::warn(format!("[WARN] could not save {PHASES}, so a phase can be checked again, or not: {e}"));
    }
}

/// These phases were said, and their checks did not run: the next look finds them again.
pub(crate) fn again(home: &Judge, feature: &str, phases: &[String]) -> Found<()> {
    let _guard = cache::held(home, || Ok(()))?;
    let mut state = kept(home.root());
    if let Some((_, Value::List(done))) = state.iter_mut().find(|(name, _)| name == feature) {
        done.retain(|name| !name.text().is_some_and(|name| phases.iter().any(|one| one == name)));
    }
    said(home.root(), state);
    Ok(())
}

pub(crate) fn resolved(place: &Path) -> PathBuf {
    path(&real(&from_os(place.as_os_str())))
}

// The project in each worktree, the top of this one, and its branch without `refs/heads/`. None outside of Git.
pub(crate) fn worktrees(root: &Path) -> Found<BTreeMap<PathBuf, (PathBuf, String)>> {
    let ask = |more: &[&str]| git_as(Env::Keep, root, &[&["worktree", "list", "--porcelain"], more].concat(), None, None);
    let (listed, end) = match ask(&["-z"]) {
        Ok(old) if old.code == 129 => (ask(&[]), '\n'), // before Git 2.36
        listed => (listed, '\0'),
    };
    let listed = match listed {
        Ok(listed) if listed.well() => listed.text(),
        Ok(_) | Err(Trouble::Missing(_)) if inputs::outside(root)? => return Ok(BTreeMap::new()),
        Ok(listed) => return wrong(format!("git worktree list: {}", String::from_utf8_lossy(&listed.errors).trim_end())),
        Err(e) => return Err(e),
    };
    // A project can be a folder of its repository: then it is that folder of each worktree.
    let part = git_as(Env::Keep, root, &["rev-parse", "--show-prefix"], None, None)?;
    if !part.well() {
        return wrong(format!("git rev-parse: {}", String::from_utf8_lossy(&part.errors).trim_end()));
    }
    let part = part.text();
    let part = part.trim_end_matches('\n').trim_end_matches('/');
    let mut trees = BTreeMap::new();
    let mut current = None;
    for line in listed.split(end) {
        if let Some(place) = line.strip_prefix("worktree ") {
            let top = resolved(&path(place));
            let place = if part.is_empty() { top.clone() } else { top.join(path(part)) };
            trees.insert(place.clone(), (top, String::new()));
            current = Some(place);
        } else if let (Some(name), Some(place)) = (line.strip_prefix("branch refs/heads/"), &current) {
            trees.entry(place.clone()).and_modify(|(_, branch)| *branch = name.into());
        }
    }
    Ok(trees)
}

/// The worktree that the work record of a feature names, or the only one with its branch, `<feature>` or `<anything>/<feature>`.
/// None if no worktree is, or several can be. A record that cannot be used is an error: another tree would be judged.
pub fn worktree(root: &Path, feature: &str) -> Found<Option<PathBuf>> {
    let trees = worktrees(root)?;
    let name = format!("progress/work/{feature}.json");
    if let Some(bytes) = look::read(&root.join(path(&name)), LIST)? {
        let Some(record @ Value::Dict(_)) = parse_bytes(&bytes) else { return wrong(format!("{name} is not a JSON object")) };
        if let Some(said) = record.get("worktree").and_then(Value::text).filter(|s| !s.is_empty()) {
            let place = resolved(&root.join(path(said)));
            if let Some((project, _)) = trees.iter().find(|(project, (top, _))| **project == place || *top == place) {
                return Ok(Some(project.clone()));
            }
        }
    }
    let of = |branch: &str| branch.strip_suffix(feature).is_some_and(|s| s.is_empty() || s.ends_with('/'));
    let mut found = trees.into_iter().filter(|(_, (_, branch))| of(branch)).map(|(place, _)| place);
    Ok(found.next().filter(|_| found.next().is_none()))
}

/// Where a phase completed in `tree` was built. The spec can stay in `root`: then it is the only other worktree that was
/// edited in the same call, or that of the feature.
pub fn workdir(root: &Path, tree: &Path, feature: &str, edited: &[PathBuf]) -> Found<PathBuf> {
    if tree != root {
        return Ok(tree.into());
    }
    let mut others = edited.iter().filter(|other| *other != root);
    if let (Some(one), None) = (others.next(), others.next()) {
        return Ok(one.clone());
    }
    Ok(worktree(root, feature)?.unwrap_or_else(|| root.into()))
}

const SUGGESTIONS: &str = r#"[
["Cargo.toml", [
 {"id": "lint-on-edit", "command": ["cargo", "clippy", "--quiet", "{owners:cargo}", "--all-targets", "--", "-D", "warnings"],
  "when": ["edit"], "paths": ["**/*.rs", "**/Cargo.toml"], "required": false, "worktrees": false},
 {"id": "unit-tests", "command": ["cargo", "test", "--quiet", "{affected:cargo}", "--lib", "--bins"],
  "when": ["phase"], "paths": ["**/*.rs", "**/Cargo.toml", "Cargo.lock"]},
 {"id": "tests", "command": ["cargo", "test", "--quiet", "{affected:cargo}"],
  "when": ["delivery", "full"], "paths": ["**/*.rs", "**/Cargo.toml", "Cargo.lock"]}]],
["pyproject.toml", [
 {"id": "lint-on-edit", "command": ["ruff", "check", "{file}"], "when": ["edit"], "paths": ["**/*.py"], "required": false},
 {"id": "unit-tests", "command": ["python3", "-m", "pytest", "-q", "-x", "-m", "not integration"],
  "when": ["phase"], "paths": ["**/*.py", "pyproject.toml"]}]],
["go.mod", [
 {"id": "lint-on-edit", "command": ["go", "vet", "./..."], "when": ["edit"], "paths": ["**/*.go"], "required": false},
 {"id": "unit-tests", "command": ["go", "test", "-short", "./..."], "when": ["phase"], "paths": ["**/*.go", "go.mod", "go.sum"]}]],
["package.json", [
 {"id": "lint-on-edit", "command": ["npx", "--no-install", "eslint", "{file}"], "when": ["edit"],
  "paths": ["**/*.ts", "**/*.tsx", "**/*.js", "**/*.jsx"], "required": false},
 {"id": "unit-tests", "command": ["npm", "test", "--silent"], "when": ["phase"],
  "paths": ["**/*.ts", "**/*.tsx", "**/*.js", "**/*.jsx", "package.json"]}]]]"#;

// The folders just under the root, also through a link.
#[expect(clippy::disallowed_methods, reason = "safe_fs::list needs a name under the root, and a link counts here")]
fn folders(root: &Path) -> Found<Vec<PathBuf>> {
    let failed = |e| os_error(&e, root);
    let entries = fs::read_dir(root).map_err(failed)?.collect::<std::io::Result<Vec<_>>>().map_err(failed)?;
    Ok(entries.iter().map(fs::DirEntry::path).filter(|p| !matches!(look::seen(p), Ok(Some(m)) if !m.is_dir())).collect())
}

fn has_library(root: &Path) -> Found<bool> {
    for name in inputs::project_files(root)?.iter().filter(|name| !name.split('/').any(|part| part == "target")) {
        let place = root.join(path(name));
        if !look::seen(&place)?.is_some_and(|m| m.is_file()) {
            continue;
        }
        if place.ends_with("src/lib.rs") {
            return Ok(true);
        }
        if place.ends_with("Cargo.toml")
            && look::read(&place, LIST)?.is_some_and(|text| text.windows(5).any(|part| part == b"[lib]"))
        {
            return Ok(true);
        }
    }
    Ok(false)
}

/// Checks to declare for the stack that is found. A folder that cannot be opened is named: what is in it is not suggested.
pub fn suggest(root: &Path) -> Found<Vec<Check>> {
    let mut found = vec![];
    let mut unseen = vec![];
    let folders = folders(root)?;
    let table = parse(SUGGESTIONS);
    for entry in table.as_ref().and_then(Value::list).unwrap_or_default() {
        let Some([Value::Text(marker), Value::List(checks)]) = entry.list() else { return wrong("invalid suggestions") };
        let mut here = look::seen(&root.join(marker))?.is_some_and(|m| m.is_file());
        for folder in &folders {
            match look::seen(&folder.join(marker)) {
                Ok(there) => here |= there.is_some(),
                Err(_) if unseen.contains(&folder) => (),
                Err(_) => unseen.push(folder),
            }
        }
        for check in checks.iter().filter(|_| here) {
            let mut check = check.clone();
            if let Value::Dict(fields) = &mut check
                && let Some((_, id)) = fields.iter_mut().find(|(key, _)| key == "id")
            {
                *id = Value::Text(format!("{}-{}", marker.split('.').next().unwrap_or_default().to_lowercase(), str_of(id)));
            }
            found.push(check);
        }
    }
    for folder in unseen {
        quality::warn(format!("[NOTE] could not look in {}", quoted(&from_os(folder.as_os_str()))));
    }
    let workspace = !optional::installed(root, "pace")?;
    let mut library = None;
    for check in &mut found {
        let Value::Dict(fields) = check else { continue };
        let Some((_, Value::List(command))) = fields.iter_mut().find(|(key, _)| key == "command") else { continue };
        let is = |part: &Value, word: &str| part.text() == Some(word);
        // Cargo refuses --lib when no package has a library. --tests also runs those of one that comes later.
        if command.iter().any(|part| is(part, "--lib")) {
            if library.is_none() {
                library = Some(has_library(root).unwrap_or_else(|e| {
                    quality::warn(format!("[NOTE] could not tell if a package has a library: {e}"));
                    false
                }));
            }
            if library == Some(false) {
                command.truncate(command.len() - 2);
                command.push(Value::Text("--tests".into()));
            }
        }
        // Without the module nobody says which packages: all of them.
        for part in command.iter_mut().filter(|part| workspace && optional::SELECTORS.iter().any(|s| is(part, s))) {
            *part = Value::Text("--workspace".into());
        }
    }
    Ok(found)
}
