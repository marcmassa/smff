//! A fixed reader from this build, with imports from the checkout that supplied it.
//! Neither the catalogue nor the project chooses the script or working directory.
use std::collections::HashSet;
use std::env;
use std::ffi::OsString;
use std::path::{Path, PathBuf};
use std::process::Command;

use crate::error::{Found, wrong};
use crate::json::{Json, Value, parse_bytes};
use crate::panel_git::COMMANDS;
use crate::projects::Projects;
use crate::raw::Raw;
use crate::text::path;

pub struct Excluded(HashSet<PathBuf>);

impl Excluded {
    pub fn help_input(&self) -> Vec<u8> {
        self.0.iter().map(|dir| crate::text::from_os(dir.as_os_str())).collect::<Vec<_>>().to_json().into_bytes()
    }

    pub fn contains(&self, file: &Path) -> bool {
        file.ancestors().any(|dir| self.0.contains(dir))
    }

    /// Keep the interpreter, process lookup and CLI help outside the project,
    /// including a program linked into an otherwise usable PATH directory.
    pub fn paths(&self) -> OsString {
        let path = env::var_os("PATH").unwrap_or_default();
        let outside = |file: PathBuf| file.canonicalize().is_ok_and(|real| !self.contains(&real));
        let dirs = env::split_paths(&path).filter(|dir| {
            dir.is_absolute()
                && outside(dir.clone())
                && ["python3", "node", "bash", "ps", "git", "sha256sum", "openssl", "shasum", "find", "readlink"].iter().all(
                    |name| {
                        let program = dir.join(name);
                        !program.exists() || outside(program)
                    },
                )
        });
        // An empty PATH is a search of the current directory on Unix.
        env::join_paths(dirs).ok().filter(|s| !s.is_empty()).unwrap_or_else(|| "/dev/null".into())
    }
}

/// Before the list helper runs there are no cached worktrees. Discover them
/// from Git's pointer files without starting any program from PATH.
fn copies(root: &str) -> HashSet<PathBuf> {
    if path(root).join(".git").exists()
        && let Ok(found) = crate::order_guard::copies(root)
    {
        return found;
    }
    HashSet::from([path(&crate::files::real(root))])
}

/// Callers which already hold the entire list use that snapshot. Keep known
/// copies as well as worktrees added since the last project refresh.
pub fn for_roots<'a>(roots: impl IntoIterator<Item = &'a String>, projects: Option<&Projects>, extra: &[PathBuf]) -> Excluded {
    let mut excluded = HashSet::new();
    // A worktree of a dotfiles repository must not hide every personal tool.
    // Always exclude the listed folder itself. Keep order notes independent of PATH.
    let home = path(&crate::files::real(&crate::changes::at_home("~")));
    for root in roots {
        let listed = path(&crate::files::real(root));
        let exclude = |dir: &PathBuf| dir == &listed || !home.starts_with(dir);
        excluded.extend(copies(root).into_iter().filter(exclude));
        if let Some(known) = projects.and_then(|p| p.known(root)) {
            excluded.extend(folders(&known.raw).into_iter().filter(exclude));
        }
    }
    excluded.extend(extra.iter().cloned());
    Excluded(excluded)
}

/// Include the current project even without a saved list, or if the list
/// changed after this request started. Discover worktrees without running Git.
pub fn listed_paths(root: &str, extra: &[PathBuf]) -> Found<OsString> {
    let mut roots = crate::list::unresolved()?;
    if !roots.iter().any(|r| r == root) {
        roots.push(root.into());
    }
    Ok(for_roots(&roots, None, extra).paths())
}

pub fn folders(raw: &Raw) -> Vec<PathBuf> {
    std::iter::once(&raw.root)
        .chain(raw.worktrees.iter().map(|one| &one.path))
        .map(|root| path(&crate::files::real(root)))
        .collect()
}

pub fn reader(script: &'static str, paths: &OsString) -> Command {
    let mut command = Command::new("python3");
    command.current_dir("/").env("PATH", paths).args([
        "-I",
        "-B",
        "-S",
        "-c",
        script,
        concat!(env!("CARGO_MANIFEST_DIR"), "/../.agents/lib"),
    ]);
    command
}

pub fn ask(command: Command, name: &str, seconds: u64) -> Found<Value> {
    ask_with_input(command, name, seconds, None)
}

pub fn ask_with_input(command: Command, name: &str, seconds: u64, input: Option<Vec<u8>>) -> Found<Value> {
    let (ok, bytes, _) = COMMANDS.execute_with_input(command, name, seconds, input)?;
    if ok && let Some(value) = parse_bytes(&bytes) {
        return Ok(value);
    }
    wrong(format!("{name} could not be read"))
}
