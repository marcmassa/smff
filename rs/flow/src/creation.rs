//! What a person agreed to in a creation, which `create` believes by its record. An order that writes can write it, so what was there is
//! kept while the order works, and put back at its end.
//!
//! It is kept beside the notes of Git, out of what an order writes. Its digest is only for who follows the order and its guard, who have
//! it in memory: what is kept with another one is not believed.
use std::path::{Path, PathBuf};

use base::digest::sha256;
use base::error::{Found, Trouble, wrong};
use base::order_guard::notes;
use kernel::safe_fs::{self, Name, folder_of};
use rustix::fs::renameat;
use rustix::io::Errno;

/// In the Git folder that the copies share.
pub const RECORD: &str = "smff/create.json";
const LARGEST: u64 = 8 << 20;

/// `order`: the name of an order, or nothing for the start of all.
fn name(common: &Path, order: &str) -> Found<String> {
    Ok(format!("creation-{}-{order}", &sha256(common.canonicalize()?.as_os_str().as_encoded_bytes())[..24]))
}

/// The orders of a repository that keep it, which are not over, and where each one does.
pub fn kept(common: &Path) -> Found<Vec<(String, PathBuf)>> {
    let (place, begins) = (notes()?, name(common, "")?);
    let all = safe_fs::list(place.parent().unwrap_or(&place), &Name::new("runs")?)?;
    Ok(all.iter().filter_map(|(one, _)| Some((one.strip_prefix(&begins)?.into(), place.join(one)))).collect())
}

fn read(root: &Path, name: &str) -> Found<Option<Vec<u8>>> {
    safe_fs::read(root, &Name::new(name)?, Some(LARGEST))
}

fn digest(said: &[u8]) -> Option<String> {
    (!said.is_empty()).then(|| sha256(said))
}

/// Keeps what is there before an order that writes, which has its turn already. Gives its digest; None when there is none.
pub fn keep(place: &Path, common: &Path, order: &str) -> Found<Option<String>> {
    let mut was = read(common, RECORD)?;
    // What is there now can be of an order that works in another copy, or that was cut: the first one knows what was before.
    for (other, _) in kept(common)? {
        if let Some(said) = read(place, &name(common, &other)?)? {
            was = Some(said);
            break;
        }
        was = read(common, RECORD)?; // that one ended meanwhile
    }
    let was = was.unwrap_or_default();
    safe_fs::replace_own(place, &Name::new(&name(common, order)?)?, &was)?;
    Ok(digest(&was))
}

/// Puts back what was there. None when it is the same; if not, what to say to the person. `was`: what `keep` gave. `over`: nothing of the
/// order runs. With an error what is kept stays, and `create` does not go on.
pub fn end(common: &Path, order: &str, was: Option<&str>, over: bool) -> Found<Option<String>> {
    let own = Name::new(RECORD)?;
    let kept = read(&notes()?, &name(common, order)?)?.filter(|kept| digest(kept).as_deref() == was);
    let same = match (read(common, RECORD), &kept) {
        (Ok(now), Some(kept)) => now.unwrap_or_default() == *kept,
        (Ok(now), None) => was.is_none() && now.is_none(),
        (Err(_), _) => false,
    };
    let mut said = None;
    if !same {
        let to = format!("smff/orders/{order}/creation");
        let moved = aside(common, &own, &Name::new(&to)?);
        let what = match &kept {
            Some(kept) if !kept.is_empty() => {
                safe_fs::replace_own(common, &own, kept)?;
                "what was there was put back"
            }
            Some(_) => moved.map(|()| "there was none, and there is none now")?,
            None => moved.map(|()| "what was there is not known, so there is none now and `create` does not go on")?,
        };
        said = Some(format!("{order} changed the record of the creation ({RECORD}): {what}. What it left is in {to}"));
    }
    if over {
        forget(common, order)?;
    }
    Ok(said)
}

/// Whatever it is, also a link or a folder.
fn aside(common: &Path, own: &Name, to: &Name) -> Found<()> {
    let ((from, old), (folder, new)) = (folder_of(common, own, false)?, folder_of(common, to, false)?);
    match renameat(from, old, folder, new) {
        Ok(()) | Err(Errno::NOENT) => Ok(()),
        Err(error) => wrong(format!("{RECORD} cannot be moved: {}", base::error::words(&error.into()))),
    }
}

pub fn forget(common: &Path, order: &str) -> Found<()> {
    match safe_fs::remove(&notes()?, &Name::new(&name(common, order)?)?) {
        Err(Trouble::Missing(_)) => Ok(()),
        done => done,
    }
}
