//! How Git wrote the files of the verification tree the last time, for what it would leave as it is.
use std::os::unix::fs::MetadataExt;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

use base::digest::sha256;
use base::error::{Found, Trouble, wrong};
use base::files::LIST;
use base::text::{decoded, from_os, path, strip};
use kernel::git_state::{self, Env, git_as};
use kernel::look;
use kernel::safe_fs::{self, Name};

use crate::tree::{KEPT, git, listed, object};

/// Of the settings of Git, those that change how a file is written.
const SETTINGS: [&str; 7] =
    ["filter.", "core.autocrlf", "core.eol", "core.symlinks", "core.filemode", "core.attributesfile", "attr."];
/// A person can have a part of the files, and a check needs them all.
pub(crate) const WHOLE: &str = "core.sparseCheckout=false";
/// In the verification place: see `Note`.
const NOTE: &str = "tree.note";

/// What `NOTE` says of a tree: which folder this program made or took, which entry Git has for it, and with what its files were written
/// the last time. Without an entry, a run was cut before Git had one.
#[derive(Default, PartialEq)]
pub(crate) struct Note {
    pub folder: String,
    pub entry: String,
    pub commit: String,
    pub rules: String,
}

impl Note {
    pub fn read(place: &Path) -> Found<Self> {
        let said = safe_fs::read(place, &Name::new(NOTE)?, Some(1 << 16))?.unwrap_or_default();
        let said = decoded(&said);
        let mut lines = said.lines().map(String::from);
        let mut next = || lines.next().unwrap_or_default();
        Ok(Self { folder: next(), entry: next(), commit: next(), rules: next() })
    }

    pub fn write(&self, place: &Path) -> Found<()> {
        let said = [&self.folder, &self.entry, &self.commit, &self.rules].map(|line| format!("{line}\n")).concat();
        safe_fs::replace(place, &Name::new(NOTE)?, said.as_bytes())
    }

    /// Whether this program made the worktree `tree`, whose entry in Git is `own`.
    pub fn proves(&self, tree: &Path, own: &Path) -> Found<bool> {
        let same = |said: &str, place: &Path| Ok::<_, Trouble>(!said.is_empty() && said == made(place)?);
        Ok(same(&self.folder, tree)? && (self.entry.is_empty() || same(&self.entry, own)?))
    }
}

/// The disk and the number of a folder, and when it was made: another one in its place does not have the three. Empty, which proves
/// nothing, where the disk does not say when.
pub(crate) fn made(folder: &Path) -> Found<String> {
    let Some(found) = look::seen(folder)? else { return wrong(format!("{} went away", from_os(folder.as_os_str()))) };
    Ok(proof(found.dev(), found.ino(), found.created().ok()))
}

fn proof(disk: u64, number: u64, born: Option<SystemTime>) -> String {
    let born = born.and_then(|at| at.duration_since(UNIX_EPOCH).ok()).map(|at| at.as_nanos()).filter(|at| *at > 0);
    born.map_or_else(String::new, |born| format!("{disk} {number} {born}"))
}

/// The files with the attributes of the system and of the person. A Git before 2.42 has no name for them, and gives an error: then they
/// are where `gitattributes` of its manual says. Without a value it gives an error too, and one more file does no harm.
fn attributes(tree: &Path) -> Found<Vec<PathBuf>> {
    let ask = |args: &[&str]| -> Found<Option<PathBuf>> {
        let ended = git_as(Env::Place, tree, args, None, None)?;
        let said = ended.text();
        Ok(ended.well().then(|| tree.join(path(said.strip_suffix('\n').unwrap_or(&said)))))
    };
    let system = ask(&["var", "GIT_ATTR_SYSTEM"])?.unwrap_or_else(|| "/etc/gitattributes".into());
    let mut files = vec![system];
    if let Some(own) = ask(&["var", "GIT_ATTR_GLOBAL"])? {
        files.push(own);
    } else if let Some(own) = ask(&["config", "--type=path", "--get", "core.attributesFile"])? {
        files.push(own);
    } else {
        let folder = std::env::var_os("XDG_CONFIG_HOME").filter(|said| !said.is_empty()).map(PathBuf::from);
        let folder = folder.or_else(|| std::env::home_dir().map(|home| home.join(".config")));
        files.extend(folder.map(|folder| folder.join("git/attributes")));
    }
    files.extend(git_state::common_folder(tree)?.map(|common| common.join("info/attributes")));
    Ok(files)
}

/// A digest of all that says how Git writes the files of a commit: each `.gitattributes`, the attributes of the repository, the person
/// and the system, and the settings of filters and line ends. None if it cannot be known.
pub(crate) fn rules(tree: &Path, commit: &str) -> Found<Option<String>> {
    let mut all = Vec::new();
    for args in [&["ls-tree", "-r", "-z", "--full-tree", commit][..], &["config", "--list", "-z"]] {
        let ended = git_as(Env::Place, tree, args, None, None)?;
        if !ended.well() {
            return Ok(None);
        }
        for line in ended.text().split('\0') {
            let low = line.to_lowercase();
            if low.ends_with("/.gitattributes")
                || low.ends_with("\t.gitattributes")
                || SETTINGS.iter().any(|one| low.starts_with(one))
            {
                all.push(line.to_owned());
            }
        }
    }
    for file in attributes(tree)? {
        match look::read(&file, LIST) {
            Ok(said) => {
                all.push(said.map_or_else(String::new, |said| format!("{} {}", from_os(file.as_os_str()), sha256(&said))))
            }
            Err(_) => return Ok(None),
        }
    }
    // Git can read them from another tree, whose name can be of another one later.
    let source = match std::env::var_os("GIT_ATTR_SOURCE") {
        Some(said) => from_os(&said),
        None => strip(&git_as(Env::Place, tree, &["config", "--get", "attr.tree"], None, None)?.text()).to_owned(),
    };
    if !source.is_empty() {
        all.push(format!("{source} {:?}", object(tree, &format!("{source}^{{tree}}")).ok().flatten()));
    }
    Ok(Some(sha256(all.join("\0").as_bytes())))
}

/// Takes away the settings of a sparse checkout that a tree has: Git copies those of the person, and a run of before can leave its own.
/// Those of the whole repository stay, and without the list of this tree they leave nothing out.
pub(crate) fn whole(tree: &Path, own: &Path) -> Found<()> {
    let list = Name::new("info/sparse-checkout")?;
    if safe_fs::exists(own, &list)? {
        safe_fs::remove(own, &list)?;
    }
    let settings = own.join("config.worktree");
    let found = look::entry(&settings)?;
    if found.as_ref().is_some_and(|found| found.is_symlink()) {
        safe_fs::remove(own, &Name::new("config.worktree")?)?; // Git would write in what it leads to
    } else if found.is_some() {
        for name in ["core.sparseCheckout", "core.sparseCheckoutCone", "index.sparse"] {
            let args = ["config", "--file", &from_os(settings.as_os_str()), "--unset-all", name];
            let ended = git_as(Env::Place, tree, &args, None, None)?;
            // The manual of `git config`: 5 is one that is not there.
            if !matches!(ended.code, 0 | 5) {
                return wrong(format!("git {}: {}", args.join(" "), decoded(&ended.errors).trim()));
            }
        }
    }
    Ok(())
}

fn clean(tree: &Path) -> Found<()> {
    let kept = KEPT.iter().flat_map(|kept| ["-e", kept]);
    listed(tree, &["clean", "-ffdxq"].into_iter().chain(kept).collect::<Vec<_>>()).map(|_| ())
}

/// A commit in a tree that is there. Git leaves a file as it is if its bytes in Git are the same, though it would be written in another
/// way now. Then all are written again, and only then: it renews their times, and what was built from them is built again.
pub(crate) fn renew(tree: &Path, commit: &str, note: &Note, rules: Option<&str>) -> Found<()> {
    // Git would follow a .gitattributes that a run of before left.
    clean(tree)?;
    let known = rules == Some(note.rules.as_str()) && object(tree, "HEAD^{commit}").ok().flatten().as_ref() == Some(&note.commit);
    // With a flag, as skip-worktree, Git does not look at a file.
    let flags = git(tree, &["ls-files", "-v", "-z"])?.text();
    if !known || flags.split('\0').any(|line| !line.is_empty() && !line.starts_with("H ")) {
        // First what the last commit had and this one has not goes away, for `clean` keeps some folders.
        git(tree, &["-c", "core.hooksPath=/dev/null", "-c", WHOLE, "checkout", "--detach", "--force", commit])?;
        git(tree, &["read-tree", "--empty"])?;
    }
    git(tree, &["-c", WHOLE, "checkout", "--detach", "--force", commit])?;
    clean(tree)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn r7_without_the_time_when_it_was_made_a_folder_proves_nothing() {
        assert_eq!(proof(1, 2, Some(UNIX_EPOCH + std::time::Duration::from_nanos(3))), "1 2 3");
        assert_eq!([proof(1, 2, None), proof(1, 2, Some(UNIX_EPOCH))], ["", ""]);
    }
}
