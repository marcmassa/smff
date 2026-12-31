//! Used only by a normal build, after publication. Only the owner can say which installations share the store.
use base::digest::sha256;
use base::json::{Value, parse_bytes};
use base::process::Commands;
use kernel::safe_fs::{self, Name};
use std::collections::{BTreeMap, BTreeSet};
use std::env;
use std::fs::{self, File, Metadata};
use std::os::unix::fs::MetadataExt;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{Duration, SystemTime};

const SOURCE: &str = ".agents/program/source";
const AGE: Duration = Duration::from_secs(14 * 86400);

fn digest(s: &str) -> bool {
    s.len() == 64 && s.bytes().all(|b| b.is_ascii_digit() || matches!(b, b'a'..=b'f'))
}

fn read(root: &Path, relative: &str, limit: u64) -> Option<Option<Vec<u8>>> {
    safe_fs::read(root, &Name::new(relative).ok()?, Some(limit)).ok()
}

fn run(cmd: Command) -> Option<String> {
    let (ok, out, err) = Commands::new(1).execute(cmd, "check programs", 5).ok()?;
    (ok && err.is_empty()).then_some(())?;
    String::from_utf8(out).ok()
}

fn git(root: &Path, args: &[&str]) -> Option<String> {
    let mut cmd = Command::new("git");
    base::git::quiet(&mut cmd);
    cmd.current_dir(root)
        .env("GIT_CONFIG_GLOBAL", "/dev/null")
        .env("GIT_CONFIG_NOSYSTEM", "1")
        .args(["--no-replace-objects", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false"])
        .args(args);
    run(cmd)
}

fn projects(home: &Path, config: &Path, checkout: &Path) -> Option<BTreeSet<PathBuf>> {
    let panel = parse_bytes(&read(config, "smff/panel.json", 1_000_000)??)?;
    (panel.get("version")? == &Value::Int(1)).then_some(())?;
    let mut projects = BTreeSet::from([checkout.to_owned()]);
    for project in panel.get("projects")?.list()? {
        let path = project.text()?;
        let root = path.strip_prefix("~/").map_or_else(|| PathBuf::from(path), |s| home.join(s.trim_start_matches('/')));
        root.is_absolute().then_some(())?;
        projects.insert(root.canonicalize().ok()?);
    }
    Some(projects)
}

fn copies(root: &Path, keep: &mut BTreeSet<String>) -> Option<BTreeSet<PathBuf>> {
    let Some(common) = kernel::git_state::common_folder(root).ok()? else {
        return Some(BTreeSet::from([root.to_owned()]));
    };
    let top = git(root, &["rev-parse", "--show-toplevel"])?;
    let prefix = root.strip_prefix(top.strip_suffix('\n')?).ok()?;
    let copies = proofs::runs::places::entries(root).ok()?;
    let records = safe_fs::list(&common, &Name::new("worktrees").ok()?).ok()?;
    (records.len() + 1 == copies.len()).then_some(())?;
    for (name, _) in records {
        let link = read(&common, &format!("worktrees/{name}/gitdir"), 65536)??;
        (!link.is_empty()).then_some(())?;
    }
    let mut all = BTreeSet::new();
    for copy in copies {
        let folder = copy.top.canonicalize().ok()?.join(prefix);
        if kernel::look::entry(&folder).ok()?.is_some() {
            (folder.canonicalize().ok()? == folder).then_some(())?;
            all.insert(folder);
        }
    }
    all.contains(root).then_some(())?;
    let branches = git(root, &["for-each-ref", "--format=%(objectname)", "refs/heads"])?;
    for tip in branches.lines().collect::<BTreeSet<_>>() {
        kernel::git_state::is_object_id(tip).then_some(())?;
        let entry = git(root, &["ls-tree", "-z", tip, "--", SOURCE])?;
        if entry.is_empty() {
            continue;
        }
        let (info, path) = entry.strip_suffix('\0')?.split_once('\t')?;
        (path == SOURCE && (info.starts_with("100644 blob ") || info.starts_with("100755 blob "))).then_some(())?;
        let oid = info.split_whitespace().nth(2)?;
        kernel::git_state::is_object_id(oid).then_some(())?;
        protect(keep, git(root, &["cat-file", "blob", oid])?.as_bytes())?;
    }
    Some(all)
}

fn protect(keep: &mut BTreeSet<String>, bytes: &[u8]) -> Option<()> {
    let mut lines = std::str::from_utf8(bytes).ok()?.lines();
    let id = lines.next()?;
    (digest(id) && matches!(lines.next(), None | Some("uncommitted")) && lines.next().is_none()).then_some(())?;
    keep.insert(id.to_owned());
    Some(())
}

fn backups(root: &Path, keep: &mut BTreeSet<String>) -> Option<()> {
    for (id, _) in safe_fs::list(root, &Name::new(".harness/backups").ok()?).ok()? {
        let path = format!(".harness/backups/{id}");
        let journal = parse_bytes(&read(root, &format!("{path}/journal.json"), 4_000_000)??)?;
        matches!(journal.get("state")?.text()?, "complete" | "restored").then_some(())?;
        let edits = format!("{path}/edited/.agents/program");
        for (name, _) in safe_fs::list(root, &Name::new(&edits).ok()?).ok()? {
            if name == "source" || name.starts_with("source.") {
                protect(keep, &read(root, &format!("{edits}/{name}"), 4096)??)?;
            }
        }
        for (area, key) in [("before", "actions"), ("generated", "generated")] {
            let bytes = read(root, &format!("{path}/{area}/{SOURCE}"), 4096)?;
            if let Some(data) = &bytes {
                protect(keep, data)?;
            }
            if key == "generated" && journal.get(key).is_none() {
                continue;
            }
            for change in journal.get(key)?.list()? {
                if change.get("path")?.text()? == SOURCE && change.get("before")? != &Value::Null {
                    (sha256(bytes.as_ref()?) == change.get("before")?.text()?).then_some(())?;
                }
            }
        }
    }
    Some(())
}

struct Build<'a> {
    declaration: Option<&'a std::ffi::OsStr>,
    store: &'a Path,
    stage: &'a Path,
    target: &'a str,
    checkout: &'a Path,
    config: &'a Path,
    home: &'a Path,
}

impl Build<'_> {
    fn pins(&self) -> Option<BTreeSet<String>> {
        let mut keep = BTreeSet::new();
        let mut scanned = BTreeSet::new();
        for project in projects(self.home, self.config, self.checkout)? {
            if scanned.contains(&project) {
                continue;
            }
            for root in copies(&project, &mut keep)? {
                if !root.is_dir() {
                    return None;
                }
                if let Some(data) = read(&root, SOURCE, 4096)? {
                    protect(&mut keep, &data)?;
                }
                backups(&root, &mut keep)?;
                scanned.insert(root);
            }
        }
        Some(keep)
    }
}

type Candidates = Vec<(String, u64)>;

fn running(store: &Path, candidates: Candidates) -> Option<BTreeSet<u64>> {
    let tool = ["/usr/sbin/lsof", "/usr/bin/lsof", "/sbin/lsof"].into_iter().find(|name| Path::new(name).is_file())?;
    let mut ids = BTreeSet::new();
    // lsof returns failure for even one unmatched name. Hold each file and require it in our own results.
    for batch in candidates.chunks(96) {
        let mut cmd = Command::new(tool);
        cmd.env_clear().args(["-nP", "-Fpi", "--"]);
        let mut held = Vec::new();
        let mut missing = BTreeSet::new();
        for (name, inode) in batch {
            let path = store.join(name);
            held.push(File::open(&path).ok()?);
            cmd.arg(path);
            missing.insert(*inode);
        }
        let mut pid = None;
        let mut pending = false;
        for line in run(cmd)?.lines() {
            if pending {
                let id = line.strip_prefix('i')?.parse().ok()?;
                if pid? == std::process::id() {
                    missing.remove(&id);
                } else {
                    ids.insert(id);
                }
                pending = false;
            } else if line.starts_with('f') {
                pending = true;
            } else {
                pid = Some(line.strip_prefix('p')?.parse::<u32>().ok()?);
            }
        }
        (!pending && missing.is_empty()).then_some(())?;
    }
    Some(ids)
}

#[derive(Eq, PartialEq)]
struct Stamp {
    inode: u64,
    modified: SystemTime,
    changed: (i64, i64),
    links: u64,
}

fn stamp(file: Metadata, uid: u32, mode: u32) -> Option<Stamp> {
    (file.is_file() && file.uid() == uid && file.mode() & 0o7777 == mode).then_some(Stamp {
        inode: file.ino(),
        modified: file.modified().ok()?,
        changed: (file.ctime(), file.ctime_nsec()),
        links: file.nlink(),
    })
}

type Snapshot = BTreeMap<String, Stamp>;

// No publisher can reuse a retired executable. Restore only to absent names on drift or interruption.
struct Retired<'a> {
    store: &'a Path,
    dir: PathBuf,
    moved: Candidates,
}

impl Drop for Retired<'_> {
    fn drop(&mut self) {
        for (name, _) in self.moved.iter().rev() {
            let file = self.dir.join(name);
            if fs::hard_link(&file, self.store.join(name)).is_ok() {
                let _ = fs::remove_file(file);
            }
        }
        if fs::remove_dir(&self.dir).is_err() {
            eprintln!("Check .retiring in the store. A newer installation was left in place.");
        }
    }
}

impl Build<'_> {
    fn snapshot(&self, uid: u32, retired: Option<&Path>) -> Option<Snapshot> {
        let mut files = BTreeMap::new();
        for entry in fs::read_dir(self.store).ok()? {
            let item = entry.ok()?;
            if item.path() == self.stage || Some(item.path().as_path()) == retired {
                continue;
            }
            let name = item.file_name().into_string().ok()?;
            let mode = if digest(&name) { 0o500 } else { 0o600 };
            let info = stamp(item.metadata().ok()?, uid, mode)?;
            if mode == 0o600 {
                let (id, target) = name.split_once('.')?;
                (digest(id) && !target.is_empty()).then_some(())?;
            }
            files.insert(name, info);
        }
        Some(files)
    }

    fn expired(&self, files: &Snapshot, keep: &BTreeSet<String>, now: SystemTime) -> Option<BTreeMap<String, Vec<String>>> {
        let mut groups = BTreeMap::<String, Vec<String>>::new();
        let mut saved = BTreeSet::new();
        let old = |s: &Stamp| s.links == 1 && now.duration_since(s.modified).is_ok_and(|age| age > AGE);
        for (name, info) in files {
            if digest(name) {
                continue;
            }
            let (source, target) = name.split_once('.')?;
            let receipt = String::from_utf8(read(self.store, name, 512)??).ok()?;
            let binary = receipt.lines().nth(2)?;
            (digest(binary) && receipt == format!("{source}\n{target}\n{binary}\n")).then_some(())?;
            if keep.contains(source) || target != self.target || !old(info) || !old(files.get(binary)?) {
                saved.insert(binary.to_owned());
            }
            groups.entry(binary.to_owned()).or_default().push(name.clone());
        }
        groups.retain(|binary, _| !saved.contains(binary));
        for binary in groups.keys() {
            (sha256(&read(self.store, binary, 16_777_216)??) == *binary).then_some(())?;
        }
        Some(groups)
    }

    fn clean(&self, now: SystemTime, observe: impl Fn(&Path, Candidates) -> Option<BTreeSet<u64>>) -> Option<usize> {
        if self.declaration != Some(std::ffi::OsStr::new("1")) {
            return Some(0);
        }
        let dir = self.store.symlink_metadata().ok()?;
        (dir.is_dir() && dir.mode() & 0o7777 == 0o700 && self.store.canonicalize().ok()? == self.store).then_some(())?;
        let lock = File::open(self.store).ok()?;
        lock.try_lock().ok()?;
        let pins = self.pins()?;
        let mut files = self.snapshot(dir.uid(), None)?;
        let expired = self.expired(&files, &pins, now)?;
        if expired.is_empty() {
            return Some(0);
        }
        let candidates = expired.keys().chain(expired.values().flatten()).map(|n| (n.clone(), files[n].inode)).collect();
        let busy = observe(self.store, candidates)?;
        (self.pins()? == pins && self.snapshot(dir.uid(), None)? == files).then_some(())?;
        let path = self.store.join(".retiring");
        fs::create_dir(&path).ok()?;
        let mut retired = Retired { store: self.store, dir: path, moved: Vec::new() };
        let mut count = 0;
        for (binary, mut names) in expired {
            names.push(binary);
            if names.iter().any(|name| busy.contains(&files[name].inode)) {
                continue;
            }
            for name in names {
                let mode = if digest(&name) { 0o500 } else { 0o600 };
                let expected = files.remove(&name)?;
                let present = self.store.join(&name);
                let moved = retired.dir.join(&name);
                (stamp(present.symlink_metadata().ok()?, dir.uid(), mode)? == expected).then_some(())?;
                fs::rename(present, &moved).ok()?;
                retired.moved.push((name, expected.inode));
                let after = stamp(moved.symlink_metadata().ok()?, dir.uid(), mode)?;
                (after.inode == expected.inode && after.modified == expected.modified && after.links == 1).then_some(())?;
            }
            count += 1;
        }
        if count == 0 {
            return Some(0);
        }
        observe(&retired.dir, retired.moved.clone())?.is_empty().then_some(())?;
        (self.pins()? == pins && self.snapshot(dir.uid(), Some(&retired.dir))? == files).then_some(())?;
        for (name, inode) in &retired.moved {
            let info = retired.dir.join(name).symlink_metadata().ok()?;
            (info.ino() == *inode && info.nlink() == 1).then_some(())?;
        }
        for (name, _) in &retired.moved {
            safe_fs::remove(&retired.dir, &Name::new(name).ok()?).ok()?;
        }
        retired.moved.clear();
        Some(count)
    }
}

fn main() {
    let mut args = env::args_os().skip(1);
    let (Some(store), Some(target), Some(stage), Some(home)) = (args.next(), args.next(), args.next(), env::var_os("HOME"))
    else {
        return;
    };
    let store = PathBuf::from(store);
    let complete = env::var_os("SMFF_PANEL_COMPLETE");
    let home = PathBuf::from(home);
    let config = env::var_os("XDG_CONFIG_HOME")
        .map(PathBuf::from)
        .filter(|path| path.is_absolute())
        .unwrap_or_else(|| home.join(".config"));
    let (Some(target), Ok(checkout)) = (target.to_str(), env::current_dir()) else { return };
    let build = Build {
        declaration: complete.as_deref(),
        store: &store,
        stage: Path::new(&stage),
        target,
        checkout: &checkout,
        home: &home,
        config: &config,
    };
    match build.clean(SystemTime::now(), running) {
        Some(0) => (),
        Some(n) => eprintln!("Removed {n} unused old programs."),
        None => eprintln!("Stopped cleanup. Check the inventory, copies, backups and open programs."),
    }
}

#[cfg(test)]
#[path = "../../tests/old/programs.rs"]
mod tests;
