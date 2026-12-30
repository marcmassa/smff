//! The digest of the source of the program, as `rs/source.sh` works it out: a project asks for the program by it.
use crate::data::*;
use std::fmt::Write;
use std::fs;

use kernel::git_state::{Env, git_as};

const INPUTS: &str = "rs/inputs";

fn plain(name: &str) -> bool {
    name.bytes().all(|b| b.is_ascii_alphanumeric() || b"._/-".contains(&b)) && base::files::plain_path(name)
}

pub fn names(root: &Path, folder: &str) -> Found<Vec<String>> {
    let place = root.join(path(folder));
    let failed = |error: std::io::Error| os_error(&error, &place);
    let found = fs::read_dir(&place).map_err(failed)?.map(|item| item.map(|item| from_os(&item.file_name())).map_err(failed));
    found.collect()
}

fn inputs(root: &Path) -> Found<Vec<String>> {
    let Some(said) = bytes(root, INPUTS)? else { return refuse!("there is no {INPUTS}") };
    Ok(String::from_utf8_lossy(&said).lines().map(String::from).collect())
}

/// Give each thing below these names that is no folder, and whether it is a file.
pub fn walk(
    root: &Path,
    mut left: Vec<String>,
    skips: impl Fn(&str) -> bool,
    mut each: impl FnMut(String, bool) -> Found<()>,
) -> Found<()> {
    while let Some(name) = left.pop() {
        match there(root, &name)? {
            _ if skips(&name) => {}
            Some(found) if found.is_dir() => left.extend(names(root, &name)?.iter().map(|one| format!("{name}/{one}"))),
            found => each(name, found.is_some_and(|found| found.is_file()))?,
        }
    }
    Ok(())
}

fn files(root: &Path, inputs: &[String]) -> Found<BTreeSet<String>> {
    let mut found = BTreeSet::new();
    let skips = |name: &str| name == "rs/target" || name.rsplit('/').next() == Some(".DS_Store");
    walk(root, [&["rs".into()], inputs].concat(), skips, |name, is_file| {
        if !is_file || !plain(&name) {
            return refuse!("not a plain source path: {name}");
        }
        found.insert(name);
        Ok(())
    })?;
    Ok(found)
}

/// What `.agents/program/source` says in a project.
pub fn request(root: &Path) -> Found<String> {
    let refused = |why: String| {
        Trouble::Other(format!(
            "the digest of the source in rs/ cannot be worked out, so nothing was exported: {why}. If that file is not of the \
             source, move it out of rs/"
        ))
    };
    let inputs = inputs(root).map_err(|error| refused(error.to_string()))?;
    let all = files(root, &inputs).map_err(|error| refused(error.to_string()))?;
    let mut list = String::new();
    for name in &all {
        let Some(said) = bytes(root, name)? else { return Err(refused(format!("{name} is gone"))) };
        let _ = writeln!(list, "{name} {}", sha256(&said));
    }
    let mut said = sha256(list.as_bytes()) + "\n";
    if uncommitted(root, &inputs)? {
        said += "uncommitted\n";
    }
    Ok(said)
}

/// Another clone cannot build a source without a commit. An ignored file counts too: it is in the digest.
fn uncommitted(root: &Path, inputs: &[String]) -> Found<bool> {
    if look::entry(&root.join(".git"))?.is_none() {
        return Ok(false);
    }
    let mut args =
        vec!["-c", "core.fsmonitor=false", "status", "--porcelain", "--ignored", "--untracked-files=normal", "--", "rs"];
    args.extend(inputs.iter().map(String::as_str));
    let said = git_as(Env::All, root, &args, None, None)?;
    if !said.well() {
        return refuse!("Git cannot say whether rs/ has a commit: {}", String::from_utf8_lossy(&said.errors).trim());
    }
    let ours = |line: &str| line == "!! rs/target/" || line.ends_with("/.DS_Store") || line.ends_with(" .DS_Store");
    Ok(said.text().lines().any(|line| !ours(line)))
}
