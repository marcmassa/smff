//! Git reads with literal paths and no inherited Git environment. Callers
//! supply the process group, order note directory and trusted command arguments.
use crate::error::{Found, Trouble, wrong};
use crate::process::{Commands, execute_with_input};
use crate::text::{from_system, path};
use base::git::{checked, disabled, running, settings};
use std::collections::{BTreeSet, HashSet};
use std::ffi::OsStr;
use std::path::Path;
use std::process::Command;

const SECONDS: u64 = 20;
/// Without a protocol that is allowed, a clone with missing objects cannot ask for them.
const QUIET: [(&str, &str); 5] = [
    ("GIT_OPTIONAL_LOCKS", "0"),
    ("GIT_NO_LAZY_FETCH", "1"),
    ("GIT_ALLOW_PROTOCOL", ""),
    ("GIT_TERMINAL_PROMPT", "0"),
    ("LC_ALL", "C"),
];

fn command(root: &str, args: &[&str], search: Option<&OsStr>) -> Command {
    let mut command = Command::new("git");
    if let Some(paths) = search {
        command.env("PATH", paths);
    }
    command.args(["--no-pager", "--literal-pathspecs"]);
    command.arg("-C").arg(path(root));
    let rest = if let ["diff", rest @ ..] = args {
        command.args(["diff", "--no-ext-diff", "--no-textconv"]);
        rest
    } else {
        args
    };
    command.args(rest.iter().map(|arg| path(arg)));
    for (name, _) in std::env::vars_os().filter(|(name, _)| name.as_encoded_bytes().starts_with(b"GIT_")) {
        command.env_remove(name);
    }
    command.envs(QUIET);
    command
}

fn filters(records: &[String]) -> BTreeSet<&str> {
    records
        .iter()
        .filter_map(|record| {
            let key = record.split('\n').next()?;
            let (driver, kind) = key.rsplit_once('.')?;
            matches!(kind, "process" | "clean" | "smudge").then(|| driver.strip_prefix("filter.")).flatten()
        })
        .collect()
}

/// A porcelain count is meaningful only if disabling conversions could
/// not change it. Check the index too, even when status would be empty.
/// Use Git's attribute precedence and byte paths, never a shell or argv.
pub fn change_status(commands: &Commands, notes: &Path, root: &str, search: &OsStr) -> Found<Vec<u8>> {
    let records = runs(commands, &[root], Some(search))?;
    crate::order_guard::check(notes, root, &records)?;
    let guarded = |args: &[&str]| {
        let mut cmd = command(root, args, Some(search));
        settings(&mut cmd, disabled(&records));
        cmd
    };
    let drivers = filters(&records);
    if !drivers.is_empty() {
        let files = guarded(&["ls-files", "--cached", "--others", "--exclude-standard", "-z"]);
        let (well, paths, err) = commands.execute(files, "git ls-files", SECONDS)?;
        if !well || !err.is_empty() || (!paths.is_empty() && !paths.ends_with(&[0])) {
            return wrong("Git could not list paths for the filter check");
        }
        let query = guarded(&["check-attr", "-z", "--stdin", "filter"]);
        let (well, attrs, err) = execute_with_input(commands, query, "git check-attr", SECONDS, Some(paths.clone()))?;
        if !well || !err.is_empty() {
            return wrong("Git could not check filter attributes");
        }
        check_attributes(&paths, &attrs, &drivers)?;
    }
    let status =
        guarded(&["status", "--porcelain=v1", "-z", "--untracked-files=all", "--find-renames", "--ignore-submodules=dirty"]);
    checked(commands, status, "git status")
}

fn check_attributes(paths: &[u8], attrs: &[u8], drivers: &BTreeSet<&str>) -> Found<()> {
    let mut fields = attrs.split(|&b| b == 0);
    for file in paths.split(|&b| b == 0).filter(|p| !p.is_empty()) {
        if fields.next() != Some(file) || fields.next() != Some(&b"filter"[..]) {
            return wrong("Git returned incomplete filter attributes");
        }
        let Some(value) = fields.next() else { return wrong("Git returned no filter name") };
        let name = from_system(value);
        if drivers.contains(name.as_str()) {
            return Err(Trouble::Refused(format!(
                "Changes are unknown because Git filter {} is disabled",
                crate::text::visible(&name, false)
            )));
        }
    }
    if fields.next() != Some(&[][..]) || fields.next().is_some() {
        return wrong("Unexpected Git filter attributes");
    }
    Ok(())
}

/// A read using a fixed command chosen by the caller. Never take argv from
/// the repository. A note may veto the read, but cannot enable any driver.
/// Use the same search path for the config check and the command it guards.
pub(crate) fn run(commands: &Commands, notes: &Path, root: &str, args: &[&str], search: Option<&OsStr>) -> Found<Vec<u8>> {
    let Some(&name) = args.first().filter(|name| !name.starts_with('-')) else {
        return wrong("expected a Git subcommand");
    };
    let programs = if matches!(name, "status" | "archive" | "diff") {
        let records = runs(commands, &[root], search)?;
        crate::order_guard::check(notes, root, &records)?;
        records
    } else {
        Vec::new()
    };
    let mut cmd = command(root, args, search);
    settings(&mut cmd, disabled(&programs));
    checked(commands, cmd, &format!("git {name}"))
}

/// The settings of each root that run something, by `base::git`.
fn runs(commands: &Commands, roots: &[&str], search: Option<&OsStr>) -> Found<Vec<String>> {
    let mut seen = HashSet::new();
    let mut found = Vec::new();
    for root in roots.iter().filter(|root| seen.insert(**root)) {
        found.extend(running(commands, command(root, &["config", "--list", "--includes", "-z"], search))?);
    }
    Ok(found)
}

#[cfg(test)]
#[path = "../tests/unit/git.rs"]
mod tests;
