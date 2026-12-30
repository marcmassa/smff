//! The records of the checks, which every worktree shares. Their readers take one that is cut for one with no pass: here it is named.
use std::path::{Path, PathBuf};
use std::sync::mpsc::channel;
use std::thread;
use std::time::Duration;

use base::error::{Found, Trouble};
use base::files::LIST;
use base::json::{Value, parse_bytes};
use base::text::{from_os, path};
use kernel::git_state::{common_folder, verification_place};
use kernel::look;

/// Where `verify` keeps its results: what the person says, or by the repository.
fn results(root: &Path, common: &Path) -> Found<PathBuf> {
    let Some(said) = std::env::var_os("HARNESS_VERIFY_DIR").filter(|said| !said.is_empty()) else {
        return verification_place(root, Some(common));
    };
    let said = from_os(&said);
    Ok(match (said.strip_prefix("~/"), std::env::home_dir()) {
        (Some(rest), Some(home)) => home.join(path(rest)),
        _ => root.join(path(&said)),
    })
}

fn look_at(place: &Path, again: &str) -> Option<String> {
    let said = from_os(place.as_os_str());
    match look::read(place, LIST).map(|bytes| bytes.map(|bytes| parse_bytes(&bytes))) {
        Ok(None) => None,
        Ok(Some(Some(Value::Dict(runs)))) if runs.iter().all(|(_, run)| run.dict().is_some()) => None,
        Ok(Some(_)) => Some(format!("{said} is cut or damaged, and what passed is not known: delete it, and run {again}")),
        Err(why) => Some(format!("{said} cannot be read, and what passed is not known: {why}")),
    }
}

fn all(root: &Path) -> Found<Vec<String>> {
    let checks = |folder: PathBuf| look_at(&folder.join("checks.json"), "`./check.sh`");
    let Some(common) = common_folder(root)? else { return Ok(checks(root.join(".harness")).into_iter().collect()) };
    let verified = look_at(&results(root, &common)?.join("verified.json"), "`./.agents/bootstrap.sh verify`");
    Ok(checks(common.join("smff")).into_iter().chain(verified).collect())
}

/// An answer that needs Git, or the error that it did not come in time: Git may wait for ever.
pub fn timely<T: Send + 'static>(limit: Duration, ask: impl FnOnce() -> Found<T> + Send + 'static) -> Found<T> {
    let (say, hear) = channel();
    thread::spawn(move || say.send(ask()));
    let late = |_| Trouble::Late(format!("Git did not answer in {} s", limit.as_secs()));
    hear.recv_timeout(limit).map_err(late)?
}

/// What is wrong with them.
pub fn damaged(root: &Path, limit: Duration) -> Vec<String> {
    let root = root.to_path_buf();
    timely(limit, move || all(&root)).unwrap_or_else(|why| vec![format!("the records of the checks were not looked at: {why}")])
}

#[cfg(test)]
#[path = "../tests/unit/records.rs"]
mod tests;
