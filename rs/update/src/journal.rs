//! What the updates left in `.harness/backups/`: a folder for each one, with its journal and the files of before. The Python reads and
//! undoes these journals, and this reads those of the Python: no name and no meaning in them changes, and a field can be added.
use crate::data::*;
use std::fs;
use std::time::SystemTime;

use kernel::inventory::plain_path;

pub const BACKUPS: &str = ".harness/backups";

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Stage {
    Started,
    Complete,
    Restored,
}

const STAGES: [(Stage, &str); 3] = [(Stage::Started, "started"), (Stage::Complete, "complete"), (Stage::Restored, "restored")];

/// How a file was before an update, and how it left it: a digest, `link:<target>`, `not known`, or None when it is not there.
#[derive(Clone, Debug, PartialEq)]
pub struct Change {
    pub path: String,
    pub before: Option<String>,
    pub after: Option<String>,
}

pub struct Journal {
    pub id: String,
    pub stage: Stage,
    /// An old one has none.
    pub order: Option<i64>,
    pub actions: Vec<Change>,
    pub generated: Vec<Change>,
    /// The generated files as they were, while a render runs: one that has it was cut there.
    pub snapshot: Option<Vec<(String, Option<String>)>>,
    pub clis: Vec<String>,
    pub folders: Vec<String>,
    /// The record of the renders when it ended. The first None: it does not say.
    pub record: Option<Option<String>>,
    /// Undoing it leaves what was given to the project since. The program never writes `keep`: with it the Python refuses an
    /// inventory of a later version, and could not end what this began.
    pub keep_owners: bool,
    /// All of it, with what this version does not know.
    pub document: Vec<(String, Value)>,
}

/// `.restored-<n>`: undone, and out of the way.
fn undone(name: &str) -> bool {
    name.rsplit_once(".restored-").is_some_and(|(_, n)| !n.is_empty() && n.bytes().all(|b| b.is_ascii_digit()))
}

fn known(state: Option<&Value>) -> Option<Option<String>> {
    match state? {
        Value::Null => Some(None),
        Value::Text(said) => Some(Some(said.clone())),
        _ => None,
    }
}

const STRANGE: &str = "it has a value that no update writes";

/// A journal is used only if all of it can be.
fn read(id: &str, said: &[u8]) -> Result<Journal, String> {
    let document = parsed(said).ok_or("it is not JSON")?;
    Journal::of(id, document.dict().ok_or(STRANGE)?.to_vec())
}

impl Journal {
    /// By its document.
    pub fn of(id: &str, document: Vec<(String, Value)>) -> Result<Self, String> {
        let document = Value::Dict(document);
        let list = |name: &str| match document.get(name) {
            None => Ok(&[][..]),
            Some(said) => said.list().ok_or(STRANGE),
        };
        let plain = |name: &Value| plain_path(name).map_err(|error| error.to_string());
        let changes = |name: &str| -> Result<Vec<Change>, String> {
            let one = |item: &Value| {
                Ok(Change {
                    path: plain(item.get("path").unwrap_or(&Value::Null))?,
                    before: known(item.get("before")).ok_or(STRANGE)?,
                    after: known(item.get("after")).ok_or(STRANGE)?,
                })
            };
            list(name)?.iter().map(one).collect()
        };
        if document.get("actions").is_none() {
            return Err(STRANGE.into());
        }
        let order = match document.get("order") {
            None => None,
            Some(Value::Int(order)) => Some(*order),
            Some(_) => return Err(STRANGE.into()),
        };
        let snapshot = match document.get("snapshot") {
            None => None,
            Some(said) => {
                let one =
                    |(name, state): &(String, Value)| Ok::<_, String>((plain(&text(name))?, known(Some(state)).ok_or(STRANGE)?));
                Some(said.dict().ok_or(STRANGE)?.iter().map(one).collect::<Result<_, _>>()?)
            }
        };
        let said = document.get("state").and_then(Value::text);
        let Some((stage, _)) = STAGES.into_iter().find(|(_, word)| said == Some(word)) else { return Err(STRANGE.into()) };
        Ok(Journal {
            id: id.into(),
            stage,
            order,
            actions: changes("actions")?,
            generated: changes("generated")?,
            snapshot,
            clis: strings(list("clis")?),
            folders: list("folders")?.iter().map(plain).collect::<Result<_, _>>()?,
            record: known(document.get("record")),
            keep_owners: ["keep", "keep_owners"].iter().any(|name| document.get(name).is_some_and(Value::is_true)),
            document: members(&document),
        })
    }

    pub fn place(&self) -> String {
        format!("{BACKUPS}/{}", self.id)
    }

    /// What an update has changed, what its render has too, for its journal.
    pub fn list(changes: &[Change]) -> Value {
        let one = |Change { path, before, after }: &Change| {
            object([("path", text(path)), ("before", maybe(before)), ("after", maybe(after))])
        };
        Value::List(changes.iter().map(one).collect())
    }

    /// Write that it is being undone, with all that undoing it needs if it is cut.
    pub fn undoing(&mut self, root: &Path) -> Found<()> {
        self.document.retain(|(name, _)| !matches!(name.as_str(), "keep" | "snapshot"));
        if self.snapshot.take().is_some() {
            put(&mut self.document, "generated", Self::list(&self.generated));
        }
        if self.keep_owners {
            put(&mut self.document, "keep_owners", Value::Bool(true));
        }
        if let Some(order) = self.order {
            put(&mut self.document, "order", Value::Int(order));
        }
        self.become_stage(root, Stage::Started)
    }

    pub fn become_stage(&mut self, root: &Path, stage: Stage) -> Found<()> {
        let word = STAGES.iter().find(|(known, _)| *known == stage).map(|(_, word)| *word);
        put(&mut self.document, "state", text(word.unwrap_or_default()));
        write::json(root, &format!("{}/journal.json", self.place()), Value::Dict(self.document.clone()))?;
        self.stage = stage;
        Ok(())
    }

    /// Give the folder of one that was undone its other name.
    pub fn put_away(&mut self, root: &Path) -> Found<()> {
        let mut number = 1;
        let new = loop {
            let new = format!("{}.restored-{number}", self.id);
            if look::entry(&root.join(BACKUPS).join(path(&new)))?.is_none() {
                break new;
            }
            number += 1;
        };
        write::rename(root, &self.place(), &format!("{BACKUPS}/{new}"))?;
        self.id = new;
        Ok(())
    }

    /// When it was done, for one without an order: nothing writes its `.gitignore` again, and an older one left none.
    fn when(&self, root: &Path) -> Found<SystemTime> {
        let folder = root.join(path(&self.place()));
        let ignore = folder.join(".gitignore");
        let place = if look::entry(&ignore)?.is_some_and(|found| found.is_file()) { ignore } else { folder };
        fs::symlink_metadata(&place).and_then(|found| found.modified()).map_err(|error| os_error(&error, &place))
    }
}

/// The journals of the updates whose folder was not put away, from the oldest to the newest. A folder without one changed nothing. One
/// that cannot be used stops everything: its update may be half done.
pub fn journals(root: &Path) -> Found<Vec<Journal>> {
    match state(root, BACKUPS)? {
        State::Absent => return Ok(Vec::new()),
        State::Blocked(_) if look::entry(&root.join(BACKUPS))?.is_some_and(|found| found.is_dir()) => {}
        State::Blocked(why) => return refuse!("{BACKUPS} cannot be used, so nobody knows if an update was cut: {why}"),
        State::File(_) => return refuse!("{BACKUPS} is a file, so nobody knows if an update was cut"),
    }
    let mut ids = names(root, BACKUPS)?;
    ids.retain(|id| !undone(id));
    ids.sort();
    let mut found = Vec::new();
    for id in ids {
        let place = format!("{BACKUPS}/{id}");
        let name = format!("{place}/journal.json");
        let said = match state(root, &name)? {
            State::Absent => continue,
            State::Blocked(_) if look::entry(&root.join(&place))?.is_some_and(|found| found.is_file()) => continue,
            State::Blocked(why) => Err(why.to_string()),
            State::File(_) => bytes(root, &name)?.ok_or_else(|| String::from("it is gone")).and_then(|said| read(&id, &said)),
        };
        match said {
            Ok(journal) => found.push(journal),
            Err(why) => {
                return refuse!(
                    "the journal of {place} cannot be used ({why}), and its update may be half done. Nothing was changed. The files of \
                     before are in that folder, in before/ and generated/: put back by hand the ones that are missing, and \
                     installed.json in .harness/, and move the folder out of {BACKUPS}"
                );
            }
        }
    }
    let (mut ordered, mut old) = (Vec::new(), Vec::new());
    for journal in found {
        let when = journal.when(root)?;
        if journal.order.is_some() { &mut ordered } else { &mut old }.push((when, journal));
    }
    ordered.sort_by(|(_, one), (_, two)| (one.order, &one.id).cmp(&(two.order, &two.id)));
    old.sort_by(|(one, first), (two, second)| (one, &first.id).cmp(&(two, &second.id)));
    for (when, journal) in old {
        let place = ordered.iter().rposition(|(other, _)| *other <= when).map_or(0, |place| place + 1);
        ordered.insert(place, (when, journal));
    }
    Ok(ordered.into_iter().map(|(_, journal)| journal).collect())
}

pub fn refuse_unfinished(root: &Path) -> Found<()> {
    match journals(root)?.iter().find(|journal| journal.stage == Stage::Started) {
        Some(journal) => refuse!("the update {} was cut, and must be undone first: update-restore", journal.id),
        None => Ok(()),
    }
}
