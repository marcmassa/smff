//! One command of Git, with a limit and with nothing in it that runs a program of others.
use std::ffi::OsString;
use std::os::unix::ffi::OsStrExt;
use std::path::{Path, PathBuf};
use std::process::Command;

use base::error::{Found, Trouble, wrong};
use base::process::Commands;
use base::text::{cut, decoded, from_os, from_system, lines, path, strip, visible};
use kernel::git_state::is_object_id;

/// Every Git of this crate: who takes the signals of the process calls its `stop`.
pub static GIT: Commands = Commands::new(4);
pub const SECONDS: u64 = 20;
/// The mode of a submodule, and of what is not there.
pub const LINK: &str = "160000";
pub const NOTHING: &str = "000000";

/// Without a protocol that is allowed, a clone with missing objects asks no server for them.
const QUIET: [(&str, &str); 7] = [
    ("LC_ALL", "C"),
    ("GIT_OPTIONAL_LOCKS", "0"),
    ("GIT_NO_LAZY_FETCH", "1"),
    ("GIT_ALLOW_PROTOCOL", ""),
    ("GIT_TERMINAL_PROMPT", "0"),
    ("GIT_NO_REPLACE_OBJECTS", "1"),
    ("GIT_ADVICE", "0"), // a hint would be heard as a warning
];
/// The first two run a program. The third would write a part of the new index in the project, the next warns of each end of line
/// that Git changes, and in Git 2.39 the last wins over `QUIET`.
const OFF: [(&str, &str); 5] = [
    ("core.fsmonitor", "false"),
    ("core.hooksPath", "/dev/null"),
    ("core.splitIndex", "false"),
    ("core.safecrlf", "false"),
    ("core.useReplaceRefs", "false"),
];
pub type Settings = Vec<(String, String)>;

/// Git says it for each pattern that it leaves out, in two lines, and goes on as if it was not there.
const HARMLESS: [&str; 2] =
    ["warning: Negative patterns are ignored in git attributes", "Use '\\!' for literal leading exclamation."];
/// `Commands` keeps no more of what a program says of its errors.
const HEARD: usize = 4000;

/// The words of Git for an error of the project, and what the person can do.
const WAYS: [(&str, &str); 3] = [
    ("Too many levels of symbolic links", "Git does not read this file when it is a link: put the file itself in its place"),
    ("clean filter '", "its setting `required` asks for a program that is not set: install it, or take that setting away"),
    ("object directory ", "take its line away from that file, or bring the folder back"),
];

fn trouble(errors: &[u8]) -> String {
    let text = decoded(errors);
    let harmless = |line: &str| HARMLESS.iter().any(|one| *one == line || errors.len() >= HEARD && one.starts_with(line));
    let mut all = lines(&text).filter(|line| !strip(line).is_empty() && !harmless(line));
    let Some(first) = all.next() else {
        return if errors.len() < HEARD { String::new() } else { "it has too many warnings to hear all of them".into() };
    };
    let first = first.strip_prefix("fatal: ").or_else(|| first.strip_prefix("error: ")).unwrap_or(first);
    let way = WAYS.iter().find(|(words, _)| first.contains(words)).map(|(_, way)| format!(". {way}"));
    visible(cut(first, 300), false) + &way.unwrap_or_default()
}

/// The branches of here, those of each server, as last fetched, and what `git replace` made. It opens no commit: one that is missing
/// would end it.
pub const TIPS: [&str; 5] = ["for-each-ref", "--format=%(objectname) %(refname)", "refs/heads", "refs/remotes", "refs/replace"];
/// What Git ignores in a folder, a folder of them as one.
pub const IGNORED: [&str; 6] = ["ls-files", "--others", "--ignored", "--exclude-standard", "--directory", "-z"];
/// A commit, its date, who made it and its first line. No part of the format asks for a signature, which would run a program.
pub const ABOUT: [&str; 5] = ["rev-list", "--no-walk", "--no-commit-header", "--format=%H%x00%ct%x00%an%x00%s%x00", "--stdin"];

/// The commands that look, each one whole: none goes into a submodule, where the settings of others count. One that writes an
/// index needs an `index` of its own. Look at every option of a new one.
fn allowed(args: &[&str], index: bool) -> bool {
    match args {
        ["rev-parse", "--show-toplevel" | "--show-object-format"]
        | ["rev-parse", "--path-format=absolute", "--git-common-dir"]
        | ["config", "--list", "--includes", "-z"]
        | ["config", "--show-scope", "-z", "--get", "core.excludesFile"]
        | ["ls-files", "-s", "-v", "-z", "--debug"]
        | ["ls-files", "--others", "--exclude-standard", "-z"]
        | ["check-attr", "-z", "--stdin", "filter"]
        | ["check-ignore", "-z", "-v", "-n", "--stdin"]
        | ["cat-file", "--batch-check=%(objectsize)" | "--batch-check=%(objectname) %(objecttype)"]
        | ["worktree", "list", "--porcelain", "-z"]
        | ["rev-list", "--stdin"]
        | ["rev-list", "--first-parent", "--timestamp", "--reverse", "--stdin"] => true,
        ["for-each-ref", rest @ ..] => *rest == TIPS[1..],
        ["ls-files", "--others", "--ignored", ..] => *args == IGNORED,
        ["rev-list", rest @ ..] => *rest == ABOUT[1..],
        ["read-tree", tree] => index && is_object_id(tree),
        ["update-index", "--force-remove" | "--add", "-z", "--stdin"]
        | ["update-index", "-z", "--index-info"]
        | ["write-tree", "--missing-ok"] => index,
        ["ls-tree", "-r", "-z", id] | ["cat-file", "blob" | "commit", id] => is_object_id(id),
        ["merge-base", all @ ..] => (2..=3).contains(&all.len()) && all.iter().all(|one| is_object_id(one)),
        ["diff-tree", "-r", "-z", "--raw", "--numstat", "--no-renames", one, other]
        | ["diff-tree", "-r", "-p", "--text", "--no-renames", "--full-index", one, other, "--", _] => {
            is_object_id(one) && is_object_id(other)
        }
        [from, "merge-tree", "--write-tree", "-z", "--no-messages", onto, commit] => {
            from.strip_prefix("--attr-source=") == Some(onto) && is_object_id(onto) && is_object_id(commit)
        }
        _ => false,
    }
}

pub struct Ended {
    pub asked: String,
    pub well: bool,
    pub out: Vec<u8>,
    pub why: String,
}

impl Ended {
    /// What it gives. A warning is an error too: with one, Git goes on without what it could not read.
    pub fn whole(self) -> Found<Vec<u8>> {
        match (self.well, self.why.is_empty()) {
            (true, true) => Ok(self.out),
            (false, true) => wrong(format!("git {} fails", self.asked)),
            _ => wrong(format!("git {}: {}", self.asked, self.why)),
        }
    }

    /// None when it fails without a word: there is no such thing.
    pub fn found(self) -> Found<Option<Vec<u8>>> {
        if !self.well && self.out.is_empty() && self.why.is_empty() { Ok(None) } else { self.whole().map(Some) }
    }
}

#[derive(Clone)]
pub struct Git {
    folder: PathBuf,
    settings: Settings,
    more: Vec<(&'static str, OsString)>,
}

impl Git {
    pub fn new(folder: &Path, settings: Settings) -> Self {
        Self { folder: folder.to_owned(), settings, more: Vec::new() }
    }

    pub fn with(mut self, name: &'static str, value: impl Into<OsString>) -> Self {
        self.more.push((name, value.into()));
        self
    }

    /// The filters that some setting gives a program to.
    pub fn filters(&self) -> impl Iterator<Item = &str> {
        self.settings.iter().filter_map(|(key, _)| Some(key.strip_prefix("filter.")?.rsplit_once('.')?.0))
    }

    /// `input` is a file: `Commands` gives its programs nothing to read, so a shell opens it, and Git takes its place.
    pub fn end(&self, args: &[&str], input: Option<&Path>) -> Found<Ended> {
        if !allowed(args, self.more.iter().any(|(name, _)| *name == "GIT_INDEX_FILE")) {
            return wrong(format!("git {} is not one of the commands that look", seen(&args.join(" "))));
        }
        self.run(args, input)
    }

    /// Any command, for the tests of what is off in the settings.
    #[cfg(feature = "probe")]
    pub fn free(&self, args: &[&str]) -> Found<Vec<u8>> {
        self.run(args, None)?.whole()
    }

    fn run(&self, args: &[&str], input: Option<&Path>) -> Found<Ended> {
        let mut command = match input {
            None => Command::new("git"),
            Some(file) => {
                let mut shell = Command::new("/bin/sh");
                shell.args(["-c", "exec git \"$@\" <\"$0\""]).arg(file);
                shell
            }
        };
        // `check-ignore` takes its names so already, and refuses to be told.
        let literal = if args[0] == "check-ignore" { "--no-pager" } else { "--literal-pathspecs" };
        command.args(["--no-pager", literal, "-C"]).arg(&self.folder).args(args.iter().map(|one| path(one)));
        for (name, _) in std::env::vars_os().filter(|(name, _)| name.as_bytes().starts_with(b"GIT_")) {
            command.env_remove(name);
        }
        command.envs(QUIET).env("GIT_CONFIG_COUNT", self.settings.len().to_string());
        // Not with `-c`, which ends a name at its first `=`.
        for (at, (name, value)) in self.settings.iter().enumerate() {
            command.env(format!("GIT_CONFIG_KEY_{at}"), path(name)).env(format!("GIT_CONFIG_VALUE_{at}"), path(value));
        }
        command.envs(self.more.iter().map(|(name, value)| (name, value)));
        let asked = args.iter().find(|one| !one.starts_with('-')).unwrap_or(&"").to_string();
        let (well, out, errors) = match GIT.execute(command, &format!("git {asked}"), SECONDS) {
            Err(Trouble::Missing(_)) => return wrong("git is not installed"),
            ended => ended?,
        };
        Ok(Ended { asked, well, out, why: trouble(&errors) })
    }

    pub fn ask(&self, args: &[&str]) -> Found<Vec<u8>> {
        self.end(args, None)?.whole()
    }
}

pub fn parts(said: &[u8]) -> impl Iterator<Item = String> {
    said.split(|&byte| byte == 0).filter(|part| !part.is_empty()).map(from_system)
}

/// The answers with `N` parts for each name that was asked.
pub fn answers<const N: usize>(said: &[u8], names: usize) -> Found<Vec<[String; N]>> {
    let said: Vec<String> = said.split(|&byte| byte == 0).map(from_system).collect();
    if said.len() != names * N + 1 {
        return wrong("Git does not answer for each file");
    }
    Ok(said.as_chunks().0.to_vec())
}

/// The answer in one line, which can be a folder with an end of line in its name.
pub fn line(said: &[u8]) -> String {
    from_system(said.strip_suffix(b"\n").unwrap_or(said))
}

/// Of others, as it can be shown.
pub fn seen(name: &str) -> String {
    visible(name, false)
}

/// A text of others between quotes, no longer than `most`: it cannot be taken for the words around it.
pub fn told(text: &str, most: usize) -> String {
    format!("\"{}\"", seen(cut(text, most)).replace('\\', "\\\\").replace('"', "\\\""))
}

/// The settings with which Git runs no program while it looks at a folder. `runs` are those of the folder that name one.
fn off(runs: &[String]) -> Settings {
    let mut found: Settings = OFF.iter().map(|&(name, value)| (name.into(), value.into())).collect();
    for record in runs {
        let key = record.split('\n').next().unwrap_or_default();
        let Some((section, _)) = key.rsplit_once('.') else { continue };
        if section.starts_with("filter.") {
            found.push((key.into(), String::new()));
            found.push((format!("{section}.required"), "false".into()));
        } else if section.starts_with("hook.") {
            // `core.hooksPath` says nothing of a hook that is in the settings.
            found.push((format!("{section}.enabled"), "false".into()));
        }
    }
    found
}

/// Git for the top of a worktree, and the Git folder that all of them share.
pub fn look(folder: &Path) -> Found<(Git, PathBuf)> {
    let named = from_os(folder.as_os_str());
    let runs = base::git::runs(&GIT, &[&named]).or_else(|why| {
        // Git itself says more of it.
        let said = Git::new(folder, off(&[])).ask(&["config", "--list", "--includes", "-z"]).err().unwrap_or(why);
        wrong(format!("the settings of {} cannot be read: {}", seen(&named), said.said()))
    })?;
    let git = Git::new(folder, off(&runs));
    let top = path(&line(&git.ask(&["rev-parse", "--show-toplevel"])?));
    if top.canonicalize()? != folder.canonicalize()? {
        let top = seen(&from_os(top.as_os_str()));
        return wrong(format!("Git takes the files of {} from another folder, {top}: see core.worktree", seen(&named)));
    }
    let common = path(&line(&git.ask(&["rev-parse", "--path-format=absolute", "--git-common-dir"])?));
    Ok((git, common.canonicalize()?))
}

#[cfg(test)]
#[path = "../tests/unit/git.rs"]
mod tests;
