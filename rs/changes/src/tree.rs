//! What a folder has that nobody saved, as a tree: the files are read into a new index, and none by a filter.
use std::collections::{BTreeMap, BTreeSet};
use std::os::unix::fs::MetadataExt;
use std::path::Path;

use base::error::{Found, Trouble, wrong};
use base::text::{from_system, path};
use kernel::safe_fs::Name;

use crate::aside::{Aside, Tree};
use crate::git::{Git, LINK, NOTHING, answers, line, parts, seen};
use crate::ignored::{Rule, ignored};
use crate::inner::{State, above, at, has, is_ours, submodule};

/// Of the flags of an index: only the name is prepared.
const NAMED: u32 = 0x2000_0000;
/// The remarks: they are of a change, and not in it.
pub const REMARKS: &str = "progress/changes";

/// What a folder has now. What is not in `tree` as it is now is in `changed` or in `unknown`.
#[derive(Clone, Debug, PartialEq)]
pub struct Seen {
    /// The last commit with the files as they are now. What the other lists name is in it as in that commit.
    pub tree: Tree,
    /// It is not as in the last commit, and the difference of `tree` does not say it.
    pub changed: Vec<Apart>,
    pub unknown: BTreeMap<Name, String>,
    /// At their commit. Whether their files changed is not looked at.
    pub submodules: Vec<Name>,
    /// Every file with a filter, which nobody read. Those that are not in `unknown` are as Git noted them; a program can write that.
    pub filtered: Vec<Name>,
    /// What each file of rules that is in the last commit leaves out, when it is another now: its own difference says why.
    pub rules: BTreeMap<Name, Vec<Name>>,
    pub ignored: usize,
}

impl Seen {
    /// All that is not as in the last commit, or that nobody knows.
    pub fn others(&self, aside: &Aside, head: &str) -> Found<BTreeSet<Name>> {
        let mut found: BTreeSet<Name> = aside.files(head, &self.tree)?.into_iter().map(|file| file.name).collect();
        found.extend(self.changed.iter().map(|one| &one.name).chain(self.unknown.keys()).cloned());
        Ok(found)
    }
}

/// One thing that changed and is not in the tree.
#[derive(Clone, Debug, PartialEq)]
pub struct Apart {
    pub name: Name,
    pub why: Why,
    pub said: String,
}

impl Apart {
    fn new(name: &Name, why: Why, said: impl Into<String>) -> Self {
        Self { name: name.clone(), why, said: said.into() }
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Why {
    /// It has the name of a secret, or is in the place of one, and nobody asked for it.
    Secret,
    Submodule,
    /// What is prepared is neither what the last commit has nor what the folder has.
    Prepared,
    /// A rule leaves it out that is only in the Git folder, in its settings, or in a file that the last commit does not have.
    Ignored,
}

#[derive(Clone, Debug, PartialEq)]
pub(crate) struct Noted {
    /// As `ls-files -v`: `S` or `s` for one that Git was told to leave out of the folder.
    tag: char,
    pub blob: Blob,
    pub stage: String,
    /// Seconds and nanoseconds of its change and of its writing, and its bytes, each with 32 bits.
    marks: [u32; 5],
    /// Only its name is prepared (`git add -N`).
    empty: bool,
}

impl Noted {
    pub fn left_out(&self) -> bool {
        matches!(self.tag, 'S' | 's')
    }

    /// Nothing is prepared: it is the one of the commit.
    fn is(&self, was: Option<&Blob>) -> bool {
        self.stage == "0" && was == Some(&self.blob)
    }
}

type Index = BTreeMap<Name, Noted>;

pub fn secret(name: &Name) -> bool {
    let last = name.parts().next_back().unwrap_or_default().to_lowercase();
    if [".example", ".sample", ".template", ".pub"].iter().any(|end| last.ends_with(end)) {
        return false;
    }
    [".env", ".envrc", ".npmrc", ".netrc", ".pypirc", "credentials", "credentials.json"].contains(&last.as_str())
        || last.len() > 5 && last.starts_with(".env.")
        || [".pem", ".key", ".p12", ".pfx", ".keystore"].iter().any(|end| last.len() > end.len() && last.ends_with(end))
        || ["id_rsa", "id_ed25519", "id_ecdsa", "id_dsa"].iter().any(|start| last.starts_with(start))
}

pub(crate) fn within(name: &str, folder: &str) -> bool {
    name.strip_prefix(folder).is_some_and(|rest| rest.is_empty() || rest.starts_with('/'))
}

/// `ls-files -s -v -z --debug`: each file, and five lines with its marks.
fn noted(said: &[u8]) -> Found<Index> {
    let strange = || Trouble::Other("Git says its index in a way that is not known".into());
    let number = |text: &str| text.parse::<u32>().map_err(|_| strange());
    let (mut found, mut rest) = (Index::new(), said);
    while !rest.is_empty() {
        let mut next = |end: u8, times: usize| {
            let ends = rest.iter().enumerate().filter(|(_, byte)| **byte == end);
            let at = ends.map(|(at, _)| at).nth(times - 1).ok_or_else(strange)?;
            let (one, more) = rest.split_at(at + 1);
            rest = more;
            Ok::<_, Trouble>(from_system(&one[..at]))
        };
        let (head, debug) = (next(0, 1)?, next(b'\n', 5)?);
        let after = |word: &str| debug.split_once(word).and_then(|(_, said)| said.split_whitespace().next()).ok_or_else(strange);
        let (said, name) = head.split_once('\t').ok_or_else(strange)?;
        let [tag, mode, blob, stage] = said.split(' ').collect::<Vec<_>>()[..] else { return Err(strange()) };
        let (change, write) = (after("ctime: ")?.split_once(':'), after("mtime: ")?.split_once(':'));
        let (Some(change), Some(write)) = (change, write) else { return Err(strange()) };
        let marks = [change.0, change.1, write.0, write.1, after("size: ")?].map(number);
        let [Ok(a), Ok(b), Ok(c), Ok(d), Ok(e)] = marks else { return Err(strange()) };
        let flags = u32::from_str_radix(after("flags: ")?, 16).map_err(|_| strange())?;
        let (tag, blob) = (tag.chars().next().ok_or_else(strange)?, (mode.into(), blob.into()));
        let noted = Noted { tag, blob, stage: stage.into(), marks: [a, b, c, d, e], empty: flags & NAMED != 0 };
        found.insert(Name::new(name)?, noted);
    }
    Ok(found)
}

pub(crate) fn unmerged(git: &Git) -> Found<Vec<Name>> {
    let index = noted(&git.ask(&["ls-files", "-s", "-v", "-z", "--debug"])?)?;
    Ok(index.into_iter().filter(|(_, noted)| noted.stage != "0").map(|(name, _)| name).collect())
}

/// Whether a file is not as Git noted it: it changed, or may have.
fn differs(folder: &Path, index: &Index, name: &Name) -> Found<bool> {
    let (Some(noted), Some(now)) = (index.get(name), at(folder, name.as_str())?) else { return Ok(true) };
    // Git keeps 32 bits of each one.
    let marks = [now.ctime(), now.ctime_nsec(), now.mtime(), now.mtime_nsec(), now.size() as i64].map(|one| one as u32);
    Ok(noted.marks != marks)
}

pub(crate) type Blob = (String, String);

pub(crate) fn files(aside: &Aside, commit: &str) -> Found<BTreeMap<Name, Blob>> {
    let mut found = BTreeMap::new();
    for one in parts(&aside.git().ask(&["ls-tree", "-r", "-z", commit])?) {
        let Some((said, name)) = one.split_once('\t') else { return wrong("git ls-tree says a file without its name") };
        let [mode, _, blob] = said.split(' ').collect::<Vec<_>>()[..] else { return wrong("git ls-tree says a file otherwise") };
        found.insert(Name::new(name)?, (mode.into(), blob.into()));
    }
    Ok(found)
}

/// The filter of each name that has one with a program.
fn filters(aside: &Aside, git: &Git, names: &BTreeSet<Name>) -> Found<BTreeMap<Name, String>> {
    let programs: BTreeSet<&str> = git.filters().collect();
    if programs.is_empty() {
        return Ok(BTreeMap::new());
    }
    let said = aside.tell(git, &["check-attr", "-z", "--stdin", "filter"], names.iter().map(Name::as_str), 0)?;
    let mut found = attributes(&said, names)?;
    found.retain(|_, filter| programs.contains(filter.as_str()));
    Ok(found)
}

fn attributes(said: &[u8], names: &BTreeSet<Name>) -> Found<BTreeMap<Name, String>> {
    let said = answers::<3>(said, names.len())?;
    if !names.iter().zip(&said).all(|(name, answer)| name.as_str() == answer[0]) {
        return wrong("git check-attr answers for other files");
    }
    Ok(names.iter().cloned().zip(said.into_iter().map(|[_, _, filter]| filter)).collect())
}

/// What a commit has in a file, of its `files`.
pub(crate) fn blob(aside: &Aside, files: &BTreeMap<Name, Blob>, name: &Name) -> Found<Option<Vec<u8>>> {
    match files.get(name) {
        Some((mode, blob)) if mode.starts_with("100") => aside.git().ask(&["cat-file", "blob", blob]).map(Some),
        Some(_) => wrong(format!("{} is not a file", seen(name.as_str()))),
        None => Ok(None),
    }
}

/// The line that puts in an index what these files have at a name, or takes it away.
pub(crate) fn entry(files: &BTreeMap<Name, Blob>, name: &Name, digits: usize) -> String {
    let (mode, blob) = files.get(name).cloned().unwrap_or_else(|| (NOTHING.into(), "0".repeat(digits)));
    format!("{mode} {blob}\t{}", name.as_str())
}

/// What a folder has now, compared with `head`, its commit. A secret is in the tree only when it is `asked` for. `only` are the
/// files or folders to look at; without any, all of them but the remarks.
pub fn read(aside: &Aside, folder: &Path, head: &str, asked: &[Name], only: &[Name]) -> Found<Seen> {
    let of_change = |name: &str| match only {
        [] => !within(name, REMARKS),
        _ => only.iter().any(|one| within(name, one.as_str())),
    };
    let git = aside.inside(folder)?;
    let was = files(aside, head)?;
    let index = noted(&git.ask(&["ls-files", "-s", "-v", "-z", "--debug"])?)?;
    let new: Vec<String> = parts(&git.ask(&["ls-files", "--others", "--exclude-standard", "-z"])?).collect();
    let left = ignored(aside, &git, folder)?;
    let ours = |name: &str| is_ours(&folder.join(path(name)), aside.shared_folder());
    let (mut changed, mut unknown) = (Vec::new(), BTreeMap::new());

    // Git gives a repository inside as a folder, and says nothing of what it has.
    for name in new.iter().filter_map(|name| name.strip_suffix('/')).filter(|name| of_change(name)) {
        if !ours(name) {
            unknown.insert(Name::new(name)?, "it is another repository".to_string());
        }
    }
    let mut names: BTreeSet<Name> =
        index.iter().filter(|(_, noted)| noted.blob.0 != LINK).map(|(name, _)| name.clone()).collect();
    for name in new.iter().filter(|name| !name.ends_with('/')) {
        names.insert(Name::new(name)?);
    }
    names.retain(|name| of_change(name.as_str()));

    // A submodule whose place has files of the project is one no more, and they are shown.
    let filled: BTreeSet<&str> = names.iter().flat_map(|name| above(name.as_str())).collect();
    let gone =
        was.iter().filter(|(name, (mode, _))| mode == LINK && !index.contains_key(*name) && !filled.contains(name.as_str()));
    let linked = index.iter().filter(|(_, noted)| noted.blob.0 == LINK).map(|(name, _)| name);
    let links: BTreeSet<Name> =
        linked.chain(gone.map(|(name, _)| name)).filter(|name| of_change(name.as_str())).cloned().collect();
    let mut submodules = Vec::new();
    for name in &links {
        match submodule(folder, name, was.get(name), index.get(name))? {
            State::Same => submodules.push(name.clone()),
            State::Changed(said) => changed.push(Apart::new(name, Why::Submodule, said)),
            State::Unknown(why) => _ = unknown.insert(name.clone(), why),
        }
    }

    // The new index knows nothing of the files: an old one says that one of the same size and second is the same.
    let making = git.clone().with("GIT_INDEX_FILE", aside.file()).with("GIT_OBJECT_DIRECTORY", aside.objects());
    making.ask(&["read-tree", head])?;
    let filtered = filters(aside, &making, &names)?;
    for (name, filter) in &filtered {
        let same = index.get(name).filter(|noted| noted.is(was.get(name)));
        let left_out = same.is_some_and(Noted::left_out) && !has(folder, name.as_str())?;
        if same.is_none() || !left_out && differs(folder, &index, name)? {
            unknown.insert(name.clone(), format!("the filter {} reads and writes it, and it changed, or may have", seen(filter)));
        }
    }
    let stay: BTreeSet<&str> = filtered.keys().filter(|name| was.contains_key(name)).map(Name::as_str).collect();
    let (mut now, mut kept) = (Vec::new(), links.clone());
    for name in &names {
        if filtered.contains_key(name) {
            kept.insert(name.clone());
        } else if let Some(over) = above(name.as_str()).find(|over| stay.contains(over)) {
            unknown.insert(name.clone(), format!("it is in the place of {}, which was not looked at", seen(over)));
        } else if has(folder, name.as_str())? {
            now.push(name.as_str());
        } else if let Some(noted) = index.get(name).filter(|noted| noted.left_out()) {
            // Git was told to leave it out of the folder: it is not gone from the change.
            kept.insert(name.clone());
            if !noted.is(was.get(name)) {
                unknown.insert(name.clone(), "Git was told to leave it out, and another one is prepared".into());
            }
        }
    }
    let stays: BTreeSet<&str> = now.iter().copied().chain(kept.iter().map(Name::as_str)).collect();
    let links: BTreeSet<&str> = links.iter().map(Name::as_str).collect();
    let stay = |name: &str| stays.contains(name) || above(name).any(|over| links.contains(over));
    let gone = was.keys().map(Name::as_str).filter(|name| of_change(name) && !stay(name));
    aside.tell(&making, &["update-index", "--force-remove", "-z", "--stdin"], gone, 0)?;
    aside.tell(&making, &["update-index", "--add", "-z", "--stdin"], now, 0)?;
    let write = || -> Found<Tree> { Ok(line(&making.ask(&["write-tree", "--missing-ok"])?)) };
    let differ = |now: &BTreeMap<Name, Blob>| -> BTreeSet<Name> {
        was.keys().chain(now.keys()).filter(|name| was.get(name) != now.get(name)).cloned().collect()
    };
    let mut tree = write()?;
    let mut now = files(aside, &tree)?;
    let mut shown = differ(&now);
    let secrets: Vec<&Name> = shown.iter().filter(|name| secret(name) && !asked.contains(name)).collect();
    if !secrets.is_empty() {
        let back: Vec<String> = secrets.iter().map(|name| entry(&was, name, head.len())).collect();
        aside.tell(&making, &["update-index", "-z", "--index-info"], back.iter().map(String::as_str), 0)?;
        tree = write()?;
        now = files(aside, &tree)?;
        let left = differ(&now);
        for name in shown.difference(&left) {
            // A secret that is back took the place of the files of a folder with its name.
            let said = if secret(name) { "it has the name of a secret" } else { "it is in the place of a secret" };
            changed.push(Apart::new(name, Why::Secret, said));
        }
        shown = left;
    }

    // What is only prepared: no look at the folder finds it.
    let of = |name: &Name| index.get(name).filter(|noted| !noted.empty).map(|noted| &noted.blob);
    let said: BTreeSet<Name> = changed.iter().map(|one| one.name.clone()).chain(unknown.keys().cloned()).collect();
    let all: BTreeSet<&Name> = was.keys().chain(index.keys()).filter(|name| of_change(name.as_str())).collect();
    let other = |name: &Name| of(name) != was.get(name) && of(name) != now.get(name);
    for name in all.into_iter().filter(|name| !said.contains(name) && other(name)) {
        let said = match index.get(name) {
            None => "its removal is prepared, and it is in the folder",
            Some(noted) if noted.stage != "0" => "it is in a merge that is half done",
            Some(_) => "what is prepared is neither what the last commit has nor what the folder has",
        };
        changed.push(Apart::new(name, Why::Prepared, said));
    }

    // Out of what is looked at, the tree says nothing of a file.
    let as_saved = |file: &Name| -> Found<bool> {
        let noted = || index.get(file).is_some_and(|noted| noted.is(was.get(file)));
        let looked = of_change(file.as_str());
        Ok(was.contains_key(file)
            && !unknown.contains_key(file)
            && if looked { !shown.contains(file) } else { noted() && !differs(folder, &index, file)? })
    };
    let by = |name: &Name, rule: &str| {
        Apart::new(name, Why::Ignored, format!("{} leaves it out, and is not in the last commit", seen(rule)))
    };
    let (mut ignored, mut rules, mut over) = (0, BTreeMap::<_, Vec<_>>::new(), None::<&Name>);
    for (name, rule) in left.iter().filter(|(name, _)| of_change(name.as_str())) {
        if over.is_some_and(|over| within(name.as_str(), over.as_str())) || ours(name.as_str()) {
            continue;
        }
        match rule {
            Rule::Person => {
                ignored += 1;
                continue;
            }
            Rule::File(file) if as_saved(file)? => continue,
            Rule::File(file) if was.contains_key(file) => rules.entry(file.clone()).or_default().push(name.clone()),
            Rule::File(file) => changed.push(by(name, file.as_str())),
            Rule::Repository(rule) => changed.push(by(name, rule)),
        }
        over = Some(name);
    }
    changed.sort_by(|one, other| one.name.cmp(&other.name));
    Ok(Seen { tree, changed, unknown, submodules, filtered: filtered.into_keys().collect(), rules, ignored })
}

#[cfg(test)]
#[path = "../tests/unit/tree.rs"]
mod tests;
