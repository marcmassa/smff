//! What Codex asks for: it reads with commands, and writes with patches.
use std::path::{Path, PathBuf};

use base::error::{Found, wrong};
use base::json::Value;
use held::copies::there;
use held::record::{dict, of, word};
use kernel::look;
use orders::program::Programs;

use crate::may::told;
use crate::may_files::{reads, writes};
use crate::may_words::words;

/// The commands that only read, with the letters of their options.
const READS: &str = "ls=aAlhFpt cat=n head=nc tail=nc wc=lwcm grep=niHhEFclowxABC rg=niFclowxABC sed=n";
const LARGEST: u64 = 4_000_000;

/// Whether a tool runs a command: `Bash` of Claude Code, or `Shell` of Codex.
pub fn shell(tool: &str) -> bool {
    matches!(tool, "Bash" | "Shell")
}

/// The shell around a command, and the command, when it is plain to read. If not, all is shown as it came.
pub fn inner(whole: &str) -> Option<(&str, &str)> {
    let end = ["zsh", "bash", "sh"].iter().flat_map(|name| [format!("/bin/{name} -lc "), format!("/bin/{name} -c ")]);
    let (shell, said) = whole.split_at(end.into_iter().find(|shell| whole.starts_with(shell.as_str()))?.len());
    let within = said.strip_prefix('\'').and_then(|said| said.strip_suffix('\'')).filter(|said| !said.contains('\''));
    let plain = || Some(said).filter(|said| said.bytes().all(|one| one.is_ascii_alphanumeric() || b"_-./".contains(&one)));
    Some((shell.trim_end(), within.or_else(plain)?))
}

/// Whether a command only reads files of the folder.
pub fn only_reads(root: &Path, command: &str) -> bool {
    let Some(words) = words(command) else { return false };
    let mut known = READS.split(' ').filter_map(|one| one.split_once('='));
    let Some((name, letters)) = known.find(|(name, _)| *name == words[0]) else { return false };
    let (options, mut files): (Vec<&String>, Vec<_>) = words[1..].iter().partition(|word| word.starts_with('-'));
    let lists = name == "rg" && options.iter().any(|one| *one == "--files");
    let digits = |said: &str, more: &str| said.chars().all(|one| one.is_ascii_digit() || more.contains(one));
    // The first one is what is looked for, or which lines are printed.
    if matches!(name, "grep" | "rg" | "sed") && !lists {
        if files.is_empty()
            || name == "sed" && (options.is_empty() || !files[0].strip_suffix('p').is_some_and(|said| digits(said, ",")))
        {
            return false;
        }
        files.remove(0);
    }
    let within = |file: &&String| matches!(reads(root, "Read", &dict([("file_path", word(*file))])), Ok(None));
    options.iter().all(|one| digits(&one[1..], letters) || lists && *one == "--files")
        && files.iter().all(within)
        && (name != "rg" || std::env::var_os("RIPGREP_CONFIG_PATH").is_none())
        && Programs::of(root).and_then(|programs| programs.found(name)).is_ok_and(|found| found.is_some())
}

/// Why a patch is asked; None when the permission covers it. An error: it is not understood.
pub fn patches(root: &Path, input: &Value) -> Result<Option<String>, String> {
    let mut found = None;
    let all = of(input, "changes").list().filter(|all| !all.is_empty()).unwrap_or(&[Value::Null]);
    for one in all {
        let (file, kind) = (of(one, "path"), of(one, "kind"));
        let why = match (of(kind, "type").text(), of(kind, "move_path"), file.text().and(of(one, "diff").text())) {
            (Some("add" | "update"), Value::Null, Some(_)) => told(writes(root, "Write", &dict([("file_path", file.clone())]))),
            (Some("update" | "delete"), _, Some(_)) => Some("it moves or deletes a file".into()),
            _ => return Err("SMFF does not understand this patch, so it is refused".into()),
        };
        found = found.or(why);
    }
    Ok(found)
}

/// A file with a rule, beside one of settings: what it allows runs without asking, and out of the sandbox.
pub fn rule(settings: &Path) -> Found<Option<PathBuf>> {
    let folder = settings.with_file_name("rules");
    let find = || -> Found<Option<PathBuf>> {
        if there(&folder)?.is_none() {
            return Ok(None);
        }
        for one in folder.read_dir()? {
            let place = one?.path();
            let said = if place.extension().is_some_and(|end| end == "rules") { look::read(&place, LARGEST)? } else { None };
            let said = said.unwrap_or_default();
            if said.split(|one| *one == b'\n').map(<[u8]>::trim_ascii).any(|line| !line.is_empty() && !line.starts_with(b"#")) {
                return Ok(Some(place));
            }
        }
        Ok(None)
    };
    find().or_else(|error| wrong(format!("{} cannot be read: {error}", folder.display())))
}

/// An error with one.
pub fn rules(settings: &Path) -> Found<()> {
    let why = "lets Codex run commands without asking, and a talk cannot turn it off. Move it away, or give an order";
    rule(settings)?.map_or(Ok(()), |place| wrong(format!("{} {why}", place.display())))
}

#[cfg(test)]
#[path = "../tests/unit/may_codex.rs"]
mod tests;
