//! Build a tree from registry blobs, never a checkout. Only a complete tree can take the name "skills".
use std::env;
use std::ffi::{OsStr, OsString};
use std::fs::{self, DirBuilder, File, OpenOptions};
use std::io::{self, BufRead, BufReader, Read, Write};
use std::os::unix::ffi::OsStrExt;
use std::os::unix::fs::{DirBuilderExt, MetadataExt, OpenOptionsExt};
use std::path::{Path, PathBuf};
use std::process::Stdio;
use std::time::{Duration, Instant};

use base::digest::sha256;
use base::error::{Found, Trouble, wrong};
use base::json::Value;
use base::text::{from_os, path};
use checks::{Launch, turns};
use kernel::git_state::{Env, MADE, git_as, is_object_id};
use kernel::look;
use kernel::safe_fs::{self, Name};
use rustix::fs::{self as unix, RenameFlags, XattrFlags};

use super::{pre_commit, run_hooks};

const KEEP: [&str; 2] = ["README.md", "sync-skills.sh"];
const STAMP: &str = "user.smff.skills.sha256";

fn registry(root: &Path) -> Found<(String, String)> {
    let manifest = run_hooks::manifest(root)?;
    let mut registry = manifest.as_ref();
    for key in ["skills", "registry"] {
        registry = registry.and_then(|v| v.get(key));
        if registry.is_some_and(|v| v.dict().is_none()) {
            return wrong(format!("{key} must be an object"));
        }
    }
    let setting = |name, variable| {
        let value = match registry.and_then(|r| r.get(name)) {
            Some(Value::Text(s)) => s.as_str(),
            None => "",
            _ => return wrong(format!("skills.registry.{name} must be text")),
        };
        Ok(env::var_os(variable).filter(|v| !v.is_empty()).as_deref().map(from_os).unwrap_or_else(|| value.into()))
    };
    let url = setting("url", "SKILLS_REGISTRY_URL")?;
    let pin = setting("ref", "SKILLS_REGISTRY_REF")?;
    if url.trim().is_empty() {
        return wrong("set skills.registry.url or SKILLS_REGISTRY_URL");
    }
    if !pin.is_empty() && (pin.len() != 40 || !is_object_id(&pin)) {
        return wrong("skills.registry.ref must be a full 40-hex commit id");
    }
    Ok((url, pin))
}

struct Registry<'a> {
    root: &'a Path,
    work: &'a Path,
    end: Instant,
}

impl Registry<'_> {
    fn left(&self) -> Found<Duration> {
        turns::proceed()?;
        self.end.checked_duration_since(Instant::now()).ok_or_else(|| Trouble::Late("skills sync exceeded 120 s".into()))
    }

    fn git(&self, args: &[&str], input: Option<&[u8]>) -> Found<File> {
        let mut argv: Vec<OsString> =
            ["git", "--no-replace-objects", "-c", "core.hooksPath=/dev/null", "-c", "gc.auto=0"].map(Into::into).into();
        argv.extend(args.iter().map(|arg| path(arg).into_os_string()));
        let mut env: checks::run::Environment =
            env::vars_os().filter(|(k, _)| !k.as_bytes().starts_with(b"GIT_") || k == "GIT_ALLOW_PROTOCOL").collect();
        env.insert("GIT_DIR".into(), self.work.join("repo").into());
        env.insert("GIT_TERMINAL_PROMPT".into(), "0".into());
        let stdin = match input {
            Some(data) => {
                fs::write(self.work.join("request"), data)?;
                File::open(self.work.join("request"))?.into()
            }
            None => Stdio::null(),
        };
        let out = self.work.join("answer");
        let launch = Launch {
            argv,
            env,
            cwd: Some(self.root.into()),
            stdin,
            stdout: File::create(&out)?.into(),
            stderr: Stdio::inherit(),
        };
        let status = run_hooks::session(launch, self.left()?)?;
        if !status.success() {
            return wrong(format!("skills registry: git {} failed ({status})", args[0]));
        }
        Ok(File::open(out)?)
    }

    fn fetch(&self, url: &str, pin: &str) -> Found<String> {
        self.git(&["init", "--bare", "--quiet", "--template="], None)?;
        let fetch = |reference| {
            self.git(&["fetch", "--quiet", "--no-tags", "--no-recurse-submodules", "--depth=1", "--", url, reference], None)
        };
        let reference = if pin.is_empty() {
            fetch("HEAD")?;
            "FETCH_HEAD"
        } else {
            // Some servers only serve advertised branches. In that case fetch their
            // history, but still read only the requested commit, never a moving name.
            if fetch(pin).is_err() {
                self.git(
                    &[
                        "fetch",
                        "--quiet",
                        "--no-tags",
                        "--no-recurse-submodules",
                        "--",
                        url,
                        "refs/heads/*:refs/remotes/registry/*",
                    ],
                    None,
                )?;
                pin
            } else {
                "FETCH_HEAD"
            }
        };
        let id = self.git(&["rev-parse", "--verify", &format!("{reference}^{{commit}}")], None)?;
        let id = io::read_to_string(id)?.trim().to_owned();
        if !is_object_id(&id) || (!pin.is_empty() && pin != id) {
            return wrong("the registry did not give the requested commit");
        }
        Ok(id)
    }

    fn populate(&self, id: &str, next: &Path) -> Found<()> {
        let mut tree = Vec::new();
        self.git(&["ls-tree", "-rz", "--full-tree", id, "--", "skills"], None)?.read_to_end(&mut tree)?;
        let bad = || Trouble::Other("expected regular files in skills/, without links or submodules".into());
        let mut files = Vec::new();
        let mut input = Vec::new();
        for row in tree.split_inclusive(|&b| b == 0) {
            let row = row.strip_suffix(&[0]).ok_or_else(bad)?;
            let at = row.iter().position(|&b| b == b'\t').ok_or_else(bad)?;
            let fields: Vec<_> = std::str::from_utf8(&row[..at]).map_err(|_| bad())?.split(' ').collect();
            let [mode @ ("100644" | "100755"), "blob", oid] = fields[..] else { return Err(bad()) };
            let name = row[at + 1..].strip_prefix(b"skills/").ok_or_else(bad)?;
            if !is_object_id(oid)
                || name.split(|&b| b == b'/').any(|p| matches!(p, b"" | b"." | b"..") || p.eq_ignore_ascii_case(b".git"))
            {
                return Err(bad());
            }
            let relative = Path::new(OsStr::from_bytes(name));
            if name.starts_with(b".") || KEEP.iter().any(|kept| relative.starts_with(kept)) {
                continue;
            }
            writeln!(input, "{oid}")?;
            files.push((relative, oid, if mode == "100755" { 0o755 } else { 0o644 }));
        }
        if files.is_empty() {
            return wrong("the registry has no installable files in skills/");
        }
        let output = self.git(&["cat-file", "--batch"], Some(&input))?;
        let mut rest = BufReader::new(output);
        for (relative, oid, mode) in files {
            self.left()?;
            let file = next.join(relative);
            fs::create_dir_all(file.parent().ok_or_else(bad)?)?;
            let bytes = pre_commit::take_blob(&mut rest, oid)?;
            OpenOptions::new().create_new(true).write(true).mode(mode).open(file)?.write_all(&bytes)?;
        }
        if !rest.fill_buf()?.is_empty() {
            return Err(bad());
        }
        Ok(())
    }
}

// Include names, permissions, empty directories, additions and deletions. The stamp
// travels with the directory in the same rename.
fn fingerprint(folder: &Path) -> Found<(String, usize)> {
    let mut entries = Vec::new();
    let mut files = 0;
    let mut todo = vec![PathBuf::new()];
    while let Some(relative) = todo.pop() {
        let mut children = fs::read_dir(folder.join(&relative))?.collect::<Result<Vec<_>, _>>()?;
        children.sort_by_key(|e| e.file_name());
        for child in children {
            let name = relative.join(child.file_name());
            let meta = child.path().symlink_metadata()?;
            // Git must account for every file, including the two we keep.
            files += usize::from(meta.is_file());
            if KEEP.iter().any(|kept| name == Path::new(kept)) {
                continue;
            }
            entries.extend(name.as_os_str().as_bytes());
            entries.push(0);
            entries.extend(meta.mode().to_be_bytes());
            if meta.is_dir() {
                todo.push(name);
            } else if meta.is_file() {
                let key = Name::new(&from_os(name.as_os_str()))?;
                let data = safe_fs::read(folder, &key, None)?.ok_or_else(|| Trouble::Late("skill disappeared".into()))?;
                entries.extend(sha256(&data).as_bytes());
            } else {
                return wrong(format!("{} is a link or special file", name.display()));
            }
        }
    }
    Ok((sha256(&entries), files))
}

fn committed(root: &Path, end: Instant, count: usize) -> bool {
    let git = |args: &[&str]| {
        let args = [&MADE[..], &["-c", "core.fsmonitor=false"], args].concat();
        let limit = end.checked_duration_since(Instant::now())?;
        let result = git_as(Env::All, root, &args, None, Some(limit)).ok()?;
        (result.well() && result.errors.is_empty()).then(|| result.text())
    };
    if git(&["rev-parse", "--show-toplevel"]) != Some(format!("{}\n", from_os(root.as_os_str()))) {
        return false;
    }
    // Ask for the size to catch missing blobs, then compare HEAD with the
    // stage-zero index. Modified files add records, --others without exclusions
    // includes ignored files, and -v exposes assume-unchanged and skip-worktree.
    let format = "--format=%(objectsize) H %(objectmode) %(objectname) 0%x09%(path)";
    let Some(tree) = git(&["ls-tree", "-rz", format, "HEAD", "--", ".agents/skills"]) else { return false };
    if !tree.ends_with('\0') || tree.split_terminator('\0').count() != count {
        return false;
    }
    let args = ["ls-files", "-vz", "--stage", "--cached", "--modified", "--others", "--", ".agents/skills"];
    let Some(files) = git(&args) else { return false };
    let mut entries = files.split_inclusive('\0');
    for row in tree.split_inclusive('\0') {
        let Some((size, entry)) = row.split_once(' ') else { return false };
        if size.parse::<u64>().is_err() || !entry.starts_with("H 100") || entries.next() != Some(entry) {
            return false;
        }
    }
    entries.next().is_none()
}

#[derive(PartialEq)]
struct Snapshot {
    digest: String,
    files: usize,
    needs_git: bool,
}

fn checked(folder: &Path) -> Found<Option<Snapshot>> {
    let Some(meta) = look::entry(folder)? else { return Ok(None) };
    if !meta.is_dir() {
        return wrong(".agents/skills must be a directory, not a link");
    }
    let (stamp, files) = fingerprint(folder)?;
    let mut bytes = [0; 65];
    let needs_git = match unix::getxattr(folder, STAMP, &mut bytes[..]) {
        Ok(n) if bytes[..n] == *stamp.as_bytes() => false,
        #[cfg(target_os = "macos")]
        Err(rustix::io::Errno::NOATTR) => stamp != sha256(&[]),
        #[cfg(target_os = "linux")]
        Err(rustix::io::Errno::NODATA) => stamp != sha256(&[]),
        _ => return wrong("local skills changed or their origin is unknown; move them aside before syncing"),
    };
    Ok(Some(Snapshot { digest: stamp, files, needs_git }))
}

fn install(root: &Path, url: &str, pin: &str) -> Found<String> {
    turns::listen()?;
    let agents = root.join(".agents");
    let parent = File::from(
        unix::open(&agents, unix::OFlags::DIRECTORY | unix::OFlags::NOFOLLOW | unix::OFlags::RDONLY, unix::Mode::empty())
            .map_err(io::Error::from)?,
    );
    parent.try_lock().map_err(|e| Trouble::Other(format!("cannot lock .agents for skills sync: {e}")))?;
    let current = agents.join("skills");
    let end = Instant::now() + Duration::from_secs(120);
    let preflight = || {
        let skills = checked(&current)?;
        if skills.as_ref().is_some_and(|s| s.needs_git && !committed(root, end, s.files)) {
            return wrong(
                "Git could not verify .agents/skills. Commit your changes, or move them aside if Git ignores them, before syncing.",
            );
        }
        Ok(skills)
    };
    let expected = preflight()?;
    let work = agents.join(format!(".sync-{}", turns::nonce()));
    DirBuilder::new().mode(0o700).create(&work)?;
    let mut retain = false;
    let result = (|| {
        let source = Registry { root, work: &work, end };
        let id = source.fetch(url, pin)?;
        let next = work.join("skills");
        fs::create_dir(&next)?;
        source.populate(&id, &next)?;
        for name in KEEP {
            let file = current.join(name);
            if let Some(meta) = look::entry(&file)? {
                if !meta.is_file() {
                    return wrong(format!("{name} must be a regular file"));
                }
                fs::hard_link(file, next.join(name))?;
            }
        }
        let (stamp, _) = fingerprint(&next)?;
        unix::setxattr(&next, STAMP, stamp.as_bytes(), XattrFlags::CREATE)
            .map_err(|e| Trouble::Other(format!("cannot record the installed skills: {e}")))?;
        if preflight()? != expected {
            return wrong("skills changed during sync");
        }
        source.left()?;
        let flags = if expected.is_some() { RenameFlags::EXCHANGE } else { RenameFlags::NOREPLACE };
        let staged = File::open(&work)?;
        let swap = || unix::renameat_with(&staged, "skills", &parent, "skills", flags);
        swap().map_err(|e| Trouble::Other(format!("cannot swap skills: {e}")))?;
        // An editor need not take our lock. Check the actual displaced tree
        // before discarding it, including a write racing the last preflight.
        if expected.is_some() && checked(&next).as_ref() != Ok(&expected) {
            if let Err(e) = swap() {
                retain = true;
                return wrong(format!("cannot restore concurrent edits ({e}); original skills saved in {}", next.display()));
            }
            return wrong("skills changed during the swap; original folder restored");
        }
        if expected.is_some_and(|s| s.needs_git) {
            let _ = writeln!(io::stdout(), "Previous skills had no install stamp and are recoverable from Git.");
        }
        Ok(id)
    })();
    if !retain && let Err(e) = fs::remove_dir_all(&work) {
        let _ = writeln!(io::stderr(), "cannot clean {}: {e}", work.display());
    }
    result
}

pub(super) fn run(args: &[String], running: Option<&str>) -> Found<u8> {
    let (root, args) = run_hooks::arguments(args, running)?;
    let sync = || {
        if !args.is_empty() {
            return wrong("Usage: sync-skills");
        }
        let root = root.canonicalize()?;
        let (url, pin) = registry(&root)?;
        let id = install(&root, &url, &pin)?;
        let _ = writeln!(io::stdout(), "Skills updated from commit {id}.");
        if pin.is_empty() {
            let _ = writeln!(io::stderr(), "WARNING: unpinned registry. Review it and set skills.registry.ref to {id}.");
        }
        Ok::<(), Trouble>(())
    };
    match sync() {
        Ok(()) => Ok(0),
        Err(e) => {
            let _ = writeln!(io::stderr(), "sync-skills: {e}");
            Ok(1)
        }
    }
}
