//! `archive-log`: a long log goes to `progress/archive/`, and a short one that points to it stays. The text is whole in the archive
//! before the log changes: cut at any moment, it is in one of the two.
use std::fs::{self, OpenOptions, Permissions};
use std::io::{ErrorKind, Write};
use std::os::unix::fs::{OpenOptionsExt, PermissionsExt};
use std::path::Path;
use std::time::{SystemTime, UNIX_EPOCH};

use base::error::{Found, Trouble, wrong};
use base::files::plain_path;
use base::text::{decoded, lines, path, strip};
use kernel::git_state::moment;
use kernel::look;
use kernel::python::os_error;
use kernel::safe_fs::{self, Name};

use crate::project::Project;

const FOLDER: &str = "progress/archive";

/// The name of a log that can be archived, without its folder and its `.md`.
pub fn log(relative: &str) -> Option<&str> {
    let name = relative.strip_prefix("progress/")?;
    name.strip_suffix(".md").filter(|stem| !stem.is_empty() && plain_path(name) && !name.contains('/'))
}

/// The archive, in a name that nobody has: the file is made only if it is not there.
fn keep(root: &Path, stem: &str, bytes: &[u8], mode: u32) -> Found<String> {
    let now = SystemTime::now().duration_since(UNIX_EPOCH).map_err(|why| Trouble::Other(why.to_string()))?;
    let day = moment(now.as_secs() as i64)[..10].replace('-', "");
    for serial in 1..10_000 {
        let relative =
            if serial == 1 { format!("{FOLDER}/{stem}-{day}.md") } else { format!("{FOLDER}/{stem}-{day}-{serial}.md") };
        let place = root.join(path(&relative));
        let mut file = match OpenOptions::new().write(true).create_new(true).mode(0o600).open(&place) {
            Err(why) if why.kind() == ErrorKind::AlreadyExists => continue,
            made => made.map_err(|why| os_error(&why, &place))?,
        };
        let written = file
            .write_all(bytes)
            .and_then(|()| file.set_permissions(Permissions::from_mode(mode)))
            .and_then(|()| file.sync_all());
        let written = written.and_then(|()| fs::File::open(root.join(FOLDER))?.sync_all());
        if let Err(why) = written {
            let _ = fs::remove_file(&place);
            return Err(os_error(&why, &place));
        }
        return Ok(relative);
    }
    wrong(format!("{FOLDER} has too many archives of {stem} of today"))
}

pub fn archive(root: &str, relative: &str) -> Found<String> {
    let project = Project::at(root)?;
    let root = project.root();
    let Some(stem) = log(relative) else { return wrong("it takes a Markdown file directly under progress/") };
    let name = Name::new(relative)?;
    for folder in ["progress", FOLDER] {
        if look::entry(&root.join(folder))?.is_some_and(|found| !found.is_dir()) {
            return wrong(format!("{folder} must be a folder, and no link"));
        }
    }
    let Some(info) = look::entry(&root.join(path(relative)))?.filter(|found| found.is_file()) else {
        return wrong(format!("{relative} is not a regular file"));
    };
    let changed = || Trouble::Late(format!("{relative} changed meanwhile: look at it, and try again"));
    let bytes = safe_fs::read(root, &name, None)?.ok_or_else(changed)?;
    let text = decoded(&bytes);
    let title = lines(&text).next().filter(|first| first.starts_with("# ") && !strip(&text).is_empty());
    let title = title.map_or_else(|| format!("# {stem}"), String::from);
    // This makes the folder, through no link.
    safe_fs::folder_of(root, &Name::new(&format!("{FOLDER}/{stem}"))?, true)?;
    let archived = keep(root, stem, &bytes, info.permissions().mode() & 0o777)?;
    let pointer = format!("{title}\n\n> Earlier entries: `{archived}`. Read them only when history is needed.\n");
    let shortened = match safe_fs::read(root, &name, None) {
        Ok(Some(now)) if now == bytes => safe_fs::replace(root, &name, pointer.as_bytes()),
        Ok(_) => Err(changed()),
        Err(why) => Err(why),
    };
    if let Err(why) = shortened {
        // The log is whole in its place, or the archive stays.
        if safe_fs::read(root, &name, None).is_ok_and(|now| now.is_some_and(|now| now.starts_with(&bytes))) {
            let _ = fs::remove_file(root.join(path(&archived)));
        }
        return Err(why);
    }
    Ok(archived)
}
