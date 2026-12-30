//! What Git would run by the settings and hooks of a project. Git reads each file of settings from its input, out of the project, so
//! that nothing of them acts.
use std::time::Duration;

use base::error::{Found, Trouble, wrong};
use base::files::{entries, is_folder, is_there, join, read_bytes, real};
use base::git::runs_program;
use base::text::visible;
use kernel::git_state::{Env, git_as};

use crate::files;

pub(crate) const LARGEST: u64 = 1_000_000;
/// Bytes that Git can say of a file.
const SAID: usize = 2_000_000;
const SECONDS: Duration = Duration::from_secs(2);

/// Whether a folder is one of Git, whatever its name.
pub fn is_repository(folder: &str) -> bool {
    let head = read_bytes(&join(folder, "HEAD"), LARGEST, &[folder.into()]).unwrap_or_default();
    let is_ref = head.strip_prefix(b"ref:").is_some_and(|rest| rest.trim_ascii_start().starts_with(b"refs/"));
    let is_commit = head.len() >= 40 && head[..40].iter().all(|byte| matches!(byte, b'0'..=b'9' | b'a'..=b'f'));
    (is_ref || is_commit) && ["objects", "refs"].iter().all(|name| is_folder(&join(folder, name)).unwrap_or(false))
}

/// Why what Git would run is not known, for a folder of Git that is not one of its own.
pub(crate) fn strange(own: &str) -> Option<&'static str> {
    if is_there(&join(own, "commondir")).unwrap_or(true) {
        return Some("its settings are in another folder: what git would run is not known");
    }
    (!is_repository(own)).then_some("it is not a repository: what git would run is not known")
}

/// The settings of a file, without those of the files that it includes. None when it is not there.
pub(crate) fn listed(place: &str, root: &str) -> Found<Vec<(String, String)>> {
    let said = match read_bytes(place, LARGEST, &[root.into()]) {
        Err(Trouble::Missing(_)) => return Ok(Vec::new()),
        said => said?,
    };
    // Each setting repeats the name of its section, so a small file can say a lot.
    let lines = || said.split(|byte| *byte == b'\n');
    if lines().map(<[u8]>::len).max().unwrap_or(0).saturating_mul(lines().count()) > SAID {
        return wrong("it is too large");
    }
    let words = ["config", "--file", "-", "--no-includes", "--list", "-z"];
    let ended = git_as(Env::All, std::path::Path::new("/"), &words, Some(&said), Some(SECONDS)).map_err(|error| match error {
        Trouble::Missing(_) => Trouble::Other("git is not installed".into()),
        Trouble::Late(_) => Trouble::Late("git takes too long".into()),
        other => other,
    })?;
    if !ended.well() {
        return wrong("git does not understand it");
    }
    let pair =
        |one: &str| one.split_once('\n').map_or_else(|| (one.into(), String::new()), |(name, value)| (name.into(), value.into()));
    Ok(ended.text().split('\0').filter(|one| !one.is_empty()).map(pair).collect())
}

/// Each hook with its mark, or where it leads, and each setting that runs something. What cannot be known is one more.
pub fn runs(root: &str) -> Vec<(String, String)> {
    let own = join(root, ".git");
    if let Some(why) = strange(&own) {
        return vec![(".git".into(), why.into())];
    }
    let (mut found, mut unknown) = (Vec::new(), Vec::new());
    match entries(&own, "hooks", &[root.into()]) {
        Ok(hooks) => {
            for name in hooks.into_keys().filter(|name| !name.ends_with(".sample")) {
                let place = format!(".git/hooks/{name}");
                let is = files::get(root, &place).map_or_else(|| real(&join(root, &place)), |found| files::mark(&found));
                found.push((format!("hooks/{}", visible(&name, false)), is));
            }
        }
        Err(Trouble::Missing(_)) => (),
        Err(error) => unknown.push((".git/hooks".into(), error.why())),
    }
    for name in ["config", "config.worktree"] {
        match listed(&join(&own, name), root) {
            Ok(all) => found.extend(all.into_iter().filter(|(name, value)| name == "core.worktree" || runs_program(name, value))),
            Err(error) => unknown.push((format!(".git/{name}"), error.why())),
        }
    }
    found.extend(unknown);
    found
}
