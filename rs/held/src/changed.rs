//! The files of a folder that an order changed: what is not as in the commit that it began from, before and after.
//!
//! Of what Git ignores, only `STATE` is looked at. A repository inside the folder is one name, which changes with any of its files: Git
//! is not run in it.
use std::collections::{BTreeMap, BTreeSet};
use std::fs::{DirBuilder, Metadata, OpenOptions, Permissions, remove_dir_all, remove_file, set_permissions};
use std::io::{ErrorKind, Read};
use std::os::unix::fs::{DirBuilderExt, MetadataExt, OpenOptionsExt, PermissionsExt};
use std::path::{Path, PathBuf};

use base::digest::sha256;
use base::error::{Found, wrong};
use base::json::{Json, Value};
use base::order_guard;
use base::text::{cut, from_os, from_system, path};
use kernel::git_state::{self, Ended, Env, git, git_list, is_object_id};
use kernel::python::os_error;
use kernel::safe_fs::{self, Name};
use rustix::fs::OFlags;

use crate::complain;
use crate::copies::{copies, resolved, there, within};
use crate::not;
use crate::place::Id;
use crate::record::{dict, named, of, word};

const STATE: [&str; 3] = ["feature_list.json", "specs", "progress"];
/// Bytes that are read in one look; of the rest, size and time.
pub const READ: u64 = 500_000_000;
const DEEPEST: usize = 400;

/// What each file is, or null when it is not there.
type Marks = BTreeMap<String, Value>;

fn first(ended: &Ended) -> String {
    let said = from_system(&ended.errors);
    cut(said.trim().lines().next().unwrap_or("Git does not say why"), 300).into()
}

/// The top of the copy that a folder is. Refused for one that is only a part of it.
pub fn top(folder: &Path) -> Found<PathBuf> {
    let said = git(folder, &["rev-parse", "--show-toplevel"], None)?;
    if !said.well() {
        return wrong(format!("{} is not in a Git repository, and an order needs one: {}", folder.display(), first(&said)));
    }
    let text = said.text();
    let found = path(text.strip_suffix('\n').unwrap_or(&text));
    let same =
        there(&found)?.zip(there(folder)?).is_some_and(|(one, other)| (one.dev(), one.ino()) == (other.dev(), other.ino()));
    if same {
        Ok(found)
    } else {
        wrong(format!("{} is only a part of its repository. Give --folder={1}", folder.display(), found.display()))
    }
}

fn names(root: &Path, args: &[&str]) -> Found<Vec<String>> {
    let said = git_list(Env::All, root, args, None)?;
    if !said.well() {
        return wrong(format!("git cannot say what changed in {}: {}", root.display(), first(&said)));
    }
    Ok(said.text().split('\0').filter(|name| !name.is_empty()).map(Into::into).collect())
}

/// The commit of a folder; None for a repository that has none yet.
pub fn head(root: &Path) -> Found<Option<String>> {
    let said = git(root, &["rev-parse", "--verify", "-q", "HEAD^{commit}"], None)?;
    Ok(Some(said.text().trim().to_owned()).filter(|commit| said.well() && is_object_id(commit)))
}

/// The commit, or the empty tree, against which a folder is looked at, and what is not as there. `base`: that of the look before the
/// order; without it, the commit of now.
fn look(root: &Path, base: Option<&str>) -> Found<(String, Marks)> {
    if resolved(&top(root)?) != resolved(root) {
        return not(root, "is not a repository now");
    }
    // Nothing that would run a program of Git is asked before this.
    order_guard::check(&order_guard::notes()?, &from_os(root.as_os_str()), &git_state::runs(&[root])?)?;
    let base = match base.map(Into::into).map_or_else(|| head(root), |base| Ok(Some(base)))? {
        Some(commit) => commit,
        None => git(root, &["hash-object", "-t", "tree", "/dev/null"], None)?.text().trim().into(),
    };
    if !is_object_id(&base) {
        return wrong(format!("it is not known from what commit the order began in {}", root.display()));
    }
    let inner = names(root, &["ls-files", "--stage", "-z"])?;
    let inner = inner.iter().filter(|line| line.starts_with("160000 ")).filter_map(|line| line.split_once('\t'));
    let mut all: BTreeSet<String> = inner.map(|(_, name)| name.into()).collect();
    let differ = [
        &["-c", "core.hooksPath=/dev/null", "diff", "--name-only", "--ignore-submodules=dirty", "--no-ext-diff"][..],
        &["--no-renames", "-z", "--end-of-options", &base, "--"],
    ];
    let others = ["ls-files", "--others", "--exclude-standard", "-z"];
    for args in [&differ.concat(), &others[..], &[&others[..], &["--ignored", "--"], &STATE].concat()] {
        all.extend(names(root, args)?);
    }
    let mut left = READ;
    let marks = all.into_iter().map(|name| Ok((name.clone(), mark(&root.join(path(&name)), &mut left)?)));
    Ok((base, marks.collect::<Found<_>>()?))
}

pub fn start(root: &Path) -> Found<Value> {
    let (base, files) = look(root, None)?;
    Ok(dict([("base", word(base)), ("files", Value::Dict(files.into_iter().collect()))]))
}

pub fn changed(root: &Path, start: &Value) -> Found<Vec<String>> {
    let (Some(base), Some(then)) = (of(start, "base").text(), of(start, "files").dict()) else {
        return wrong("what the folder had when the order began is not known");
    };
    let (then, mut left): (Marks, _) = (then.iter().cloned().collect(), READ);
    let (_, now) = look(root, Some(base))?;
    let mut found: BTreeSet<&String> =
        now.iter().filter(|(name, mark)| then.get(*name) != Some(mark)).map(|(name, _)| name).collect();
    for (name, was) in then.iter().filter(|(name, _)| !now.contains_key(*name)) {
        if mark(&root.join(path(name)), &mut left)? != *was {
            found.insert(name);
        }
    }
    Ok(found.into_iter().cloned().collect())
}

/// What a file is now. No link is followed and no pipe is waited for. `left`: the bytes that can still be read.
pub fn mark(place: &Path, left: &mut u64) -> Found<Value> {
    Ok(marked(place, left, 0)?.map_or(Value::Null, Value::Text))
}

/// Nanoseconds: of its content, and of the file.
pub fn times(said: &Metadata) -> [i128; 2] {
    [(said.mtime(), said.mtime_nsec()), (said.ctime(), said.ctime_nsec())]
        .map(|(whole, part)| i128::from(whole) * 1_000_000_000 + i128::from(part))
}

fn marked(place: &Path, left: &mut u64, deep: usize) -> Found<Option<String>> {
    if deep > DEEPEST {
        let said = from_os(place.as_os_str());
        return wrong(format!("{} has too many folders inside", cut(&said, 300)));
    }
    let mut seen = None;
    let mut look = || -> std::io::Result<Found<String>> {
        let said = place.symlink_metadata()?;
        let (kind, runs) = (said.file_type(), said.mode() & 0o100);
        seen = Some(said.clone());
        if kind.is_dir() {
            return folder(place, left, deep);
        }
        Ok(Ok(if kind.is_symlink() {
            format!("link {}", from_os(place.read_link()?.as_os_str()))
        } else if !kind.is_file() {
            format!("other {}", said.mode() & 0o170_000)
        } else if said.len() > *left {
            format!("size {} {} {runs}", said.len(), times(&said)[0])
        } else {
            *left -= said.len();
            let flags = (OFlags::NOFOLLOW | OFlags::NONBLOCK).bits().cast_signed();
            let (mut file, mut bytes) = (OpenOptions::new().read(true).custom_flags(flags).open(place)?, Vec::new());
            // One that grows meanwhile is another one at the next look.
            Read::by_ref(&mut file).take(said.len() + 1).read_to_end(&mut bytes)?;
            format!("{} {runs}", sha256(&bytes))
        }))
    };
    match look() {
        Ok(said) => said.map(Some),
        Err(error) if matches!(error.kind(), ErrorKind::NotFound | ErrorKind::NotADirectory) => Ok(None),
        Err(error) => {
            let said = seen.map_or_else(|| "None".into(), |said| format!("({}, {})", said.len(), times(&said)[1]));
            Ok(Some(format!("unread {} {said}", error.raw_os_error().unwrap_or_default())))
        }
    }
}

fn folder(place: &Path, left: &mut u64, deep: usize) -> std::io::Result<Found<String>> {
    let mut names = BTreeSet::new();
    for one in place.read_dir()? {
        names.insert(from_os(&one?.file_name()));
    }
    names.remove(".git");
    let mut all = Vec::new();
    for name in names {
        let mark = match marked(&place.join(path(&name)), left, deep + 1) {
            Ok(mark) => mark.unwrap_or_else(|| "None".into()),
            Err(error) => return Ok(Err(error)),
        };
        for part in [name, mark] {
            all.extend_from_slice(path(&part).as_os_str().as_encoded_bytes());
            all.push(0);
        }
    }
    Ok(Ok(format!("folder {}", sha256(&all))))
}

/// Deletes what Python compiled of SMFF: an order can change it unseen, and it would run. Never through a link.
pub fn clean(root: &Path) {
    let folders = within(root).unwrap_or_else(|error| {
        complain(error); // the order can have changed what says it
        vec![root.into()]
    });
    for folder in folders {
        for name in [".agents", "hooks"] {
            let mut left = vec![folder.join(name)];
            while let Some(place) = left.pop() {
                if let Err(error) = clean_one(&place, &mut left) {
                    complain(os_error(&error, &place));
                }
            }
        }
    }
}

fn clean_one(place: &Path, left: &mut Vec<PathBuf>) -> std::io::Result<()> {
    match place.symlink_metadata() {
        Ok(said) if said.is_dir() => (),
        Err(error) if error.kind() != ErrorKind::NotFound => return Err(error),
        _ => return Ok(()),
    }
    for one in place.read_dir()? {
        let one = one?;
        let (kind, there) = (one.file_type()?, one.path());
        if !one.file_name().eq_ignore_ascii_case("__pycache__") {
            if kind.is_dir() {
                left.push(there);
            }
        } else if kind.is_dir() {
            let gone = set_permissions(&there, Permissions::from_mode(0o700)).and_then(|()| remove_dir_all(&there));
            gone.unwrap_or_else(|error| complain(os_error(&error, &there)));
        } else if kind.is_symlink() {
            remove_file(&there).unwrap_or_else(|error| complain(os_error(&error, &there)));
        }
    }
    Ok(())
}

/// The folder of the notes.
pub fn made() -> Found<PathBuf> {
    let place = order_guard::notes()?;
    DirBuilder::new().recursive(true).mode(0o700).create(&place).map_err(|error| os_error(&error, &place))?;
    Ok(place)
}

/// Notes what Git would run before an order, out of what the order writes. It vetoes any later question to Git that would run more.
pub fn note(id: &Id, root: &Path) -> Found<()> {
    let (place, folders) = (made()?, copies(root)?);
    // One whose folder was deleted has no settings of its own.
    let here: Vec<&Path> = folders.iter().filter(|one| one.is_dir()).map(PathBuf::as_path).collect();
    let note = dict([
        ("folders", Value::List(folders.iter().map(|one| named(one)).collect())),
        ("runs", Value::List(git_state::runs(&here)?.into_iter().map(word).collect())),
    ]);
    safe_fs::replace(&place, &Name::new(id.as_str())?, note.to_json().as_bytes())
}

/// Nothing of the order runs any more, and what it changed was looked at.
pub fn forget_note(id: &Id) -> Found<()> {
    let place = order_guard::notes()?.join(id.as_str());
    match remove_file(&place) {
        Err(error) if error.kind() != ErrorKind::NotFound => Err(os_error(&error, &place)),
        _ => Ok(()),
    }
}
