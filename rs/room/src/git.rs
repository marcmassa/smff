//! Git reads must not refresh the index (that would make every copy recent).
use std::collections::{BTreeSet, HashSet};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, Output, Stdio};
use std::{env, fs, thread};

use base::error::{Found, Trouble, wrong};
use base::git::{disabled, settings};
use kernel::{git_state, optional};

pub fn unknown() -> Trouble {
    Trouble::Other("unknown".into())
}

pub struct Git<'a> {
    root: &'a Path,
    config: Vec<String>,
}

impl<'a> Git<'a> {
    pub fn at(root: &'a Path) -> Found<Self> {
        let mut git = Self { root, config: vec![] };
        git.config = git.run(&["config", "--null", "--list"])?.split_terminator('\0').map(String::from).collect();
        Ok(git)
    }
    fn command(&self) -> Command {
        let mut cmd = Command::new("git");
        for (k, _) in env::vars_os().filter(|(k, _)| k.as_encoded_bytes().starts_with(b"GIT_")) {
            cmd.env_remove(k);
        }
        cmd.arg("-C")
            .arg(self.root)
            .arg("--no-replace-objects")
            .env("GIT_OPTIONAL_LOCKS", "0")
            .env("GIT_NO_LAZY_FETCH", "1")
            .env("GIT_ALLOW_PROTOCOL", "")
            .env("GIT_TERMINAL_PROMPT", "0")
            .env("LC_ALL", "C")
            .stdin(Stdio::null());
        settings(&mut cmd, disabled(&self.config));
        cmd
    }
    fn text(out: Output) -> Found<String> {
        if !out.status.success() || !out.stderr.is_empty() {
            return Err(unknown());
        }
        String::from_utf8(out.stdout).map_err(|_| unknown())
    }
    pub fn run(&self, args: &[&str]) -> Found<String> {
        Self::text(self.command().args(args).output()?)
    }
    pub fn ignored(&self, path: &str) -> Found<bool> {
        self.test(&["check-ignore", "-q", "--", &format!("./{path}")])
    }
    fn test(&self, args: &[&str]) -> Found<bool> {
        match self.command().args(args).output()?.status.code() {
            Some(n @ (0 | 1)) => Ok(n == 0),
            _ => Err(unknown()),
        }
    }
    fn feed(&self, args: &[&str], input: String) -> Found<String> {
        let mut child = self.command().args(args).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped()).spawn()?;
        let mut pipe = child.stdin.take().ok_or_else(unknown)?;
        let send = thread::spawn(move || pipe.write_all(input.as_bytes()));
        let result = child.wait_with_output()?;
        send.join().map_err(|_| unknown())??;
        Self::text(result)
    }
    pub fn list(&self) -> Found<Vec<Entry>> {
        let rows = self.run(&["worktree", "list", "--porcelain", "-z"])?;
        let mut entries = vec![];
        for row in rows.split("\0\0").filter(|row| !row.is_empty()) {
            let mut fields = row.split('\0');
            let path = PathBuf::from(fields.next().and_then(|v| v.strip_prefix("worktree ")).ok_or_else(unknown)?);
            if !path.is_absolute() {
                return Err(unknown());
            }
            let mut entry = Entry { path, ..Entry::default() };
            for field in fields {
                if let Some(head) = field.strip_prefix("HEAD ") {
                    entry.head = head.into()
                } else if let Some(branch) = field.strip_prefix("branch refs/heads/") {
                    entry.branch = Some(branch.into())
                } else if field.starts_with("locked") {
                    entry.locked = true
                } else if field != "detached" {
                    entry.invalid = true
                }
            }
            entries.push(entry);
        }
        if entries.is_empty() {
            return wrong("no working copies");
        }
        Ok(entries)
    }

    pub fn line(&self) -> Found<Option<String>> {
        let manifest = optional::manifest(self.root)?;
        let setting = manifest
            .get("proofs")
            .and_then(|p| p.get("main_line"))
            .and_then(|v| v.text())
            .map(String::from)
            .or_else(|| env::var("HARNESS_MAIN_BRANCH").ok().filter(|s| !s.is_empty()));
        let refs = self.run(&["for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes/origin"])?;
        let mut candidates = vec![];
        let names = ["main", "master", "trunk", "develop"];
        let choices = match setting.as_deref() {
            Some(name) => vec![name.strip_prefix("origin/").unwrap_or(name)],
            None => names.to_vec(),
        };
        for name in choices {
            for prefix in ["refs/heads/", "refs/remotes/origin/"] {
                let full = format!("{prefix}{name}");
                if refs.lines().any(|r| r == full) {
                    candidates.push(full);
                    break;
                }
            }
        }
        Ok(if candidates.len() == 1 { candidates.pop() } else { None })
    }
    pub fn joined(&self, line: Option<&str>, head: &str) -> Found<bool> {
        let Some(line) = line else { return Ok(false) };
        self.test(&["merge-base", "--is-ancestor", head, line])
    }

    pub fn state(&self, admin: &Path, head: &str) -> Found<State> {
        if self.run(&["rev-parse", "HEAD"])?.trim_end() != head || !git_state::is_object_id(head) {
            return Err(unknown());
        }
        let mut state = State::default();
        for mark in [
            "MERGE_HEAD",
            "rebase-merge",
            "rebase-apply",
            "BISECT_START",
            "CHERRY_PICK_HEAD",
            "REVERT_HEAD",
            "sequencer",
            "index.lock",
        ] {
            if admin.join(mark).try_exists()? {
                state.block = Some("operation");
            }
        }
        let status = self.run(&["status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignore-submodules=none"])?;
        if !status.is_empty() {
            state.block = Some("changes");
            state.changes = status.split_terminator('\0').map(String::from).collect()
        }
        for row in self.run(&["ls-files", "-v", "--stage", "-z"])?.split_terminator('\0') {
            let (flags, path) = row.split_once('\t').ok_or_else(unknown)?;
            if !flags.starts_with("H ") {
                state.block = Some("hidden");
                state.changes.push(row.into())
            }
            if flags.starts_with("H 160000 ") {
                state.block = Some("submodule")
            }
            state.tracked.insert(path.to_owned());
        }
        state.ignored = self
            .run(&["ls-files", "-z", "--others", "--ignored", "--exclude-standard"])?
            .split_terminator('\0')
            .map(String::from)
            .collect();
        let modules = admin.join("modules");
        if modules.try_exists()? && modules.read_dir()?.next().is_some() {
            state.block = Some("submodule");
        }
        state.only = self.unique(admin, head)?;
        Ok(state)
    }

    // Include both ends of each move, even a commit that a reset left behind.
    fn unique(&self, admin: &Path, head: &str) -> Found<Vec<String>> {
        let mut ids = BTreeSet::from([head.to_string()]);
        for (name, count) in [("logs/HEAD", 2), ("ORIG_HEAD", 1), ("FETCH_HEAD", 1)] {
            if let Some(bytes) = kernel::look::read(&admin.join(name), 32 << 20)? {
                for row in std::str::from_utf8(&bytes).map_err(|_| unknown())?.lines() {
                    let mut fields = row.split_whitespace();
                    for _ in 0..count {
                        let id = fields.next().filter(|id| git_state::is_object_id(id)).ok_or_else(unknown)?;
                        if !id.bytes().all(|b| b == b'0') {
                            ids.insert(id.into());
                        }
                    }
                }
            }
        }
        ids.extend(
            self.run(&["for-each-ref", "--format=%(objectname)", "refs/worktree", "refs/bisect", "refs/rewritten"])?
                .lines()
                .map(String::from),
        );
        let input = ids.iter().map(|id| format!("{id}\n")).collect();
        let outside = self.feed(&["rev-list", "--stdin", "--not", "--branches", "--tags", "--remotes"], input)?;
        Ok(outside.lines().filter(|id| ids.contains(*id)).map(String::from).collect())
    }

    pub fn admin(&self, common: &Path, main: bool) -> Found<PathBuf> {
        let dot = self.root.join(".git");
        if self.root.canonicalize()? != self.root || dot.symlink_metadata()?.is_symlink() {
            return Err(unknown());
        }
        let admin = PathBuf::from(self.run(&["rev-parse", "--absolute-git-dir"])?.trim_end_matches('\n'));
        if admin.canonicalize()? != admin || git_state::common_folder(self.root)?.as_deref() != Some(common) {
            return Err(unknown());
        }
        if !main
            && (admin.parent() != Some(&common.join("worktrees"))
                || fs::read_to_string(admin.join("gitdir"))?.trim_end_matches('\n') != dot.to_str().ok_or_else(unknown)?)
        {
            return Err(unknown());
        }
        Ok(admin)
    }
}

#[derive(Default)]
pub struct Entry {
    pub path: PathBuf,
    pub branch: Option<String>,
    pub head: String,
    pub locked: bool,
    pub invalid: bool,
}

#[derive(Default)]
pub struct State {
    pub changes: Vec<String>,
    pub only: Vec<String>,
    pub tracked: HashSet<String>,
    pub ignored: HashSet<String>,
    pub block: Option<&'static str>,
}
