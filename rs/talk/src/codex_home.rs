//! The folder that Codex starts with when the person has rules: it has links to what is theirs, and no rules. Nothing of theirs is
//! written, moved or deleted here.
use std::fs::DirBuilder;
use std::os::unix::fs::{DirBuilderExt, MetadataExt, symlink};
use std::path::{Path, PathBuf};

use base::digest::sha256;
use base::error::{Found, wrong};
use base::json::Value;
use held::record::word;

use crate::may_codex::{rule, rules};

/// The first three have to be there: Codex makes no folder through a link. Without the locks, two Codex would write at once.
const LINKS: [&str; 8] =
    ["auth.json", "sessions", "thread-writer-locks", "auth.lock", "config.toml", ".env", "AGENTS.md", "archived_sessions"];
const SYSTEM: &str = "/etc/codex/config.toml";

/// A folder that the environment names, or one in that of the person.
fn named(name: &str, other: &str) -> Option<PathBuf> {
    let said = std::env::var_os(name).filter(|said| !said.is_empty()).map(PathBuf::from);
    said.or_else(|| Some(std::env::home_dir()?.join(other)))
}

fn theirs(root: &Path) -> Option<PathBuf> {
    root.join(named("CODEX_HOME", ".codex")?).canonicalize().ok()
}

/// Whether Codex needs a folder without rules. An error when that is not enough.
fn needs(theirs: &Path, system: &Path) -> Found<bool> {
    rules(system)?;
    let Some(rule) = rule(&theirs.join("config.toml"))? else { return Ok(false) };
    let Some(lost) = LINKS[..3].iter().find(|name| !theirs.join(name).exists()) else { return Ok(true) };
    let why = if *lost == LINKS[0] { "the login can be in the keyring of the system" } else { "use Codex once in a terminal" };
    let (rule, theirs) = (rule.display(), theirs.display());
    wrong(format!(
        "{rule} lets Codex run commands without asking, and without it a talk needs {theirs}/{lost}, which is not there: {why}"
    ))
}

/// It makes the folder in `base`, with its links. What is there and is not as SMFF makes it is an error, and stays.
fn made(theirs: &Path, base: &Path, root: &Path) -> Found<PathBuf> {
    DirBuilder::new().recursive(true).mode(0o700).create(base)?;
    let own = base.canonicalize()?.join(format!("codex-{}", &sha256(theirs.as_os_str().as_encoded_bytes())[..16]));
    if own.starts_with(root) {
        return wrong(format!("Codex could write in {}", own.display()));
    }
    let _ = DirBuilder::new().mode(0o700).create(&own); // it can be there, and so can each link
    let said = own.symlink_metadata()?;
    let mut good = said.is_dir() && said.uid() == rustix::process::geteuid().as_raw() && said.mode() & 0o077 == 0;
    for name in LINKS {
        let (link, to) = (own.join(name), theirs.join(name));
        if good {
            let _ = symlink(&to, &link);
            good = link.read_link().is_ok_and(|is| is == to);
        }
    }
    if good { Ok(own) } else { wrong(format!("{} is not as SMFF makes it. Look at it, and move it away", own.display())) }
}

/// The `CODEX_HOME` of a talk of this folder; None for that of the person.
pub fn own(root: &Path) -> Found<Option<PathBuf>> {
    let Some(theirs) = theirs(root) else { return Ok(None) };
    if !needs(&theirs, Path::new(SYSTEM))? {
        return Ok(None);
    }
    let base = named("XDG_CONFIG_HOME", ".config").filter(|base| base.is_absolute());
    let Some(base) = base else { return wrong("the folder of settings is no whole path") };
    made(&theirs, &base.join("smff"), root).map(Some)
}

/// Why a CLI cannot hold a talk now, by its name.
pub fn stops() -> Value {
    let why = theirs(Path::new("/")).and_then(|theirs| needs(&theirs, Path::new(SYSTEM)).err());
    Value::Dict(why.map(|why| ("codex".into(), word(why.to_string()))).into_iter().collect())
}

#[cfg(test)]
#[path = "../tests/unit/codex_home.rs"]
mod tests;
