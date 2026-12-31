//! What each piece has: its files, its last days and its place. And, of a path, the piece where it is.
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};

use base::digest::sha256;
use base::json::{Json, Value};
use base::text::clean_to;

use crate::columns::columns;
use crate::names::NOT_CODE;
use crate::shape::{Uses, reduce};
use crate::{DAYS, Kind, NAME, Piece, TEXT, Work, below, folder_of};

/// Seconds of a day.
const DAY: i64 = 86_400;
/// Folders of a piece that are told.
const INSIDE: usize = 12;
/// Paths that a pattern with braces can be.
const PATHS: usize = 200;
/// Characters and braces of a pattern. One with more is of nothing.
const LONG: usize = 1000;
const BRACES: usize = 8;

/// The answer, and whose each folder is.
pub struct Graph {
    answer: Value,
    folders: HashMap<String, String>,
}

impl Graph {
    pub fn answer(&self) -> &Value {
        &self.answer
    }

    /// The piece of a file, or of a folder.
    pub fn piece(&self, path: &str) -> Option<&str> {
        let mut at = path.trim_end_matches('/');
        loop {
            if let Some(id) = self.folders.get(at) {
                return Some(id);
            }
            if at == "." {
                return None;
            }
            at = folder_of(at);
            if at == "." && own(path).is_none() {
                return None;
            }
        }
    }

    /// The pieces of some files, each one once.
    pub fn pieces<'a>(&self, paths: impl IntoIterator<Item = &'a str>) -> BTreeSet<&str> {
        paths.into_iter().filter_map(|path| self.piece(path)).collect()
    }

    /// The pieces of what a phase owns: paths with `{a,b}` and `*`. A folder is also of the pieces that are below it.
    pub fn owned<'a>(&self, patterns: impl IntoIterator<Item = &'a str>) -> BTreeSet<&str> {
        let mut found = BTreeSet::new();
        for path in patterns.into_iter().flat_map(spread) {
            let (fixed, folder) = match path.split_once('*') {
                Some((before, _)) => (before.rsplit_once('/').map_or("", |(folder, _)| folder), before.ends_with('/')),
                None => (path.trim_end_matches('/'), path.ends_with('/')),
            };
            if fixed.is_empty() {
                continue;
            }
            found.extend(self.piece(fixed));
            if folder {
                found.extend(self.folders.iter().filter(|(one, _)| below(one, fixed).is_some()).map(|(_, id)| id.as_str()));
            }
        }
        found
    }
}

/// Each path that a pattern with braces is.
fn spread(pattern: &str) -> Vec<String> {
    let mut found = Vec::new();
    let fits = pattern.chars().nth(LONG).is_none() && pattern.matches('{').count() <= BRACES;
    let mut left = if fits { vec![pattern.to_owned()] } else { Vec::new() };
    while let Some(one) = left.pop() {
        let parts = one.split_once('{').and_then(|(before, rest)| Some((before, rest.split_once('}')?)));
        match parts {
            Some((before, (inner, after))) if found.len() + left.len() < PATHS => {
                left.extend(inner.split(',').take(PATHS).map(|part| format!("{before}{}{after}", part.trim())));
            }
            Some(_) => (),
            None => found.push(one),
        }
    }
    found
}

/// A file that the piece of the whole project counts as its own.
fn own(path: &str) -> Option<&str> {
    let first = path.split('/').next()?;
    (!NOT_CODE.contains(&first) && !(first.starts_with('.') && path != ".")).then_some(path)
}

#[derive(Default)]
struct Told {
    files: usize,
    inside: Vec<(String, usize)>,
    days: [usize; DAYS],
    last: Option<(i64, String)>,
}

pub(crate) fn graph(mut work: Work) -> Graph {
    let mut graph = Graph { answer: Value::Null, folders: HashMap::new() };
    for piece in work.pieces.values() {
        for path in piece.members.iter().map(|one| &one.path).filter(|path| !path.is_empty()) {
            graph.folders.insert(path.clone(), piece.id.clone());
        }
    }
    // The folder of several pieces is of them, but not what another one has in it.
    for piece in work.pieces.values().filter(|piece| piece.members.len() > 1) {
        if let Some(path) = &piece.path {
            graph.folders.entry(path.clone()).or_insert_with(|| piece.id.clone());
        }
    }
    let mut told = tell(&work, &graph);
    let same: Vec<(String, String)> = work
        .pieces
        .values()
        .filter(|piece| piece.members.is_empty())
        .filter_map(|piece| Some((piece.id.clone(), graph.piece(piece.path.as_deref()?)?.to_owned())))
        .collect();
    for (id, code) in same {
        if let Some(one) = told.get(&code) {
            let one = Told { files: one.files, inside: one.inside.clone(), days: one.days, last: one.last.clone() };
            told.insert(id, one);
        }
    }

    let pieces: Vec<&Piece> = work.pieces.values().collect();
    let place: HashMap<&str, usize> = pieces.iter().enumerate().map(|(place, piece)| (piece.id.as_str(), place)).collect();
    let (drawn, hidden) = reduce(std::mem::take(&mut work.uses), &place);
    let kinds: Vec<Kind> = pieces.iter().map(|piece| piece.kind).collect();
    let lines: Vec<(usize, usize)> = drawn.iter().map(|(from, to, _)| (place[from.as_str()], place[to.as_str()])).collect();
    let nothing = Told::default();
    let drawn_pieces =
        columns(&kinds, &lines).into_iter().enumerate().flat_map(|(column, all)| all.into_iter().map(move |one| (column, one)));
    let drawn_pieces =
        drawn_pieces.map(|(column, one)| write(pieces[one], column, told.get(&pieces[one].id).unwrap_or(&nothing))).collect();
    let mut seen = HashSet::new();
    let problems = work.problems.iter().filter(|one| seen.insert((&one.file, one.why, &one.what))).map(|one| {
        let mut said = vec![pair("file", text(&one.file)), pair("why", text(one.why))];
        if !one.what.is_empty() {
            said.push(pair("what", text(&one.what)));
        }
        Value::Dict(said)
    });
    let mut answer = vec![
        pair("pieces", Value::List(drawn_pieces)),
        pair("uses", connections(&drawn)),
        pair("hidden_uses", connections(&hidden)),
        pair("problems", Value::List(problems.collect())),
    ];
    let digest = sha256(Value::Dict(answer.clone()).to_json().as_bytes());
    answer.push(pair("digest", Value::Text(digest)));
    graph.answer = Value::Dict(answer);
    graph
}

fn tell(work: &Work, graph: &Graph) -> BTreeMap<String, Told> {
    let mut told: BTreeMap<String, Told> = BTreeMap::new();
    let mut own: HashMap<&str, Vec<&str>> = HashMap::new();
    for file in work.project.files {
        if let Some(id) = graph.piece(file) {
            own.entry(id).or_default().push(file);
        }
    }
    for (id, files) in own {
        let Some(piece) = work.pieces.get(id) else { continue };
        let one = told.entry(id.into()).or_default();
        one.files = files.len();
        one.inside =
            if piece.members.len() > 1 { members(piece, &files) } else { folders(piece.path.as_deref().unwrap_or("."), &files) };
        one.inside.sort_by(|(name, count), (other, more)| more.cmp(count).then(name.cmp(other)));
        one.inside.truncate(INSIDE);
    }
    for commit in work.project.commits.unwrap_or_default() {
        let ago = work.project.today.saturating_sub(commit.at.div_euclid(DAY));
        for id in graph.pieces(commit.files.iter().copied()) {
            let one = told.entry(id.into()).or_default();
            // A clock that goes ahead is today.
            if let Some(day) = usize::try_from(ago.max(0)).ok().and_then(|ago| (DAYS - 1).checked_sub(ago)) {
                one.days[day] += 1;
            }
            if one.last.as_ref().is_none_or(|(at, _)| *at < commit.at) {
                one.last = Some((commit.at, clean_to(commit.text, TEXT)));
            }
        }
    }
    told
}

/// Files of each part of a piece that has several.
fn members(piece: &Piece, files: &[&str]) -> Vec<(String, usize)> {
    let places: HashMap<&str, usize> = piece.members.iter().enumerate().map(|(place, one)| (one.path.as_str(), place)).collect();
    let mut counts = vec![0; piece.members.len()];
    for file in files {
        let mut at = folder_of(file);
        while !places.contains_key(at) && at != "." {
            at = folder_of(at);
        }
        if let Some(place) = places.get(at) {
            counts[*place] += 1;
        }
    }
    let name = |path: &str, name: &str| {
        let short = piece.path.as_deref().and_then(|folder| below(path, folder)).unwrap_or(name);
        // The name that the project gave to a part wins over its folder.
        clean_to(if path.ends_with(name) || name.is_empty() { short } else { name }, NAME)
    };
    piece.members.iter().zip(counts).map(|(one, count)| (name(&one.path, &one.name), count)).collect()
}

/// Files of each folder; when there is only one, of those that it has.
fn folders(path: &str, files: &[&str]) -> Vec<(String, usize)> {
    let mut under = path.to_owned();
    let mut found: BTreeMap<&str, usize> = BTreeMap::new();
    loop {
        let mut inner: BTreeMap<&str, usize> = BTreeMap::new();
        for (folder, _) in files.iter().filter_map(|file| below(file, &under)?.split_once('/')) {
            *inner.entry(folder).or_default() += 1;
        }
        if !inner.is_empty() {
            found = inner;
        } else if !found.is_empty() {
            break;
        }
        let [one] = found.keys().copied().collect::<Vec<_>>()[..] else { break };
        under = crate::inside(&under, one);
        if files.iter().any(|file| below(file, &under).is_some_and(|rest| !rest.contains('/'))) {
            break;
        }
    }
    found.into_iter().map(|(name, count)| (clean_to(name, NAME), count)).collect()
}

fn pair(name: &str, value: Value) -> (String, Value) {
    (name.into(), value)
}

fn text(said: &str) -> Value {
    Value::Text(said.into())
}

fn number(count: usize) -> Value {
    Value::Int(i64::try_from(count).unwrap_or(i64::MAX))
}

fn connections(uses: &Uses) -> Value {
    let one = |(from, to, declared): &(String, String, bool)| {
        Value::List(vec![text(from), text(to), text(if *declared { "declared" } else { "deduced" })])
    };
    Value::List(uses.iter().map(one).collect())
}

fn write(piece: &Piece, column: usize, told: &Told) -> Value {
    let last = told.last.as_ref().map(|(at, said)| Value::Dict(vec![pair("at", Value::Int(*at)), pair("text", text(said))]));
    Value::Dict(vec![
        pair("id", text(&piece.id)),
        pair("name", text(&piece.name)),
        pair("kind", text(piece.kind.word())),
        pair("tech", text(&piece.tech)),
        pair("path", piece.path.as_deref().map_or(Value::Null, text)),
        pair("column", number(column)),
        pair("files", number(told.files)),
        pair(
            "inside",
            Value::List(told.inside.iter().map(|(name, count)| Value::List(vec![text(name), number(*count)])).collect()),
        ),
        pair("days", Value::List(told.days.iter().map(|count| number(*count)).collect())),
        pair("last", last.unwrap_or(Value::Null)),
    ])
}
