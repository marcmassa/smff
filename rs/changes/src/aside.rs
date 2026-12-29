//! What Git says of a change, asked so that looking runs no program that its settings, attributes or hooks name.
//!
//! What is between commits is asked in an empty repository of a temporary folder, `Aside`, which borrows the objects of the
//! project and has nothing else of it. What nobody saved is only in its folder: `Aside::inside` gives a Git for it with all
//! that runs a program turned off, and `tree` writes only in the temporary folder.
use std::fs;
use std::os::unix::ffi::{OsStrExt, OsStringExt};
use std::os::unix::fs::symlink;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

use base::error::{Found, Trouble, wrong};
use base::text::{from_os, from_system, path};
use kernel::git_state::is_object_id;
use kernel::safe_fs::Name;

use crate::git::{Git, LINK, NOTHING, Settings, line, look, parts, seen};
use crate::inner::at;
use crate::place::Place;

/// Git gives up a merge when a driver ends so.
const NO_DRIVER: &str = "exit 129";

/// As Git names them.
pub type Tree = String;

/// One file that differs. `kind` is that of Git: A, M, D or T.
#[derive(Clone, Debug, PartialEq)]
pub struct Changed {
    pub name: Name,
    pub kind: char,
    /// The lines that it has more and less; None for one that is not text.
    pub lines: Option<(u64, u64)>,
    /// Of one that is not text: its bytes, or those that it had when it is gone.
    pub size: Option<u64>,
}

/// The settings of a project that say how a merge is made, with no driver that is a program.
fn merging(list: &[u8], root: &Path) -> Settings {
    let mut found = Settings::new();
    for record in parts(list) {
        let (key, value) = record.split_once('\n').unwrap_or((&record, "true"));
        if key.starts_with("merge.") && key.ends_with(".driver") {
            found.push((key.into(), NO_DRIVER.into()));
        } else if key == "core.attributesfile" && !value.is_empty() && !value.starts_with(['~', '%']) {
            found.push((key.into(), from_os(root.join(path(value)).as_os_str()))); // an absolute one stays
        } else if key.starts_with("merge.") || matches!(key, "diff.renames" | "diff.renamelimit" | "core.attributesfile") {
            found.push((key.into(), value.into()));
        }
    }
    found
}

/// The empty repository. Its folder is deleted at the end.
pub struct Aside {
    place: Place,
    common: PathBuf,
    /// To compare: no attribute is read. To merge: those of the main line and of this computer, as in a real merge.
    compare: Git,
    merge: Git,
    shallow: bool,
    files: AtomicU64,
}

impl Aside {
    /// `root` is the top of any worktree of the project.
    pub fn new(root: &Path) -> Found<Self> {
        let (git, common) = look(root)?;
        let form = line(&git.ask(&["rev-parse", "--show-object-format"])?);
        let settings = merging(&git.ask(&["config", "--list", "--includes", "-z"])?, root);
        let shallow = at(&common, "shallow")?.is_some_and(|said| said.len() > 0);
        let place = Place::new()?;
        // Not in the project: a merge writes a file where it is, for a driver.
        let apart = |name: &str, settings| {
            Git::new(&place.folder, settings)
                .with("GIT_DIR", place.folder.join(name))
                .with("GIT_OBJECT_DIRECTORY", place.folder.join("compare/objects"))
                .with("GIT_CONFIG_GLOBAL", "/dev/null")
                .with("GIT_CONFIG_NOSYSTEM", "1")
        };
        let compare = apart("compare", Vec::new()).with("GIT_ATTR_NOSYSTEM", "1");
        let merge = apart("merge", settings);
        let found = Self { place, common, compare, merge, shallow, files: AtomicU64::new(0) };
        found.make(&form)?;
        Ok(found)
    }

    fn make(&self, form: &str) -> Found<()> {
        // A file of commits among the objects could give them other parents than theirs.
        let config = format!(
            "[core]\n\trepositoryFormatVersion = 1\n\tbare = true\n\tcommitGraph = false\n[extensions]\n\tobjectFormat = {form}\n"
        );
        for (name, more) in [("compare", "[core]\n\tattributesFile = /dev/null\n"), ("merge", "")] {
            let folder = self.place.folder.join(name);
            for inner in ["refs", "objects/info", "info"] {
                fs::create_dir_all(folder.join(inner))?;
            }
            fs::write(folder.join("HEAD"), "ref: refs/heads/none\n")?;
            fs::write(folder.join("config"), format!("{config}{more}"))?;
        }
        let mut named = vec![b'"'];
        for &byte in self.common.join("objects").as_os_str().as_bytes() {
            match byte {
                b'\n' => named.extend(b"\\n"),
                b'"' | b'\\' => named.extend([b'\\', byte]),
                _ => named.push(byte),
            }
        }
        named.extend(b"\"\n");
        fs::write(self.objects().join("info/alternates"), named)?;
        // Git opens it, with its limit: it can be a link of the person to another file.
        symlink(self.common.join("info/attributes"), self.place.folder.join("merge/info/attributes"))?;
        if self.shallow {
            fs::copy(self.common.join("shallow"), self.place.folder.join("compare/shallow"))?;
        }
        Ok(())
    }

    pub(crate) fn file(&self) -> PathBuf {
        self.place.folder.join(format!("file-{}", self.files.fetch_add(1, Ordering::Relaxed)))
    }

    /// Where an object is written that the project does not have.
    pub(crate) fn objects(&self) -> PathBuf {
        self.place.folder.join("compare/objects")
    }

    /// What a Git gives when it is told each of these, with the byte `end` behind.
    pub(crate) fn tell<'a>(&self, git: &Git, args: &[&str], each: impl IntoIterator<Item = &'a str>, end: u8) -> Found<Vec<u8>> {
        let mut said = Vec::new();
        for one in each {
            said.extend(path(one).into_os_string().into_vec());
            said.push(end);
        }
        let file = self.file();
        fs::write(&file, said)?;
        let ended = git.end(args, Some(&file));
        fs::remove_file(&file)?;
        ended?.whole()
    }

    /// Git in the folder of a worktree of this project, with nothing there that runs a program.
    pub fn inside(&self, folder: &Path) -> Found<Git> {
        let (git, common) = look(folder)?;
        if common != self.common {
            return wrong(format!("{} is of another repository", seen(&from_os(folder.as_os_str()))));
        }
        Ok(git)
    }

    pub fn shared_folder(&self) -> &Path {
        &self.common
    }

    pub fn git(&self) -> &Git {
        &self.compare
    }

    /// Of two commits, or two trees.
    pub fn files(&self, before: &str, after: &str) -> Found<Vec<Changed>> {
        let args = ["diff-tree", "-r", "-z", "--raw", "--numstat", "--no-renames", before, after];
        let (mut found, blobs) = changed(&self.compare.ask(&args)?)?;
        let strange: Vec<usize> = (0..found.len()).filter(|&at| found[at].lines.is_none()).collect();
        if !strange.is_empty() {
            let asked = strange.iter().map(|&at| blobs[at].as_str());
            let sizes = from_system(&self.tell(&self.compare, &["cat-file", "--batch-check=%(objectsize)"], asked, b'\n')?);
            let mut sizes = sizes.lines();
            for at in strange {
                let Some(size) = sizes.next().and_then(|size| size.parse().ok()) else {
                    return wrong(format!("{} is not in this copy of the project", seen(found[at].name.as_str())));
                };
                found[at].size = Some(size);
            }
        }
        Ok(found)
    }

    /// The difference of one file, whole, also when it is not text.
    pub fn text(&self, before: &str, after: &str, name: &Name) -> Found<Vec<u8>> {
        let args = ["diff-tree", "-r", "-p", "--text", "--no-renames", "--full-index", before, after, "--", name.as_str()];
        let said = self.compare.ask(&args)?;
        if said.is_empty() {
            return wrong(format!("Git shows no difference of {}", seen(name.as_str())));
        }
        Ok(said)
    }

    /// The last commit that two of them have in common; None without one. With part of the history, that is not certain.
    pub fn shared(&self, one: &str, other: &str) -> Found<Option<String>> {
        self.left(one, &[other])
    }

    /// Where a commit left the main line, that of here and that of the server as if they were one.
    pub fn left(&self, commit: &str, lines: &[&str]) -> Found<Option<String>> {
        let args = [&["merge-base", commit][..], lines].concat();
        Ok(self.compare.end(&args, None)?.found()?.map(|said| line(&said)))
    }

    pub fn is_part(&self) -> bool {
        self.shallow
    }

    /// The files of `onto` with `commit` merged, and those in conflict; an error is why that is not known.
    pub fn merged(&self, onto: &str, commit: &str) -> Found<(Tree, Vec<Name>)> {
        if self.shallow {
            return wrong("this copy has only a part of the history: git fetch --unshallow");
        }
        if self.shared(onto, commit)?.is_none() {
            return wrong("they have no commit in common");
        }
        let from = format!("--attr-source={onto}");
        let ended = self.merge.end(&[&from, "merge-tree", "--write-tree", "-z", "--no-messages", onto, commit], None)?;
        if ended.why.contains("failure to merge") {
            return wrong("a merge driver of the project decides a file, and looking runs no program");
        }
        if ended.why.contains("unknown option") || ended.why.starts_with("usage:") {
            return wrong("it needs a newer Git, with merge-tree --write-tree and --attr-source");
        }
        // With files in conflict it fails too, but it says the tree and no error.
        if ended.why.is_empty() { joined(ended.well, &ended.out) } else { Err(ended.whole().unwrap_err()) }
    }
}

fn joined(well: bool, said: &[u8]) -> Found<(Tree, Vec<Name>)> {
    let mut said = parts(said);
    let Some(tree) = said.next().filter(|tree| is_object_id(tree)) else { return wrong("git merge-tree says no tree") };
    let mut names = Vec::new();
    for one in said {
        let Some((side, name)) = one.split_once('\t') else { return wrong("git merge-tree says a conflict otherwise") };
        if side.starts_with(LINK) {
            // Only its own repository knows whether one commit comes after the other.
            return wrong(format!("the submodule {} is at another commit on each side", seen(name)));
        }
        names.push(Name::new(name)?);
    }
    names.sort();
    names.dedup();
    if well != names.is_empty() {
        return wrong("git merge-tree says a conflict and no file, or a file and no conflict");
    }
    Ok((tree, names))
}

/// The files of `diff-tree --raw --numstat`, and the object of each one, or the one that it was.
fn changed(said: &[u8]) -> Found<(Vec<Changed>, Vec<String>)> {
    let (mut found, mut blobs) = (Vec::<Changed>::new(), Vec::new());
    let (mut said, mut counted) = (parts(said), 0);
    let strange = || Trouble::Other("Git says the differences in a way that is not known".into());
    while let Some(one) = said.next() {
        if let Some(raw) = one.strip_prefix(':') {
            let fields: Vec<&str> = raw.split(' ').collect();
            let ([_, new, was, now, kind], Some(name)) = (fields.as_slice(), said.next()) else { return Err(strange()) };
            let kind = kind.chars().next().ok_or_else(strange)?;
            blobs.push(if *new == NOTHING { was } else { now }.to_string());
            found.push(Changed { name: Name::new(&name)?, kind, lines: None, size: None });
        } else {
            // The counts come after all of the files, in the same order.
            let fields: Vec<&str> = one.splitn(3, '\t').collect();
            let ([more, less, name], Some(file)) = (fields.as_slice(), found.get_mut(counted)) else { return Err(strange()) };
            if Name::new(name)? != file.name {
                return Err(strange());
            }
            if (*more, *less) != ("-", "-") {
                file.lines = Some((more.parse().map_err(|_| strange())?, less.parse().map_err(|_| strange())?));
            }
            counted += 1;
        }
    }
    if counted == found.len() { Ok((found, blobs)) } else { Err(strange()) }
}

#[cfg(test)]
#[path = "../tests/unit/aside.rs"]
mod tests;
