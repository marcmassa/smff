//! `review-copy`: the files of a project in a folder of its own, for a reviewer to break. The original is only read. Nothing is written
//! in a folder that has something, and no link is followed or copied. The mark that says of whom it is a copy is written last.
use std::collections::BTreeSet;
use std::collections::hash_map::RandomState;
use std::fs::{self, DirBuilder, Metadata, OpenOptions, Permissions};
use std::hash::{BuildHasher, Hasher};
use std::io::{ErrorKind, Write};
use std::os::unix::fs::{DirBuilderExt, MetadataExt, OpenOptionsExt, PermissionsExt};
use std::path::{Path, PathBuf};
use std::time::Duration;

use base::error::{Found, Trouble, wrong};
use base::files::{entries, real};
use base::json::Value;
use base::text::{from_os, path};
use checks::inputs::project_files;
use checks::quality::save_record;
use kernel::impl_log;
use kernel::look;
use kernel::python::os_error;
use kernel::safe_fs::{self, Name};

use crate::digest;
use crate::project::{Project, steering};
use crate::records::timely;

const MARK: &str = ".harness/review-copy.json";
const GIT: Duration = Duration::from_secs(60);
/// Names that a note shows.
const SHOWN: usize = 5;

pub struct Asked<'a> {
    pub root: &'a str,
    pub to: Option<&'a str>,
    pub from: Option<&'a str>,
    pub id: Option<&'a str>,
}

enum Entry {
    Gone,
    /// A link, a special file, another repository, or what is under a link.
    Other,
    File(Metadata),
}

/// What a name is, looking at each folder of its path without following any.
fn kind(root: &Path, name: &Name) -> Found<Entry> {
    let mut here = root.to_path_buf();
    let mut parts = name.parts().peekable();
    while let Some(part) = parts.next() {
        here.push(path(part));
        let Some(info) = look::entry(&here)? else { return Ok(Entry::Gone) };
        match parts.peek() {
            Some(_) if info.is_dir() => (),
            Some(_) if info.is_symlink() => return Ok(Entry::Other),
            Some(_) => return Ok(Entry::Gone),
            None if info.is_file() => return Ok(Entry::File(info)),
            None => return Ok(Entry::Other),
        }
    }
    Ok(Entry::Gone)
}

/// The new folder, looked at by what it is and not by its name, which can be written in more than one way.
fn outside(target: &Path, origins: &[&Path]) -> Found<()> {
    let own = |place: &Path| Ok::<_, Trouble>(look::seen(place)?.map(|info| (info.dev(), info.ino())));
    for origin in origins {
        let origin = own(origin)?;
        for above in target.ancestors() {
            if origin.is_some() && own(above)? == origin {
                return wrong("the copy must be outside the repository");
            }
        }
    }
    Ok(())
}

/// The folder for the copy, and whether this made it.
fn place(to: Option<&str>, origins: &[&Path]) -> Found<(PathBuf, bool)> {
    let made = |place: &Path, mode| DirBuilder::new().mode(mode).create(place);
    let Some(to) = to else {
        let folder = path(&real(&from_os(std::env::temp_dir().as_os_str())));
        outside(&folder, origins)?;
        loop {
            let target = folder.join(format!("review-{:016x}", RandomState::new().build_hasher().finish()));
            match made(&target, 0o700) {
                Err(why) if why.kind() == ErrorKind::AlreadyExists => (),
                done => return done.map(|()| (target.clone(), true)).map_err(|why| os_error(&why, &target)),
            }
        }
    };
    if to.is_empty() {
        return wrong("--to needs a folder");
    }
    let whole = real(to);
    let target = path(&whole);
    outside(&target, origins)?;
    match look::entry(&target)? {
        Some(info) if !info.is_dir() => wrong(format!("{to} is not a folder")),
        Some(_) if !entries(&whole, ".", std::slice::from_ref(&whole))?.is_empty() => wrong(format!("{to} is not empty")),
        Some(_) => Ok((target, false)),
        None => {
            if let Some(above) = target.parent() {
                fs::create_dir_all(above).map_err(|why| os_error(&why, above))?;
            }
            made(&target, 0o777).map_err(|why| os_error(&why, &target))?;
            Ok((target, true))
        }
    }
}

/// What the review brief sends to read, as far as it is there.
fn reading(project: &Project, id: Option<&str>) -> Found<Vec<String>> {
    let feature = project.feature(id)?;
    let spec = project.spec_with_tasks(&feature)?;
    let mut files: Vec<String> =
        ["requirements.md", "design.md", "tasks.md"].iter().map(|name| format!("{spec}/{name}")).collect();
    let log = impl_log::path(&feature);
    files.extend(digest::fresh(project, &log).ok().flatten());
    files.push(log);
    files.extend(project.manifest()?.iter().flat_map(steering));
    Ok(files)
}

struct Copy {
    target: PathBuf,
    count: usize,
    seen: BTreeSet<String>,
    left: Vec<String>,
}

impl Copy {
    fn take(&mut self, root: &Path, relative: &str) -> Found<()> {
        if !self.seen.insert(relative.into()) {
            return Ok(());
        }
        // A path out of the project, which only the settings can name.
        let Ok(name) = Name::new(relative) else {
            self.left.push(relative.into());
            return Ok(());
        };
        let info = match kind(root, &name)? {
            Entry::Gone => return Ok(()),
            Entry::Other => {
                self.left.push(relative.into());
                return Ok(());
            }
            Entry::File(info) => info,
        };
        let Some(bytes) = safe_fs::read(root, &name, None)? else { return Ok(()) };
        // This makes its folders, through no link.
        safe_fs::folder_of(&self.target, &name, true)?;
        let place = self.target.join(path(name.as_str()));
        let failed = |why| os_error(&why, &place);
        let mut file = match OpenOptions::new().write(true).create_new(true).mode(0o600).open(&place) {
            // Two names that are one on this disk.
            Err(why) if why.kind() == ErrorKind::AlreadyExists => {
                self.left.push(relative.into());
                return Ok(());
            }
            made => made.map_err(failed)?,
        };
        file.write_all(&bytes).map_err(failed)?;
        file.set_permissions(Permissions::from_mode(info.permissions().mode() & 0o777)).map_err(failed)?;
        file.set_modified(info.modified().map_err(failed)?).map_err(failed)?;
        self.count += 1;
        Ok(())
    }

    fn fill(&mut self, project: &Project, source: &Path, files: &[String], texts: &[String]) -> Found<Vec<String>> {
        for relative in files {
            self.take(source, relative)?;
        }
        let mut notes = Vec::new();
        for relative in texts {
            if source != project.root()
                && self.seen.contains(relative)
                && let Ok(name) = Name::new(relative)
                && matches!(kind(project.root(), &name)?, Entry::File(_))
                && let Some(own) = safe_fs::read(&self.target, &name, None)?
                && safe_fs::read(project.root(), &name, None)?.as_ref() != Some(&own)
            {
                notes.push(format!(
                    "{relative} of the copy is the one of {}, and the project has another",
                    from_os(source.as_os_str())
                ));
            }
            self.take(project.root(), relative)?;
        }
        save_record(&self.target, Path::new(MARK), &Value::Text(from_os(project.root().as_os_str())))?;
        Ok(notes)
    }
}

/// `<folder> (<n> files)`, and what a person has to know of the copy.
pub fn copy(asked: &Asked) -> Found<(String, Vec<String>)> {
    let project = Project::at(asked.root)?;
    let source = asked
        .from
        .map_or_else(|| Ok(project.root().to_path_buf()), |from| Project::at(from).map(|one| one.root().to_path_buf()))?;
    let mut notes = Vec::new();
    let texts = match (asked.id, project.features()?) {
        (None, None) => Vec::new(),
        (None, Some(features)) if features.is_empty() => Vec::new(),
        (id, _) => match reading(&project, id) {
            Err(why) if id.is_none() => {
                notes.push(format!("only what Git has is copied, and not the texts of a feature: {why}"));
                Vec::new()
            }
            texts => texts?,
        },
    };
    let of = source.clone();
    let files = timely(GIT, move || project_files(&of))?;
    let (target, made) = place(asked.to, &[project.root(), &source])?;
    let mut copy = Copy { target: target.clone(), count: 0, seen: BTreeSet::new(), left: Vec::new() };
    match copy.fill(&project, &source, &files, &texts) {
        Ok(more) => notes.extend(more),
        Err(why) => {
            // Only a folder that this made is taken away.
            let gone = made && fs::remove_dir_all(&target).is_ok();
            let rest =
                if gone { String::new() } else { format!("; {} has a part of the copy: delete it", from_os(target.as_os_str())) };
            return wrong(format!("{why}{rest}"));
        }
    }
    if !copy.left.is_empty() {
        let more = copy.left.len().saturating_sub(SHOWN);
        let more = if more > 0 { format!(" and {more} more") } else { String::new() };
        let shown = copy.left.iter().take(SHOWN).cloned().collect::<Vec<_>>().join(", ");
        notes.push(format!(
            "{} not copied, as they are links, special files or other repositories: {shown}{more}",
            copy.left.len()
        ));
    }
    Ok((format!("{} ({} files)", from_os(target.as_os_str()), copy.count), notes))
}
