//! `map` of `.agents/agentic.json`: what a project says of itself wins over what was read.
use base::files::MANIFEST;
use base::json::Value;

use crate::shape::{join, settle};
use crate::{KINDS, Kind, NAME, Piece, Work, called, resolve};

pub(crate) fn apply(work: &mut Work) {
    let Some(map) = work.project.map else { return };
    let Some(parts) = map.dict() else { return wrong(work, "") };
    for (name, _) in parts.iter().filter(|(name, _)| !["names", "kinds", "groups", "uses", "hide"].contains(&name.as_str())) {
        wrong(work, name);
    }
    for (place, said) in list(work, map, "hide").iter().enumerate() {
        let ids = said.text().and_then(place_of).map(|path| under(work, &path)).unwrap_or_default();
        if ids.is_empty() {
            wrong(work, &format!("hide[{place}]"));
        }
        for id in ids {
            work.pieces.remove(&id);
        }
    }
    work.uses.retain(|(from, to), _| work.pieces.contains_key(from) && work.pieces.contains_key(to));

    let names = table(work, map, "names").iter().map(|(path, said)| ("names", path, said));
    let kinds: Vec<_> = table(work, map, "kinds").iter().map(|(path, said)| ("kinds", path, said)).collect();
    let mut later = Vec::new();
    for (part, path, said) in names.chain(kinds) {
        let wish = if part == "names" { name(said).map(Wish::Name) } else { kind(said).map(Wish::Kind) };
        match (wish, place_of(path)) {
            (Some(wish), Some(at)) if work.pieces.contains_key(&at) => set(work, &at, wish),
            (Some(wish), Some(at)) => later.push((format!("{part}.{path}"), at, wish)),
            _ => wrong(work, &format!("{part}.{path}")),
        }
    }
    for (group, said) in table(work, map, "groups") {
        let mut ids = Vec::new();
        let called = name(&Value::Text(group.clone()));
        let mut first = None;
        for (place, one) in said.list().unwrap_or_default().iter().enumerate() {
            let path = one.text().and_then(place_of);
            let found = path.as_deref().map(|path| found(work, path)).unwrap_or_default();
            if found.is_empty() {
                wrong(work, &format!("groups.{group}[{place}]"));
            } else {
                first = first.or(path);
            }
            ids.extend(found.into_iter().filter(|id| !id.starts_with("group:")));
        }
        ids.sort();
        ids.dedup();
        match called.filter(|_| !ids.is_empty()) {
            Some(name) => {
                let id = format!("group:{name}");
                join(
                    work,
                    &id,
                    &name,
                    &ids,
                    first
                        .as_deref()
                        .filter(|path| *path == "." || work.project.files.iter().any(|file| crate::below(file, path).is_some())),
                );
                fix(work, &id);
            }
            None => wrong(work, &format!("groups.{group}")),
        }
    }
    // A folder of several pieces with a name, or a kind, is one piece.
    for (what, at, wish) in later {
        let ids = if work.pieces.contains_key(&at) { vec![at.clone()] } else { found(work, &at) };
        if ids.is_empty() {
            wrong(work, &what);
            continue;
        }
        if ids != [at.clone()] {
            let name = called(work, &at, None);
            join(work, &at, &name, &ids, Some(&at));
        }
        set(work, &at, wish);
    }
    settle(work);
    for (place, said) in list(work, map, "uses").iter().enumerate() {
        let ends = said.list().filter(|ends| ends.len() == 2).unwrap_or_default();
        let ids: Vec<String> = ends.iter().filter_map(|end| owner(work, &place_of(end.text()?)?)).collect();
        match &ids[..] {
            [from, to] if from != to => work.uses(from, to, true),
            _ => wrong(work, &format!("uses[{place}]")),
        }
    }
}

enum Wish {
    Name(String),
    Kind(Kind),
}

fn set(work: &mut Work, id: &str, wish: Wish) {
    if let Some(piece) = work.pieces.get_mut(id) {
        match wish {
            Wish::Name(name) => {
                if let [one] = &mut piece.members[..] {
                    one.name.clone_from(&name);
                }
                piece.name = name;
            }
            Wish::Kind(kind) => piece.kind = kind,
        }
    }
    fix(work, id);
}

fn fix(work: &mut Work, id: &str) {
    if let Some(piece) = work.pieces.get_mut(id) {
        piece.fixed = true;
    }
}

fn wrong(work: &mut Work, what: &str) {
    let what = if what.is_empty() { "map".into() } else { format!("map.{what}") };
    work.problem(MANIFEST, "value", &what);
}

fn table<'a>(work: &mut Work, map: &'a Value, name: &str) -> &'a [(String, Value)] {
    let said = map.get(name);
    if said.is_some_and(|said| said.dict().is_none()) {
        wrong(work, name);
    }
    said.and_then(Value::dict).unwrap_or_default()
}

fn list<'a>(work: &mut Work, map: &'a Value, name: &str) -> &'a [Value] {
    let said = map.get(name);
    if said.is_some_and(|said| said.list().is_none()) {
        wrong(work, name);
    }
    said.and_then(Value::list).unwrap_or_default()
}

fn name(said: &Value) -> Option<String> {
    base::text::word_of(said.text()?, NAME)
}

fn kind(said: &Value) -> Option<Kind> {
    let word = said.text()?;
    KINDS.iter().find(|(one, _)| *one == word).map(|(_, kind)| *kind)
}

/// The id of a piece: its folder, or the name of one that has none.
fn place_of(said: &str) -> Option<String> {
    if ["store:", "service:", "group:"].iter().any(|one| said.starts_with(one)) { Some(said.into()) } else { resolve(".", said) }
}

/// A piece and those that are below it.
fn under(work: &Work, path: &str) -> Vec<String> {
    let all = work.pieces.keys().filter(|id| *id == path || path != "." && crate::below(id, path).is_some());
    all.cloned().collect()
}

/// The same, and a folder where nothing was declared is a new piece.
fn found(work: &mut Work, path: &str) -> Vec<String> {
    let ids = under(work, path);
    let member = || work.pieces.values().any(|piece| piece.members.iter().any(|one| one.path == path));
    if !ids.is_empty() || !(path == "." || work.folders.contains(path)) || member() {
        return ids;
    }
    let tech = tech(work, path);
    let name = called(work, path, None);
    work.add(Piece::new(path, &name, Kind::Module, tech));
    vec![path.into()]
}

/// The language that most files of a folder have.
fn tech(work: &Work, path: &str) -> &'static str {
    const ENDS: [(&str, &str); 16] = [
        (".rs", "Rust"),
        (".ts", "TypeScript"),
        (".tsx", "TypeScript"),
        (".js", "JavaScript"),
        (".py", "Python"),
        (".go", "Go"),
        (".java", "Java"),
        (".kt", "Kotlin"),
        (".rb", "Ruby"),
        (".php", "PHP"),
        (".cs", "C#"),
        (".swift", "Swift"),
        (".c", "C"),
        (".cpp", "C++"),
        (".ex", "Elixir"),
        (".sh", "Shell"),
    ];
    let mut counts = [0; ENDS.len()];
    for file in work.project.files.iter().filter(|file| crate::below(file, path).is_some()) {
        if let Some(place) = ENDS.iter().position(|(end, _)| file.ends_with(end)) {
            counts[place] += 1;
        }
    }
    let most = counts.iter().zip(ENDS).filter(|(count, _)| **count > 0).max_by_key(|(count, _)| **count);
    most.map_or("", |(_, (_, tech))| tech)
}

/// The piece where a folder is.
fn owner(work: &Work, path: &str) -> Option<String> {
    if work.pieces.contains_key(path) {
        return Some(path.into());
    }
    let holds = |folder: &str| folder == path || crate::below(path, folder).is_some();
    let all = work.pieces.values().flat_map(|piece| piece.members.iter().map(move |one| (one.path.as_str(), piece)));
    let there = path == "." || work.folders.contains(path) || work.files.contains(path);
    let known = all.filter(|(folder, _)| there && !folder.is_empty() && holds(folder)).max_by_key(|(folder, _)| folder.len());
    known.map(|(_, piece)| piece.id.clone())
}
