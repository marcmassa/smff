//! `Cargo.toml` and `package.json`.
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};

use base::json::{self, Value};

use crate::names::{FRAMES, FRONTS, serves};
use crate::toml::{self, Table, Toml};
use crate::{Kind, Piece, Work, called, folder_of, inside, resolve};

pub(crate) fn cargo(work: &mut Work, files: &[&str]) {
    let mut found: BTreeMap<&str, Table> = BTreeMap::new();
    for file in files {
        let Some(said) = work.text(file) else { continue };
        match toml::parse(&said).filter(|one| one.contains_key("package") || one.contains_key("workspace")) {
            Some(table) => {
                found.insert(folder_of(file), table);
            }
            None => work.problem(file, "broken", ""),
        }
    }
    let mut uses = Vec::new();
    let (mut used, mut tried) = (HashSet::new(), HashSet::new());
    for (&folder, table) in &found {
        let Some(package) = table.get("package") else { continue };
        let binary = !table.get("bin").map_or(&[][..], Toml::list).is_empty()
            || work.files.contains(inside(folder, "src/main.rs").as_str())
            || work.folders.contains(inside(folder, "src/bin").as_str());
        let name = called(work, folder, package.get("name").and_then(Toml::text));
        let mut piece = Piece::new(folder, &name, if binary { Kind::App } else { Kind::Module }, "Rust");
        let shared = workspace(folder, &found);
        for (dependencies, trial) in tables(table) {
            for (name, said) in dependencies {
                let (from, said) = match (said.get("workspace"), shared) {
                    (Some(Toml::Bool(true)), Some((root, all))) => (root, all.get(name).unwrap_or(said)),
                    _ => (folder, said),
                };
                match said.get("path").and_then(Toml::text) {
                    Some(path) => {
                        let Some(to) = resolve(from, path) else { continue };
                        if trial {
                            tried.insert(to);
                        } else {
                            used.insert(to.clone());
                            uses.push((folder, to));
                        }
                    }
                    None if trial => (),
                    None => {
                        piece.libraries.insert(said.get("package").and_then(Toml::text).unwrap_or(name).into());
                    }
                }
            }
        }
        piece.serves = piece.libraries.iter().any(|one| serves(one));
        work.add(piece);
    }
    // A library that only tests use is of the tests.
    work.pieces.retain(|id, piece| piece.kind == Kind::App || used.contains(id) || !tried.contains(id));
    for (from, to) in uses {
        work.uses(from, &to, true);
    }
}

/// The tables of dependencies, and whether each one is only of the tests.
fn tables(table: &Table) -> Vec<(&Table, bool)> {
    let targets = table.get("target").and_then(Toml::table).into_iter().flat_map(|all| all.values()).filter_map(Toml::table);
    let mut found = Vec::new();
    for one in [table].into_iter().chain(targets) {
        for (name, trial) in [("dependencies", false), ("build-dependencies", false), ("dev-dependencies", true)] {
            found.extend(one.get(name).and_then(Toml::table).map(|all| (all, trial)));
        }
    }
    found
}

/// The nearest workspace, with what it lets its packages share.
fn workspace<'a>(folder: &str, found: &'a BTreeMap<&str, Table>) -> Option<(&'a str, &'a Table)> {
    let mut at = folder;
    loop {
        if let Some((root, table)) = found.get_key_value(at).filter(|(_, table)| table.contains_key("workspace")) {
            return Some((root, toml::at(table, &["workspace", "dependencies"])?));
        }
        if at == "." {
            return None;
        }
        at = folder_of(at);
    }
}

const DEPENDENCIES: [&str; 4] = ["dependencies", "devDependencies", "peerDependencies", "optionalDependencies"];

pub(crate) fn script(work: &mut Work, files: &[&str]) {
    let mut names = HashMap::new();
    let mut uses = Vec::new();
    for file in files {
        let Some(said) = work.text(file) else { continue };
        let Some(package) = json::parse(&said).filter(|one| one.dict().is_some()) else {
            work.problem(file, "broken", "");
            continue;
        };
        let folder = folder_of(file);
        let libraries: BTreeSet<String> = DEPENDENCIES
            .iter()
            .filter_map(|name| package.get(name)?.dict())
            .flat_map(|all| all.iter().map(|(name, _)| name.clone()))
            .collect();
        let name = package.get("name").and_then(Value::text);
        let frame = FRAMES.iter().find(|(library, _)| libraries.contains(*library)).map(|(_, tech)| *tech);
        let gathers = package.get("workspaces").is_some() || work.files.contains(inside(folder, "pnpm-workspace.yaml").as_str());
        // One that only says who its packages are, or how a folder is read, is no piece.
        if frame.is_none() && (gathers || name.is_none() && libraries.is_empty()) {
            continue;
        }
        let place = place(work, folder, files);
        let page = libraries.contains("vite") || FRONTS.contains(&crate::file_name(&place));
        let answers = libraries.iter().any(|one| serves(one));
        let kind = match frame {
            Some(_) => Kind::Ui,
            None if answers || package.get("bin").is_some() => Kind::App,
            None if page => Kind::Ui,
            None => Kind::Module,
        };
        let typed = libraries.contains("typescript") || work.files.contains(inside(folder, "tsconfig.json").as_str());
        let tech = frame.unwrap_or(if typed { "TypeScript" } else { "JavaScript" });
        let mut piece = Piece::new(&place, &called(work, &place, name), kind, tech);
        piece.serves = answers;
        uses.push((place.clone(), libraries.clone()));
        if let Some(name) = name {
            names.entry(name.to_owned()).or_insert(place);
        }
        piece.libraries = libraries;
        work.add(piece);
    }
    for (from, libraries) in uses {
        for to in libraries.iter().filter_map(|one| names.get(one)) {
            work.uses(&from, to, true);
        }
    }
}

/// The folder of a package. That of the root is often only of the page that is in a folder below.
fn place(work: &Work, folder: &str, files: &[&str]) -> String {
    let own = ["src", "app", "pages", "lib"].iter().any(|one| work.folders.contains(one))
        || ["index.html", "index.js", "index.ts"].iter().any(|one| work.files.contains(one));
    let front = || {
        FRONTS.iter().find(|one| work.folders.contains(**one) && !files.iter().any(|file| file.starts_with(&format!("{one}/"))))
    };
    if folder != "." || own { folder.into() } else { front().map_or_else(|| folder.into(), |one| (*one).into()) }
}
