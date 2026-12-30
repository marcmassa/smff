//! Which programs of `PATH` are of no project, and what a process apart answers.
use std::collections::HashSet;
use std::env;
use std::ffi::OsString;
use std::path::{Path, PathBuf};
use std::process::Command;

use crate::error::{Found, wrong};
use crate::files::{at_home, real};
use crate::json::{Value, parse_bytes};
use crate::process::COMMANDS;
use crate::text::path;

const NAMES: [&str; 12] =
    ["python3", "node", "bash", "ps", "git", "sha256sum", "openssl", "shasum", "find", "readlink", "claude", "codex"];

pub struct Excluded(HashSet<PathBuf>);

impl Excluded {
    /// Those that can be looked at: who asks for them does it, and one whose disk is dead would hold it.
    pub fn folders(&self) -> Vec<PathBuf> {
        self.0.iter().filter(|one| !one.to_str().is_some_and(crate::sync::is_late)).cloned().collect()
    }

    pub fn contains(&self, file: &Path) -> bool {
        file.ancestors().any(|dir| self.0.contains(dir))
    }

    /// Keep the interpreter, process lookup and CLI help outside the project,
    /// including a program linked into an otherwise usable PATH directory. `more`: programs that are looked for too.
    pub fn paths(&self, more: &[&str]) -> OsString {
        let path = env::var_os("PATH").unwrap_or_default();
        let outside = |file: PathBuf| !self.contains(&file) && file.canonicalize().is_ok_and(|real| !self.contains(&real));
        let dirs = env::split_paths(&path).filter(|dir| {
            dir.is_absolute()
                && outside(dir.clone())
                && NAMES.iter().chain(more).all(|name| {
                    let program = dir.join(name);
                    !program.exists() || outside(program)
                })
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
    HashSet::from([path(&real(root))])
}

/// The copies that a project was seen to have (`known`), and worktrees added since the last refresh. One that does not answer is left
/// out by its name.
pub fn for_roots<'a>(
    roots: impl IntoIterator<Item = &'a String>,
    known: impl Fn(&str) -> Vec<String>,
    extra: &[PathBuf],
) -> Excluded {
    // A worktree of a dotfiles repository must not hide every personal tool.
    // Always exclude the listed folder itself. Keep order notes independent of PATH.
    let home = path(&real(&at_home("~")));
    let roots: Vec<_> = roots.into_iter().map(|root| (root, known(root))).collect();
    let found = crate::sync::each(&roots, |(root, known)| {
        let (own, known, home) = (root.to_string(), known.clone(), home.clone());
        let work = move || {
            let listed = path(&real(&own));
            let more = known.iter().map(|one| path(&real(one)));
            copies(&own).into_iter().chain(more).filter(|dir| dir == &listed || !home.starts_with(dir)).collect()
        };
        crate::sync::within(root, 2, work).unwrap_or_else(|_| vec![path(root)])
    });
    Excluded(found.into_iter().flatten().chain(extra.iter().cloned()).collect())
}

/// Include the current project even without a saved list, or if the list
/// changed after this request started. Discover worktrees without running Git.
pub fn listed_paths(root: &str, extra: &[PathBuf]) -> Found<OsString> {
    let mut roots = look::list::listed()?;
    if !roots.iter().any(|r| r == root) {
        roots.push(root.into());
    }
    Ok(for_roots(&roots, |_| Vec::new(), extra).paths(&[]))
}

pub fn ask_with_input(command: Command, name: &str, seconds: u64, input: Option<Vec<u8>>) -> Found<Value> {
    let (ok, bytes, _) = crate::process::execute_with_input(&COMMANDS, command, name, seconds, input)?;
    if ok && let Some(value) = parse_bytes(&bytes) {
        return Ok(value);
    }
    wrong(format!("{name} could not be read"))
}
