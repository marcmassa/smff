//! `pyproject.toml` and `requirements.txt`.
use std::collections::{BTreeMap, HashMap, HashSet};

use crate::names::serves;
use crate::toml::{self, Table, Toml};
use crate::{Kind, Piece, Work, called, folder_of, resolve};

#[derive(Default)]
struct Found {
    name: Option<String>,
    /// The libraries, and the folders of those that are in the project.
    libraries: Vec<String>,
    folders: Vec<String>,
    /// Those that another package of the workspace is.
    near: Vec<String>,
}

pub(crate) fn read(work: &mut Work, projects: &[&str], lists: &[&str]) {
    let mut found: BTreeMap<&str, Found> = BTreeMap::new();
    for file in projects {
        let Some(said) = work.text(file) else { continue };
        match toml::parse(&said) {
            Some(table) => {
                // Many only have the settings of a tool.
                if let Some(one) = project(&table, folder_of(file)) {
                    found.insert(folder_of(file), one);
                }
            }
            None => work.problem(file, "broken", ""),
        }
    }
    for file in lists.iter().filter(|file| !file.split('/').any(|one| one == "docs")) {
        let Some(said) = work.text(file) else { continue };
        let folder = folder_of(file);
        let one = found.entry(folder).or_default();
        for line in said.lines() {
            requirement(line, folder, one);
        }
    }
    let names: HashMap<String, &str> =
        found.iter().filter_map(|(folder, one)| Some((plain(one.name.as_deref()?), *folder))).collect();
    let mut uses = Vec::new();
    for (&folder, one) in &found {
        let mut piece = Piece::new(folder, &called(work, folder, one.name.as_deref()), Kind::App, "Python");
        piece.libraries.extend(one.libraries.iter().cloned());
        piece.serves = one.libraries.iter().any(|one| serves(one));
        work.add(piece);
        let near = one.near.iter().filter_map(|name| names.get(name)).map(|to| (*to).to_owned());
        uses.extend(one.folders.iter().cloned().chain(near).filter(|to| to != folder).map(|to| (folder, to)));
    }
    // One that another has as its library is no application.
    let libraries: HashSet<&str> = uses.iter().map(|(_, to)| to.as_str()).collect();
    for (id, piece) in &mut work.pieces {
        if libraries.contains(id.as_str()) && piece.tech == "Python" && !piece.serves {
            piece.kind = Kind::Module;
        }
    }
    for (from, to) in &uses {
        work.uses(from, to, true);
    }
}

fn project(table: &Table, folder: &str) -> Option<Found> {
    let (project, poetry) = (toml::at(table, &["project"]), toml::at(table, &["tool", "poetry"]));
    let mut found = Found { name: project.or(poetry)?.get("name").and_then(Toml::text).map(str::to_owned), ..Found::default() };
    let said = project.and_then(|one| one.get("dependencies")).into_iter().flat_map(Toml::list);
    let more = project.and_then(|one| toml::at(one, &["optional-dependencies"])).into_iter().flat_map(|all| all.values());
    for one in said.chain(more.flat_map(Toml::list)).filter_map(Toml::text) {
        requirement(one, folder, &mut found);
    }
    let sources = toml::at(table, &["tool", "uv", "sources"]);
    for (name, said) in [sources, poetry.and_then(|one| toml::at(one, &["dependencies"]))].into_iter().flatten().flatten() {
        found.libraries.push(plain(name));
        found.folders.extend(said.get("path").and_then(Toml::text).and_then(|path| resolve(folder, path)));
        if said.get("workspace") == Some(&Toml::Bool(true)) {
            found.near.push(plain(name));
        }
    }
    Some(found)
}

/// A line of what is required: a library, or a folder of the project.
fn requirement(line: &str, folder: &str, found: &mut Found) {
    let line = line.split(" #").next().unwrap_or_default().trim();
    let said = ["-e ", "--editable ", "--editable="].iter().find_map(|word| line.strip_prefix(word)).unwrap_or(line).trim();
    let place =
        said.split_once("file:").map(|(_, path)| path).or_else(|| (said.starts_with('.') || said != line).then_some(said));
    if let Some(place) = place {
        let place = place.split(['[', ';']).next().unwrap_or_default().trim();
        found.folders.extend(resolve(folder, place));
        return;
    }
    let long = said.find(|one: char| !one.is_ascii_alphanumeric() && !"-_.".contains(one)).unwrap_or(said.len());
    if long > 0 && !said.starts_with('-') {
        found.libraries.push(plain(&said[..long]));
    }
}

/// Two ways to write the name of a package are the same package.
fn plain(name: &str) -> String {
    name.to_ascii_lowercase().replace(['_', '.'], "-")
}
