//! What moved between two moments: which features of a folder, or of a copy inside it, changed state or got an approval. It only looks,
//! and says no word of whose an approval is: that is of `left`.
use std::path::{Path, PathBuf};

use base::error::{Found, wrong};

use held::copies::within;
use held::ledger::{State, States};
use held::left::{here, seen};
use held::not;

/// What each copy had then; for one that could not be read, why.
pub struct Moment(Vec<(PathBuf, Found<Option<States>>)>);

#[derive(Debug, PartialEq)]
pub struct Moved {
    pub folder: PathBuf,
    pub id: String,
    /// None: it was not there, or it is not any more.
    pub from: Option<String>,
    pub to: Option<String>,
    /// It has an approval that it had not.
    pub approved: bool,
}

fn look(folder: &Path) -> Found<Option<States>> {
    let Some((states, whole)) = seen(folder, here)? else { return Ok(None) };
    whole.map(|()| Some(states))
}

impl Moment {
    /// The folder is the first.
    pub fn now(root: &Path) -> Found<Self> {
        Ok(Self(within(root)?.into_iter().map(|folder| (folder.clone(), look(&folder))).collect()))
    }

    /// What moved since `then`, and why nothing is known of a copy: that is never said as if nothing had moved.
    pub fn since(&self, then: &Self) -> (Vec<Moved>, Vec<String>) {
        let (mut moved, mut unknown) = (Vec::new(), Vec::new());
        for (folder, now) in &self.0 {
            // A copy that was made since is compared with what its folder had.
            let was = then.0.iter().find(|(one, _)| one == folder).or(then.0.first());
            match was.map_or_else(|| wrong("nothing was looked at before"), |(_, was)| both(folder, was, now)) {
                Ok((was, now)) => moved.extend(changes(folder, &was, &now)),
                Err(error) => unknown.push(format!("what moved in {} is not known: {error}", folder.display())),
            }
        }
        (moved, unknown)
    }
}

fn both(folder: &Path, was: &Found<Option<States>>, now: &Found<Option<States>>) -> Found<(States, States)> {
    let (was, now) = (was.clone()?.unwrap_or_default(), now.clone()?);
    // It can come back with anything in it.
    if now.is_none() && !was.is_empty() {
        not(folder, "has no list of features any more")
    } else {
        Ok((was, now.unwrap_or_default()))
    }
}

fn changes(folder: &Path, was: &States, now: &States) -> Vec<Moved> {
    let status = |state: Option<&State>| state.and_then(|state| state.status.clone());
    let gone = was.keys().filter(|id| !now.contains_key(*id));
    let all = now.keys().chain(gone).map(|id| {
        let (then, now) = (was.get(id), now.get(id));
        let had = |mark: &String| then.is_some_and(|then| [&then.list, &then.work].contains(&&Some(mark.clone())));
        let approved = now.is_some_and(|now| [&now.list, &now.work].into_iter().flatten().any(|mark| !had(mark)));
        let moved = Moved { folder: folder.into(), id: id.clone(), from: status(then), to: status(now), approved };
        (moved, then.is_some() != now.is_some())
    });
    all.filter(|(one, other)| one.approved || *other || one.from != one.to).map(|(one, _)| one).collect()
}

#[cfg(test)]
#[path = "../tests/unit/moved.rs"]
mod tests;
