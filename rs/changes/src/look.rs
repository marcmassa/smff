//! What one change has, and whether it waits (R1, R3).
use std::collections::BTreeSet;

use base::error::Found;
use base::text::from_system;
use kernel::safe_fs::Name;

use crate::aside::{Changed, Tree};
use crate::git::ABOUT;
use crate::list::{Change, Project};
use crate::tree::{self, Seen};

/// The commits of the main line that can have received a work with other commits.
const LOOKED: usize = 20;

pub struct Look {
    pub seen: Option<Found<Seen>>,
    /// The difference is between these two.
    pub before: String,
    pub after: String,
    pub files: Vec<Changed>,
    /// The files that are not in the last commit as they are now.
    pub unsaved: BTreeSet<Name>,
    /// Of them, those that the last commit changes too, from `before`: a merge brings that version, and not the one of `files`.
    pub saved: Vec<Changed>,
    /// The folder has, or can have, something that the last commit lacks.
    pub dirty: bool,
    /// The main lines that have its last commit.
    pub within: Vec<String>,
    /// Its merge into each main line, that of here first; None when its last commit is in one.
    pub merges: Option<Vec<(String, Merged)>>,
    pub apart: bool,
    pub received: Received,
    pub waits: bool,
}

/// Whether a main line has the work of a commit that is not in it.
#[derive(Clone, Copy, PartialEq)]
pub enum Received {
    No,
    /// To merge it brings nothing.
    Yes,
    /// It would have brought nothing to what the line was once, and the line changed that afterwards.
    Once,
}

/// The files that a merge would leave, and those in conflict; an error is why it is not known.
pub type Merged = Found<(Tree, Vec<Name>)>;

impl Project {
    /// What a change has, and whether it waits. Of the secrets, only those that are `asked` for are shown.
    pub fn look(&self, change: &Change, asked: &[Name]) -> Found<Look> {
        let (aside, commit) = (&self.aside, &change.commit);
        let seen = change.folder.as_ref().map(|folder| tree::read(aside, folder, commit, asked, &[]));
        let mut after = commit;
        let (mut unsaved, mut dirty) = (BTreeSet::new(), false);
        match &seen {
            Some(Ok(seen)) => {
                unsaved = aside.files(commit, &seen.tree)?.into_iter().map(|file| file.name).collect();
                // A file of `rules` is in one of these too.
                dirty = !(unsaved.is_empty() && seen.changed.is_empty() && seen.unknown.is_empty());
                if !unsaved.is_empty() {
                    after = &seen.tree;
                }
            }
            Some(Err(_)) => dirty = true,
            None => (),
        }
        let after = after.clone();
        let (mut before, mut merges, mut apart, mut received) = (commit.clone(), None, false, Received::Yes);
        let mut within = Vec::new();
        if change.out {
            let left = aside.left(commit, &self.main.tips())?;
            let merged: Vec<(&str, Merged)> = self.main.tips().into_iter().map(|tip| (tip, aside.merged(tip, commit))).collect();
            received = self.received(change, left.as_deref(), &merged)?;
            // What the line had once is not in it now, and a merge would bring it: with more to read, all of it is shown.
            if received == Received::No || dirty && received == Received::Once {
                apart = left.is_none();
                before = left.unwrap_or_else(|| empty(commit).into());
            }
            merges = Some(self.main.names().into_iter().zip(merged.into_iter().map(|(_, merged)| merged)).collect());
        } else if dirty {
            for (name, tip) in self.main.names().into_iter().zip(self.main.tips()) {
                if aside.shared(commit, tip)?.as_ref() == Some(commit) {
                    within.push(name);
                }
            }
        }
        let waits = dirty || received == Received::No;
        let files = if waits { aside.files(&before, &after)? } else { Vec::new() };
        let mut saved = if unsaved.is_empty() { Vec::new() } else { aside.files(&before, commit)? };
        saved.retain(|file| unsaved.contains(&file.name));
        Ok(Look { seen, before, after, files, unsaved, saved, dirty, within, merges, apart, received, waits })
    }

    /// As when a server squashed it. `merged` is its merge into each main line.
    fn received(&self, change: &Change, left: Option<&str>, merged: &[(&str, Merged)]) -> Found<Received> {
        let (aside, commit) = (&self.aside, change.commit.as_str());
        let Some(left) = left else { return Ok(Received::No) };
        // When it is not known, it waits. A conflict can leave the files of the line as they were.
        let nothing = |tip: &str, merged: &Merged| -> Found<bool> {
            match merged {
                Ok((tree, names)) if names.is_empty() => Ok(aside.files(tip, tree)?.is_empty()),
                _ => Ok(false),
            }
        };
        for (tip, merged) in merged {
            if nothing(tip, merged)? {
                return Ok(Received::Yes);
            }
        }
        for (tip, _) in merged.iter().filter(|(_, merged)| merged.as_ref().is_ok_and(|(_, names)| !names.is_empty())) {
            // The line can have changed the same files after it received them: it is asked of what the line was then. Only its date
            // tells such a work from one that brings back what the line had, and one that is older than where it began is false.
            let made = self.about.get(commit).map_or(0, |about| about.at);
            let began = from_system(&aside.tell(aside.git(), &ABOUT, [left], b'\n')?);
            if began.split('\0').nth(1).and_then(|at| at.parse().ok()).is_none_or(|began: i64| made < began) {
                return Ok(Received::No);
            }
            let names = aside.files(left, commit)?;
            // Each one is asked in a line, and an empty line is an error.
            let names = names.iter().map(|file| file.name.as_str()).filter(|name| !name.contains('\n'));
            let without = format!("^{commit}");
            let asked = [*tip, &without, "--"].into_iter().chain(names);
            let args = ["rev-list", "--first-parent", "--timestamp", "--reverse", "--stdin"];
            let said = from_system(&aside.tell(aside.git(), &args, asked, b'\n')?);
            let later =
                said.lines().filter_map(|line| line.split_once(' ')).filter(|(at, _)| at.parse().is_ok_and(|at: i64| at >= made));
            for (_, then) in later.take(LOOKED) {
                if nothing(then, &aside.merged(then, commit))? {
                    return Ok(Received::Once);
                }
            }
        }
        Ok(Received::No)
    }
}

/// The tree without files, which Git knows without having it.
fn empty(commit: &str) -> &'static str {
    match commit.len() {
        40 => "4b825dc642cb6eb9a060e54bf8d69288fbee4904",
        _ => "6ef19b41225c5369f1c104d45d8d85efa9b057b53b14b4b9b939dd74decc5321",
    }
}
