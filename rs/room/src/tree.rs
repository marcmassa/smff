use std::collections::{BTreeMap, BTreeSet, HashSet};
use std::fs::{self, Metadata};
use std::os::unix::fs::MetadataExt;
use std::path::{Path, PathBuf};
use std::time::SystemTime;

use crate::git::{Git, State, unknown};
use base::error::Found;
use kernel::safe_fs::{Name, read};

pub type Id = (u64, u64);
#[derive(Debug, PartialEq, Eq, Clone)]
pub struct Stamp {
    pub id: Id,
    pub size: u64,
    pub links: u64,
    pub mode: u32,
    pub time: (i64, i64, i64, i64),
}
impl Stamp {
    pub fn of(m: &Metadata) -> Self {
        Self {
            id: (m.dev(), m.ino()),
            size: m.len(),
            links: m.nlink(),
            mode: m.mode(),
            time: (m.mtime(), m.mtime_nsec(), m.ctime(), m.ctime_nsec()),
        }
    }
    pub fn dir(&self) -> bool {
        self.mode & 0o170000 == 0o040000
    }
}

#[derive(Default)]
pub struct Tree {
    pub items: BTreeMap<PathBuf, Stamp>,
    pub builds: BTreeSet<PathBuf>,
    pub ignored: Vec<String>,
    pub nested: HashSet<PathBuf>,
    pub last: HashSet<PathBuf>,
    pub recent: bool,
    pub partial: bool,
    pub size: u64,
    pub total: u64,
    pub bytes: u64,
    pub folders: Vec<base::json::Value>,
}

fn regular(place: &Path) -> bool {
    place.symlink_metadata().is_ok_and(|m| m.is_file())
}

fn profile(tail: &str) -> &str {
    tail.split_once('/').filter(|(p, _)| p.matches('-').count() >= 2).map_or(tail, |(_, s)| s)
}

fn artifact(root: &Path, path: &Path, file: &Path, items: &BTreeMap<PathBuf, Stamp>) -> bool {
    let Some(tail) = path.to_str().map(profile) else { return false };
    if matches!(tail, "CACHEDIR.TAG" | ".rustc_info.json" | ".rustdoc_fingerprint.json") {
        return true;
    }
    let mut parts = tail.split('/');
    if !matches!(parts.next(), Some("debug" | "release")) {
        return false;
    }
    let Some(first) = parts.next() else { return false };
    let names: Vec<_> = parts.collect();
    let hash = |id: &str| id.len() == 16 && id.bytes().all(|c| c.is_ascii_hexdigit());
    let hashed = |name: &str| name.rsplit_once('-').is_some_and(|(_, id)| hash(id));
    let product = |name: &str, expected: Option<&str>| {
        let (stem, ext) = name.split_once('.').unwrap_or((name, ""));
        hashed(stem)
            && expected.is_none_or(|id| stem.ends_with(id))
            && (matches!(ext, "" | "d" | "rlib" | "rmeta" | "a" | "so" | "dylib" | "o" | "rmeta.tmp") || ext.ends_with(".rcgu.o"))
    };
    let fingerprint = |file: &str| {
        file == "invoked.timestamp"
            || ["dep-", "lib-", "test-", "bin-", "example-", "run-build-", "build-script-", "output-"]
                .iter()
                .any(|prefix| file.starts_with(prefix))
    };
    let pages = || {
        let expected = crate::PAGES.get().filter(|_| items[file].links == 1 && items[file].mode & 0o111 == 0)?;
        let name = Name::new(file.to_str()?).ok()?;
        let bytes = read(root, &name, Some(65536)).ok()??;
        Some(&crate::sha256(&bytes) == expected)
    };
    match (first, names.as_slice()) {
        (".cargo-lock" | ".cargo-artifact-lock" | ".cargo-build-lock", []) => true,
        ("deps" | "examples", [name]) => product(name, None),
        (".fingerprint", [folder, file]) => hashed(folder) && fingerprint(file),
        ("build", [_, id, "fingerprint", file]) => hash(id) && fingerprint(file),
        ("build", ["panel", id, "out", "pages.rs"]) => hash(id) && pages() == Some(true),
        ("build", [unit, "out", "pages.rs"]) => unit.strip_prefix("panel-").is_some_and(hash) && pages() == Some(true),
        ("build", [_, id, "run", "invoked.timestamp" | "root-output" | "stdout" | "stderr"])
        | ("build", [_, id, "out", "build_script_build" | "build_script_build.d"]) => hash(id),
        ("build", [_, id, "out", name]) if hash(id) => {
            let bin = name.split('.').next().unwrap();
            product(name, Some(id))
                || (*name == bin || *name == format!("{bin}.d") || name.ends_with(".rcgu.o"))
                    && items.contains_key(&file.ancestors().nth(2).unwrap().join(format!("fingerprint/bin-{bin}")))
        }
        ("incremental", [_, name]) => name.starts_with("s-") && name.ends_with(".lock"),
        ("incremental", [unit, folder, file]) => {
            folder.starts_with("s-")
                && (matches!(*file, "dep-graph.bin" | "query-cache.bin" | "work-products.bin")
                    || *file == "metadata.rmeta"
                        && unit.rsplit_once('-').is_some_and(|(name, id)| !name.is_empty() && !id.is_empty())
                    || file.ends_with(".o")
                    || file.ends_with(".pre-lto.bc"))
        }
        ("build", [folder, file]) => {
            hashed(folder)
                && (matches!(*file, "build-script-build" | "output" | "stderr" | "root-output" | "invoked.timestamp")
                    || file.starts_with("build_script_build-"))
        }
        _ => false,
    }
}

fn kind(folder: &Path) -> Option<bool> {
    let file = |name: &str| regular(&folder.join(name));
    match folder.file_name()?.to_str()? {
        "target" if file("CACHEDIR.TAG") => Some(true),
        "node_modules" | "build" | "dist" | ".next" if regular(&folder.parent()?.join("package.json")) => Some(false),
        ".venv" if file("pyvenv.cfg") => Some(false),
        "__pycache__" => Some(false),
        _ => None,
    }
}

impl Tree {
    pub fn walk(&mut self, root: &Path, since: SystemTime, seen: &mut HashSet<Id>) -> Found<()> {
        let mut todo = vec![PathBuf::new()];
        let mut here = HashSet::new();
        while let Some(rel) = todo.pop() {
            let full = root.join(&rel);
            let Ok(m) = full.symlink_metadata() else {
                self.partial = true;
                continue;
            };
            self.recent |= m.modified()? > since;
            let info = Stamp::of(&m);
            if m.is_dir() {
                if !here.insert(info.id) {
                    return Err(unknown());
                }
                let Ok(entries) = fs::read_dir(&full) else {
                    self.partial = true;
                    continue;
                };
                let (mut head, mut objects, mut refs) = (false, false, false);
                for item in entries {
                    let Ok(item) = item else {
                        self.partial = true;
                        continue;
                    };
                    let name = item.file_name();
                    let name = name.to_str().ok_or_else(unknown)?;
                    if name.eq_ignore_ascii_case(".git") {
                        if rel.as_os_str().is_empty() && name == ".git" {
                            continue;
                        }
                        self.nested.insert(rel.clone());
                    }
                    head |= name == "HEAD";
                    objects |= name == "objects";
                    refs |= name == "refs";
                    todo.push(rel.join(name));
                }
                // A bare repository has no .git entry.
                if head && objects && refs {
                    self.nested.insert(rel.clone());
                }
            } else {
                if here.insert(info.id) {
                    self.size += info.size
                }
                if seen.insert(info.id) {
                    self.total += info.size
                }
            }
            self.items.insert(rel, info);
        }
        Ok(())
    }

    pub fn classify(&mut self, git: &Git<'_>, root: &Path, state: &State) -> Found<()> {
        let mut kept = HashSet::new();
        let mut ids = HashSet::new();
        let mut under: Option<PathBuf> = None;
        for (dir, info) in &self.items {
            if under.as_ref().is_some_and(|parent| dir.starts_with(parent)) {
                continue;
            }
            if !info.dir() || dir.as_os_str().is_empty() {
                continue;
            }
            if dir.ancestors().skip(1).any(|p| p.ends_with("target")) {
                continue;
            }
            let Some(cargo) = kind(&root.join(dir)) else { continue };
            under = Some(dir.clone());
            if !git.ignored(dir.to_str().ok_or_else(unknown)?)? || state.tracked.iter().any(|s| Path::new(s).starts_with(dir)) {
                continue;
            }
            let inside = || self.items.range(dir.clone()..).take_while(|(path, _)| path.starts_with(dir));
            if self.nested.iter().any(|p| p.starts_with(dir) || dir.starts_with(p)) {
                continue;
            }
            let mut outputs = HashSet::new();
            let mut finals = vec![];
            for (file, item) in inside() {
                let tail = file.strip_prefix(dir).map_err(|_| unknown())?;
                if item.dir()
                    || cargo && item.mode & 0o170000 != 0o100000
                    || !state.ignored.contains(file.to_str().ok_or_else(unknown)?)
                {
                    continue;
                }
                if !cargo || artifact(root, tail, file, &self.items) {
                    self.builds.insert(file.clone());
                    if cargo && item.links > 1 {
                        outputs.insert(item.id);
                    }
                    if cargo && file.parent().is_some_and(|p| p.ends_with("out")) && item.mode & 0o111 != 0 {
                        let dest = file.ancestors().nth(5).unwrap().join(file.file_name().unwrap());
                        if let Some(other) = self.items.get(&dest)
                            && other.size == item.size
                            && other.mode == item.mode
                        {
                            let read = |path: &Path| kernel::look::read(&root.join(path), 64 << 20).ok().flatten();
                            if item.id != other.id && read(file).is_some_and(|v| Some(v) == read(&dest)) {
                                outputs.insert(other.id);
                            }
                        }
                    }
                } else if profile(tail.to_str().unwrap())
                    .split_once('/')
                    .is_some_and(|(p, n)| matches!(p, "debug" | "release") && !n.contains('/'))
                {
                    finals.push((file, item.id));
                }
            }
            for (file, id) in finals {
                if outputs.contains(&id) {
                    self.builds.insert(file.clone());
                    let dep = file.with_extension("d");
                    if state.ignored.contains(dep.to_str().unwrap())
                        && self.items.get(&dep).is_some_and(|s| s.mode & 0o170000 == 0o100000)
                        && kernel::look::read(&root.join(&dep), 1 << 20).ok().flatten().is_some_and(|v| {
                            v.starts_with(format!("{}:", root.join(file).display()).replace(' ', "\\ ").as_bytes())
                        })
                    {
                        self.builds.insert(dep);
                    }
                }
            }
            for (file, _) in inside().filter(|(_, i)| i.dir()) {
                if !cargo
                    || cargo_dir(file.strip_prefix(dir).unwrap())
                    || self.builds.range(file.clone()..).next().is_some_and(|p| p.starts_with(file))
                {
                    self.builds.insert(file.clone());
                }
            }
            if cargo || dir.ends_with(".venv") {
                let tag = dir.join(if cargo { "CACHEDIR.TAG" } else { "pyvenv.cfg" });
                if inside().all(|(p, _)| self.builds.contains(p)) {
                    self.last.extend([dir.clone(), tag]);
                } else {
                    self.builds.remove(&tag);
                    kept.insert(tag);
                }
            }
            let size: u64 = self
                .builds
                .range(dir.clone()..)
                .take_while(|p| p.starts_with(dir))
                .map(|p| &self.items[p])
                .filter(|i| !i.dir() && ids.insert(i.id))
                .map(|i| i.size)
                .sum();
            if self.builds.contains(dir) {
                self.folders.push(desk::dict!("path" => dir.to_str(), "size" => size));
                self.bytes += size;
            }
        }
        self.ignored = state
            .ignored
            .iter()
            .filter(|s| !self.builds.contains(Path::new(s)) && !kept.contains(Path::new(s)))
            .cloned()
            .collect();
        self.ignored.sort();
        Ok(())
    }
}

fn cargo_dir(path: &Path) -> bool {
    let Some(tail) = path.to_str().map(profile) else { return false };
    let (profile, dir) = tail.split_once('/').unwrap_or((tail, ""));
    tail.is_empty()
        || matches!(profile, "debug" | "release")
            && matches!(dir, "" | "deps" | ".fingerprint" | "incremental" | "build" | "examples")
}

pub fn admin_recent(admin: &Path, since: SystemTime) -> Found<bool> {
    let mut todo = vec![admin.to_owned()];
    while let Some(dir) = todo.pop() {
        let meta = dir.symlink_metadata()?;
        if meta.is_symlink() {
            return Err(unknown());
        }
        if meta.modified()? > since {
            return Ok(true);
        }
        if meta.is_dir() {
            for item in fs::read_dir(dir)? {
                todo.push(item?.path())
            }
        }
    }
    Ok(false)
}
