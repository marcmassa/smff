//! Git reads with literal paths and no inherited Git environment. Callers
//! supply the process group, order note directory and trusted command arguments.
use crate::error::{Found, Trouble, wrong};
use crate::process::Commands;
use crate::text::{decoded, from_system, lines, path, strip};
use std::collections::{BTreeSet, HashSet};
use std::path::Path;
use std::process::Command;

const SECONDS: u64 = 20;
const OVERRIDES: [(&str, &str); 10] = [
    ("color.status", "never"),
    ("core.fsmonitor", "false"),
    ("core.hooksPath", "/dev/null"),
    ("core.preloadIndex", "false"),
    ("log.showSignature", "false"),
    ("format.pretty", "medium"),
    ("diff.submodule", "short"),
    ("status.submoduleSummary", "false"),
    ("submodule.recurse", "false"),
    ("safe.bareRepository", "explicit"),
];
/// Without a protocol that is allowed, a clone with missing objects cannot ask for them.
const QUIET: [(&str, &str); 5] = [
    ("GIT_OPTIONAL_LOCKS", "0"),
    ("GIT_NO_LAZY_FETCH", "1"),
    ("GIT_ALLOW_PROTOCOL", ""),
    ("GIT_TERMINAL_PROMPT", "0"),
    ("LC_ALL", "C"),
];

fn command(root: &str, args: &[&str]) -> Command {
    let mut command = Command::new("git");
    command.args(["--no-pager", "--literal-pathspecs"]);
    command.arg("-C").arg(path(root));
    command.arg(args[0]);
    if matches!(args[0], "diff" | "log" | "show") {
        command.args(["--no-ext-diff", "--no-textconv", "--no-color"]);
    }
    if matches!(args[0], "diff" | "status") {
        command.arg("--ignore-submodules=dirty");
    }
    command.args(args[1..].iter().map(|arg| path(arg)));
    for (name, _) in std::env::vars_os().filter(|(name, _)| name.as_encoded_bytes().starts_with(b"GIT_")) {
        command.env_remove(name);
    }
    command.envs(QUIET);
    command
}

// A key like "filter.a=b.clean" must reach Git whole. Key and value travel
// separately, including empty values and non-UTF-8 bytes from Git itself.
pub fn settings(command: &mut Command, pairs: impl IntoIterator<Item = (String, &'static str)>) {
    let mut count = 0;
    for (key, value) in pairs {
        command.env(format!("GIT_CONFIG_KEY_{count}"), path(&key));
        command.env(format!("GIT_CONFIG_VALUE_{count}"), value);
        count += 1;
    }
    command.env("GIT_CONFIG_COUNT", count.to_string());
}

pub fn disabled(records: &[String]) -> Vec<(String, &'static str)> {
    let mut pairs: Vec<_> = OVERRIDES.iter().map(|&(k, v)| (k.to_owned(), v)).collect();
    let mut drivers = BTreeSet::new();
    for record in records {
        let key = record.split('\n').next().unwrap();
        if let Some(hook) = key.strip_suffix(".command")
            && hook.starts_with("hook.")
            && drivers.insert(hook)
        {
            pairs.push((format!("{hook}.enabled"), "false"));
        }
        if let Some((driver, "process" | "clean" | "smudge")) = key.rsplit_once('.')
            && driver.starts_with("filter.")
            && drivers.insert(driver)
        {
            for (name, value) in [("process", ""), ("clean", ""), ("smudge", ""), ("required", "false")] {
                pairs.push((format!("{driver}.{name}"), value));
            }
        }
    }
    pairs
}

fn revision(s: &str) -> bool {
    s == "HEAD" || matches!(s.len(), 40 | 64) && s.bytes().all(|b| b.is_ascii_hexdigit())
}

// Review every new form here, including its values. Formats can request a
// signature check, and even a read can take options that write to a file.
fn allowed(args: &[&str]) -> bool {
    match args {
        ["version"]
        | ["worktree", "list", "--porcelain"]
        | ["worktree", "list", "--porcelain", "-z"]
        | ["config", "--list", "--show-origin", "--includes", "-z"]
        | ["for-each-ref", "--format=%(objectname) %(refname:lstrip=2)", "refs/heads"] => true,
        ["archive", "--format=tar", tree] => revision(tree),
        ["rev-parse", rest @ ..] => rest.iter().all(|s| {
            matches!(*s, "--is-inside-work-tree" | "--show-cdup" | "--git-common-dir" | "--show-toplevel" | "--verify" | "HEAD")
        }),
        [cmd @ ("status" | "ls-files" | "log" | "show" | "diff"), rest @ ..] => {
            let mut args = rest.splitn(2, |s| *s == "--");
            args.next().unwrap().iter().all(|s| option(cmd, s)) && args.flatten().all(|s| crate::files::plain_path(s))
        }
        _ => false,
    }
}

fn option(cmd: &str, s: &str) -> bool {
    match cmd {
        "status" => {
            matches!(s, "--porcelain" | "--porcelain=v1" | "-z" | "--untracked-files=all")
                || matches!(s, "--find-renames" | "--ignore-submodules=dirty")
        }
        "ls-files" => matches!(s, "-s" | "-o" | "--directory" | "--exclude-standard" | "-z"),
        "diff" | "log" | "show" if revision(s) || matches!(s, "-z" | "--no-color" | "--no-ext-diff" | "--no-textconv") => true,
        "diff" => matches!(s, "--stat" | "--name-only" | "--name-status" | "--cached" | "--ignore-submodules=dirty"),
        "log" | "show" => {
            matches!(s, "-p" | "-U0" | "--branches" | "--encoding=UTF-8" | "--no-walk" | "--ignore-missing")
                || matches!(s, "--format=%H" | "--format=%H%x00%P%x00%ct%x00%B" | "--format=%x00%H %ct" | "--format=%H %P")
                || s.strip_prefix("--max-count=").is_some_and(|n| n.parse::<u32>().is_ok())
        }
        _ => false,
    }
}

/// Read at the top of a working tree. A note may veto the read, but cannot enable any driver.
pub fn run(commands: &Commands, notes: &Path, root: &str, args: &[&str]) -> Found<Vec<u8>> {
    run_with_torn(commands, notes, root, args, Err)
}

/// Decide on each torn note. Only Ok(()) permits this read to continue.
pub fn run_with_torn(
    commands: &Commands,
    notes: &Path,
    root: &str,
    args: &[&str],
    decide: impl FnMut(Trouble) -> Found<()>,
) -> Found<Vec<u8>> {
    if !allowed(args) {
        return wrong("unsupported Git read");
    }
    if args == ["version"] {
        return checked(commands, command(root, args), "git version");
    }
    let records = runs(commands, &[root])?;
    crate::order_guard::check_with(notes, root, &records, decide)?;
    let guarded = |args: &[&str]| {
        let mut cmd = command(root, args);
        settings(&mut cmd, disabled(&records));
        checked(commands, cmd, &format!("git {}", args[0]))
    };
    // Ask Git itself to resolve core.worktree (relative to its administration
    // directory, with includes, overrides and linked worktrees).
    let top = guarded(&["rev-parse", "--show-toplevel"])?;
    let Some(top) = top.strip_suffix(b"\n") else { return wrong("unknown Git root") };
    if !crate::order_guard::same(&path(root), &path(&from_system(top))) {
        return wrong("Git worktree is outside the requested root");
    }
    guarded(args)
}

pub fn checked(commands: &Commands, command: Command, name: &str) -> Found<Vec<u8>> {
    let (well, said, why) = match commands.execute(command, name, SECONDS) {
        Err(Trouble::Missing(_)) => return wrong("git is not installed"),
        ended => ended?,
    };
    // Git can exit successfully after skipping unreadable configuration.
    // Never use a partial snapshot to authorize a subsequent command.
    if name == "git config" && !why.is_empty() {
        return wrong("Git could not read settings without diagnostics");
    }
    if well {
        return Ok(said);
    }
    let why = decoded(&why);
    let first = lines(&why).find(|line| !strip(line).is_empty()).map(|line| {
        let line = line.strip_prefix("fatal: ").or_else(|| line.strip_prefix("error: ")).unwrap_or(line);
        crate::text::visible(crate::text::cut(line, 200), false)
    });
    wrong(first.unwrap_or_else(|| format!("{name} fails")))
}

/// git_state.RUNS on the name and value as Git writes them. Section and variable
/// names are already lowercase. Subsections and values are case sensitive.
pub fn runs_program(key: &str, value: &str) -> bool {
    let named = |text: &str, prefix: &str| text.starts_with(prefix) && text.len() > prefix.len();
    if value.starts_with("ext::") || key.starts_with("url.ext::") || named(key, "pager.") {
        return true;
    }
    let Some((section, word)) = key.rsplit_once('.') else { return false };
    if section.is_empty() {
        return false;
    }
    if value.starts_with('!') && (named(key, "alias.") || word == "update" && named(section, "submodule.")) {
        return true;
    }
    match word {
        "path" => section == "include" || ["includeif.", "mergetool.", "difftool."].iter().any(|prefix| named(section, prefix)),
        "allow" => section == "protocol" || named(section, "protocol."),
        "fsmonitor"
        | "hookspath"
        | "sshcommand"
        | "pager"
        | "editor"
        | "askpass"
        | "gitproxy"
        | "alternaterefscommand"
        | "helper"
        | "program"
        | "defaultkeycommand"
        | "clean"
        | "smudge"
        | "process"
        | "external"
        | "command"
        | "cmd"
        | "textconv"
        | "driver"
        | "difffilter"
        | "packobjectshook"
        | "recentobjectshook"
        | "uploadpack"
        | "receivepack"
        | "vcs" => true,
        _ => false,
    }
}

/// The original NUL-separated records, including duplicates, from each distinct
/// root. Do not mix our own overrides into the settings being inspected.
/// A failed read refuses the entire snapshot, even after partial output.
pub fn runs(commands: &Commands, roots: &[&str]) -> Found<Vec<String>> {
    let mut seen = HashSet::new();
    let mut found = Vec::new();
    for &root in roots {
        if !seen.insert(root) {
            continue;
        }
        if !path(root).is_dir() {
            return wrong("cannot change to Git root");
        }
        crate::order_guard::common(&path(root).join(".git"))?;
        let query = command(root, &["config", "--list", "--includes", "-z"]);
        found.extend(running(commands, query)?);
    }
    Ok(found)
}

/// The records that run a program, of what a `git config --list -z` says.
pub fn running(commands: &Commands, mut query: Command) -> Found<Vec<String>> {
    let mut found = Vec::new();
    // Refuse an older Git that ignores the environment, and any partial
    // response. The final record also makes an empty config unambiguous.
    settings(&mut query, [("smff.readguard".into(), "1")]);
    let output = checked(commands, query, "git config").map_err(|why| Trouble::Other(format!("git config: {why}")))?;
    let Some(output) = output.strip_suffix(b"smff.readguard\n1\0") else {
        return wrong("git config did not confirm environment settings");
    };
    if !output.is_empty() && !output.ends_with(&[0]) {
        return wrong("git config returned an incomplete setting");
    }
    for record in output.split(|&byte| byte == 0).filter(|record| !record.is_empty()) {
        let record = from_system(record);
        // A valueless option has no LF. Preserve that distinction in the result.
        let (key, value) = record.split_once('\n').unwrap_or((&record, ""));
        if runs_program(key, value) {
            found.push(record);
        }
    }
    Ok(found)
}

#[cfg(test)]
#[path = "../tests/unit/git.rs"]
mod tests;
