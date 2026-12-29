//! Git reads with literal paths and no inherited Git environment. Callers
//! supply the process group, order note directory and trusted command arguments.
use crate::error::{Found, Trouble, wrong};
use crate::process::Commands;
use crate::text::{decoded, from_system, lines, path, strip};
use std::collections::{BTreeSet, HashSet};
use std::ffi::OsStr;
use std::path::Path;
use std::process::Command;

const SECONDS: u64 = 20;
const OVERRIDES: [(&str, &str); 5] = [
    ("core.fsmonitor", "false"),
    ("core.hooksPath", "/dev/null"),
    ("core.preloadIndex", "false"),
    ("log.showSignature", "false"),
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

// A key like "filter.a=b.clean" must reach Git whole. Key and value travel
// separately, including empty values and non-UTF-8 bytes from Git itself.
fn settings(command: &mut Command, pairs: impl IntoIterator<Item = (String, &'static str)>) {
    let mut count = 0;
    for (key, value) in pairs {
        command.env(format!("GIT_CONFIG_KEY_{count}"), path(&key));
        command.env(format!("GIT_CONFIG_VALUE_{count}"), value);
        count += 1;
    }
    command.env("GIT_CONFIG_COUNT", count.to_string());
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

fn disabled(records: &[String]) -> Vec<(String, &'static str)> {
    let mut pairs: Vec<_> = OVERRIDES.iter().map(|&(k, v)| (k.to_owned(), v)).collect();
    for driver in filters(records) {
        for (name, value) in [("process", ""), ("clean", ""), ("smudge", ""), ("required", "false")] {
            pairs.push((format!("filter.{driver}.{name}"), value));
        }
    }
    pairs
}

/// A porcelain count is meaningful only if disabling conversions could
/// not change it. Check the index too, even when status would be empty.
/// Use Git's attribute precedence and byte paths, never a shell or argv.
pub fn change_status(commands: &Commands, notes: &Path, root: &str, search: &OsStr) -> Found<Vec<u8>> {
    let records = runs_with_path(commands, &[root], Some(search))?;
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
        let (well, attrs, err) = commands.execute_with_input(query, "git check-attr", SECONDS, Some(paths.clone()))?;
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
pub fn run(commands: &Commands, notes: &Path, root: &str, args: &[&str]) -> Found<Vec<u8>> {
    run_with_path(commands, notes, root, args, None)
}

/// Use the same search path for the config check and the command it guards.
pub(crate) fn run_with_path(
    commands: &Commands,
    notes: &Path,
    root: &str,
    args: &[&str],
    search: Option<&OsStr>,
) -> Found<Vec<u8>> {
    let Some(&name) = args.first().filter(|name| !name.starts_with('-')) else {
        return wrong("expected a Git subcommand");
    };
    let programs = if matches!(name, "status" | "archive" | "diff") {
        let records = runs_with_path(commands, &[root], search)?;
        crate::order_guard::check(notes, root, &records)?;
        records
    } else {
        Vec::new()
    };
    let mut cmd = command(root, args, search);
    settings(&mut cmd, disabled(&programs));
    checked(commands, cmd, &format!("git {name}"))
}

fn checked(commands: &Commands, command: Command, name: &str) -> Found<Vec<u8>> {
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
        crate::text::clean(line)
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
    runs_with_path(commands, roots, None)
}

fn runs_with_path(commands: &Commands, roots: &[&str], search: Option<&OsStr>) -> Found<Vec<String>> {
    let mut seen = HashSet::new();
    let mut found = Vec::new();
    for &root in roots {
        if !seen.insert(root) {
            continue;
        }
        let mut query = command(root, &["config", "--list", "--includes", "-z"], search);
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
    }
    Ok(found)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn program_settings_match_whole_names_and_initial_values() {
        for yes in [
            "include.path",
            "protocol.allow",
            "protocol.ext.allow",
            "trailer.x.cmd",
            "custom.helper",
            "difftool.a.path",
            "includeif.gitdir:/a.path",
            "pager.log",
            "url.ext::a.insteadof",
        ] {
            assert!(runs_program(yes, ""), "{yes}");
        }
        for no in [
            "helper",
            ".helper",
            "x.helper.more",
            "pager.",
            "includeif.path",
            "protocol..allow",
            "alias.x",
            "submodule.a.update",
            "core.autocrlf",
        ] {
            assert!(!runs_program(no, " !x\next::not-at-start"), "{no}");
            assert!(runs_program(no, "ext::one\ntwo"));
        }
        assert!(runs_program("alias.x", "!one\ntwo"));
        assert!(runs_program("submodule.a.update", "!"));
        assert!(!runs_program("submodule..update", "!"));
    }

    #[test]
    fn a_missing_config_root_is_an_error() {
        let absent = std::env::temp_dir().join("no such config root");
        assert!(runs(&Commands::new(1), &[&crate::text::from_os(absent.as_os_str())]).is_err());
    }

    #[test]
    fn a_command_that_fails_says_why_in_one_line() {
        let nowhere = std::env::temp_dir().join("a folder that is not there");
        let found = run(&Commands::new(1), Path::new("."), &crate::text::from_os(nowhere.as_os_str()), &["rev-parse"]);
        assert!(matches!(&found, Err(Trouble::Other(why)) if why.starts_with("cannot change to")), "{found:?}");
        assert!(run(&Commands::new(1), Path::new("."), ".", &["version"]).unwrap().starts_with(b"git version"));
    }
}
