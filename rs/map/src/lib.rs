//! The map of a project: its pieces and what each one uses, from the files that Git tracks.
//!
//! It starts no process and opens no file: the one who asks gives the files, the commits and how to read. A project is not
//! trusted, so what it declares has a limit and what cannot be read is named.
use std::collections::{BTreeMap, BTreeSet, HashSet};

use base::json::Value;

mod columns;
mod compose;
mod go;
mod names;
mod packages;
mod places;
mod python;
mod services;
mod shape;
mod toml;
mod wishes;

pub use places::Graph;

/// Bytes of a file that are read.
pub const FILE: usize = 1_000_000;
/// Days that are counted. The last is today.
pub const DAYS: usize = 21;
/// Files that declare pieces, and files of Go, that are read.
const READ: usize = 5000;
/// Connections that are read.
const USES: usize = 100_000;
/// Characters of a name and of the text of a commit.
const NAME: usize = 80;
const TEXT: usize = 160;

/// Why a file was not read.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Unread {
    /// It is above `FILE`.
    Big,
    /// It is not there, it is a link or it cannot be opened.
    Closed,
}

/// `at` is in seconds since 1970.
#[derive(Clone, Debug)]
pub struct Commit<'a> {
    pub at: i64,
    pub text: &'a str,
    pub files: Vec<&'a str>,
}

pub struct Project<'a> {
    /// For a piece that is the whole project and does not say its name.
    pub name: &'a str,
    pub files: &'a [String],
    /// None when they could not be read.
    pub commits: Option<&'a [Commit<'a>]>,
    /// A file of the project by its relative name. It must follow no link.
    pub read: &'a dyn Fn(&str) -> Result<Vec<u8>, Unread>,
    /// `map` of `.agents/agentic.json`.
    pub map: Option<&'a Value>,
    /// Whole days since 1970, in UTC.
    pub today: i64,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
enum Kind {
    Ui,
    App,
    Module,
    Shared,
    Store,
}

const KINDS: [(&str, Kind); 5] =
    [("ui", Kind::Ui), ("app", Kind::App), ("module", Kind::Module), ("shared", Kind::Shared), ("store", Kind::Store)];

impl Kind {
    fn word(self) -> &'static str {
        KINDS.iter().find(|(_, kind)| *kind == self).map_or("", |(word, _)| word)
    }
}

#[derive(Clone, Debug)]
struct Member {
    path: String,
    name: String,
}

/// `id` is its folder, `.` for the whole project, or `store:`, `service:` or `group:` and a name.
#[derive(Clone, Debug)]
struct Piece {
    id: String,
    name: String,
    kind: Kind,
    tech: String,
    path: Option<String>,
    /// The folders that are its own, with the name that each one had.
    members: Vec<Member>,
    /// The libraries of others that it uses.
    libraries: BTreeSet<String>,
    serves: bool,
    /// The person said something of it, so it is not joined with others.
    fixed: bool,
    /// The pieces that were joined in it, until `settle`.
    was: Vec<String>,
}

impl Piece {
    fn new(path: &str, name: &str, kind: Kind, tech: &str) -> Piece {
        Piece {
            id: path.into(),
            name: name.into(),
            kind,
            tech: tech.into(),
            path: Some(path.into()),
            members: vec![Member { path: path.into(), name: name.into() }],
            libraries: BTreeSet::new(),
            serves: false,
            fixed: false,
            was: Vec::new(),
        }
    }

    fn apart(id: String, name: &str, kind: Kind, tech: &str) -> Piece {
        Piece { id, path: None, members: Vec::new(), ..Piece::new("", name, kind, tech) }
    }
}

#[derive(Clone, Debug, PartialEq)]
struct Problem {
    file: String,
    why: &'static str,
    /// Which part of the file, when it is known.
    what: String,
}

/// What each reader adds to.
struct Work<'a> {
    project: &'a Project<'a>,
    files: HashSet<&'a str>,
    folders: HashSet<&'a str>,
    pieces: BTreeMap<String, Piece>,
    /// Who uses whom, and whether a file says it.
    uses: BTreeMap<(String, String), bool>,
    problems: Vec<Problem>,
}

impl<'a> Work<'a> {
    fn new(project: &'a Project<'a>) -> Work<'a> {
        let mut folders = HashSet::new();
        for file in project.files {
            let mut rest = file.as_str();
            while let Some((folder, _)) = rest.rsplit_once('/') {
                if !folders.insert(folder) {
                    break;
                }
                rest = folder;
            }
        }
        let files = project.files.iter().map(String::as_str).collect();
        Work { project, files, folders, pieces: BTreeMap::new(), uses: BTreeMap::new(), problems: Vec::new() }
    }

    fn problem(&mut self, file: &str, why: &'static str, what: &str) {
        self.problems.push(Problem { file: file.into(), why, what: base::text::clean_to(what, TEXT) });
    }

    /// The text of a file. One that is not read is named.
    fn text(&mut self, file: &str) -> Option<String> {
        let why = match (self.project.read)(file) {
            Ok(said) if said.len() <= FILE => return Some(String::from_utf8_lossy(&said).trim_start_matches('\u{feff}').into()),
            Ok(_) | Err(Unread::Big) => "big",
            Err(Unread::Closed) => "closed",
        };
        self.problem(file, why, "");
        None
    }

    /// Two files can declare the same folder: it is one piece, of the kind that is nearest to a person.
    fn add(&mut self, piece: Piece) {
        match self.pieces.get_mut(&piece.id) {
            Some(before) => {
                if piece.kind < before.kind {
                    (before.kind, before.tech) = (piece.kind, piece.tech);
                }
                before.serves |= piece.serves;
                before.libraries.extend(piece.libraries);
            }
            None => {
                self.pieces.insert(piece.id.clone(), piece);
            }
        }
    }

    fn uses(&mut self, from: &str, to: &str, declared: bool) {
        if from != to && self.pieces.contains_key(from) && self.pieces.contains_key(to) {
            let ends = (from.into(), to.into());
            if self.uses.len() < USES || self.uses.contains_key(&ends) {
                *self.uses.entry(ends).or_default() |= declared;
            } else if self.problems.last().is_none_or(|one| one.why != "many") {
                self.problem("", "many", "");
            }
        }
    }
}

/// The tracked files that declare pieces, in the order of the list. `go.work` only says which modules go together.
pub fn declares(files: &[String]) -> impl Iterator<Item = &str> {
    files.iter().map(String::as_str).filter(|file| {
        let name = file_name(file);
        let known = matches!(name, "Cargo.toml" | "package.json" | "pyproject.toml" | "requirements.txt" | "go.mod" | "go.work");
        (known || services::is_compose(name) && !names::trial(file)) && !names::aside(file)
    })
}

/// What the page draws.
pub fn graph(project: &Project) -> Graph {
    let mut work = Work::new(project);
    if project.commits.is_none() {
        work.problem(".git", "other", "");
    }
    let mut declare: Vec<&str> = declares(project.files).collect();
    if declare.len() > READ {
        declare.truncate(READ);
        work.problem("", "many", "");
    }
    let of = |name: &str| declare.iter().copied().filter(|file| file_name(file) == name).collect::<Vec<_>>();
    packages::cargo(&mut work, &of("Cargo.toml"));
    packages::script(&mut work, &of("package.json"));
    python::read(&mut work, &of("pyproject.toml"), &of("requirements.txt"));
    go::read(&mut work, &of("go.mod"));
    let compose: Vec<&str> = declare.iter().copied().filter(|file| services::is_compose(file_name(file))).collect();
    services::read(&mut work, compose);
    shape::shared(&mut work);
    wishes::apply(&mut work);
    shape::deduce(&mut work);
    shape::gather(&mut work);
    places::graph(work)
}

fn file_name(file: &str) -> &str {
    file.rsplit('/').next().unwrap_or(file)
}

/// The folder of a file or of another folder; `.` is the whole project.
fn folder_of(path: &str) -> &str {
    path.rsplit_once('/').map_or(".", |(folder, _)| folder)
}

fn inside(folder: &str, name: &str) -> String {
    if folder == "." { name.into() } else { format!("{folder}/{name}") }
}

/// What is below a folder, without its name.
fn below<'a>(path: &'a str, folder: &str) -> Option<&'a str> {
    if folder == "." { Some(path) } else { path.strip_prefix(folder)?.strip_prefix('/') }
}

/// Where a relative path leads, only if it stays in the project.
fn resolve(folder: &str, path: &str) -> Option<String> {
    if path.starts_with('/') || path.contains(['\\', '\0', '$']) {
        return None;
    }
    let mut parts: Vec<&str> = Vec::new();
    for part in folder.split('/').chain(path.split('/')) {
        match part {
            "" | "." => (),
            ".." => {
                parts.pop()?;
            }
            _ => parts.push(part),
        }
    }
    Some(if parts.is_empty() { ".".into() } else { parts.join("/") })
}

/// How a piece is called: by its folder, and the one that is the whole project by what it says of itself.
fn called(work: &Work, folder: &str, declared: Option<&str>) -> String {
    let name = if folder == "." { declared.unwrap_or(work.project.name) } else { file_name(folder) };
    base::text::clean_to(name, NAME)
}
