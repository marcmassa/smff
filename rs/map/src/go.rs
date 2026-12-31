//! `go.mod`, and what the code of Go says that no other file does: which modules it uses and whether it is a program.
use std::collections::{HashMap, HashSet};

use crate::names::serves;
use crate::{Kind, Piece, READ, Work, called, folder_of, resolve};

pub(crate) fn read(work: &mut Work, files: &[&str]) {
    let mut modules = HashMap::new();
    let mut uses = HashSet::new();
    let mut pieces: HashMap<&str, Piece> = HashMap::new();
    for file in files {
        let Some(said) = work.text(file) else { continue };
        let folder = folder_of(file);
        let mut name = None;
        let mut libraries = Vec::new();
        let mut block = String::new();
        for line in said.lines() {
            let line = line.split("//").next().unwrap_or_default().trim();
            let mut words = line.split_whitespace().map(|word| word.trim_matches('"'));
            let order = if block.is_empty() { words.next().unwrap_or_default().to_owned() } else { block.clone() };
            if line == ")" {
                block.clear();
            } else if line.ends_with('(') {
                block = order.trim_end_matches('(').into();
            } else if order == "module" {
                name = words.next();
            } else if order == "require" {
                libraries.extend(words.next().map(str::to_owned));
            } else if order == "replace"
                && let Some(to) = words.skip_while(|word| *word != "=>").nth(1).filter(|to| to.starts_with('.'))
            {
                uses.extend(resolve(folder, to).map(|to| (folder, to)));
            }
        }
        let Some(name) = name else {
            work.problem(file, "broken", "");
            continue;
        };
        modules.insert(name.to_owned(), folder);
        let own = name.rsplit('/').find(|part| !(part.starts_with('v') && part[1..].parse::<u32>().is_ok()));
        let mut piece = Piece::new(folder, &called(work, folder, own), Kind::Module, "Go");
        piece.serves = libraries.iter().any(|one| serves(one));
        piece.libraries.extend(libraries);
        pieces.insert(folder, piece);
    }
    if pieces.is_empty() {
        return;
    }
    let project = work.project;
    let code =
        project.files.iter().filter(|file| file.ends_with(".go") && !file.ends_with("_test.go") && !crate::names::aside(file));
    for (count, file) in code.enumerate() {
        if count == READ {
            work.problem("", "many", "*.go");
            break;
        }
        let mut folder = folder_of(file);
        while !pieces.contains_key(folder) && folder != "." {
            folder = folder_of(folder);
        }
        let Some(piece) = pieces.get_mut(folder) else { continue };
        // A file of code declares no piece: one that cannot be read is not named.
        let Ok(said) = (project.read)(file) else { continue };
        let said = String::from_utf8_lossy(&said);
        if said.lines().any(|line| line.split("//").next().unwrap_or_default().trim() == "package main") {
            piece.kind = Kind::App;
        }
        piece.serves |= said.contains("http.ListenAndServe") || said.contains("http.Server{");
        for name in imports(&said) {
            let mut at = name;
            while !modules.contains_key(at) && at.contains('/') {
                at = folder_of(at);
            }
            uses.extend(modules.get(at).filter(|to| **to != folder).map(|to| (folder, (*to).to_owned())));
        }
    }
    for piece in pieces.into_values() {
        work.add(piece);
    }
    for (from, to) in uses {
        work.uses(from, &to, true);
    }
}

fn imports(said: &str) -> impl Iterator<Item = &str> {
    let mut block = false;
    said.lines().map(str::trim).take_while(|line| !line.starts_with("func ")).filter_map(move |line| {
        let named = line.strip_prefix("import ");
        block = named.map_or(block && line != ")", |rest| rest.trim_start().starts_with('('));
        (block || named.is_some()).then(|| line.split('"').nth(1)).flatten()
    })
}
