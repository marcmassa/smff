//! A release, whole in memory: what `export` writes, what a plan compares and what an update copies. It comes from this checkout
//! (`build.rs`) or from a folder that `export` wrote.
use crate::data::*;
use std::path::PathBuf;

use kernel::inventory;

/// One line of an inventory.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Entry {
    /// How SMFF left it; None when nobody knows, or when it was only accepted.
    pub baseline: Option<String>,
    /// It is of the project: no update writes it.
    pub seed: bool,
    /// What the person's file was when the release's was accepted in its place.
    pub accepted: Option<String>,
}

/// An inventory, with the document to write it again.
pub struct Record {
    pub version: Value,
    pub files: BTreeMap<String, Entry>,
    /// The conflicts that an earlier update left, of files that its release did not have.
    pub unshipped: BTreeSet<String>,
    pub document: Value,
}

pub struct Release {
    /// The folder with its schemas: that of the release, or the checkout.
    pub root: PathBuf,
    pub files: BTreeMap<String, Piece>,
    pub record: Record,
    pub catalogue: Catalogue,
}

impl Record {
    pub fn of(document: Value) -> Self {
        let word = |entry: &Value, name: &str| entry.get(name).and_then(Value::text).map(String::from);
        let entry = |entry: &Value| Entry {
            baseline: word(entry, "sha256"),
            seed: word(entry, "ownership").as_deref() == Some("seed"),
            accepted: word(entry, "accepted"),
        };
        let files = document.get("files").and_then(Value::dict).unwrap_or_default();
        let unshipped = document.get("unshipped").and_then(Value::list).unwrap_or_default();
        Self {
            version: document.get("framework_version").cloned().unwrap_or(Value::Null),
            files: files.iter().map(|(name, said)| (name.clone(), entry(said))).collect(),
            unshipped: strings(unshipped),
            document,
        }
    }

    /// That of a folder, by the formats that `smff` knows. None when it has none.
    pub fn read(root: &Path, smff: &Path) -> Found<Option<Self>> {
        if let State::Blocked(why) = state(root, INVENTORY)? {
            return refuse!("{INVENTORY} cannot be used: {why}");
        }
        Ok(inventory::load(root, smff)?.map(Self::of))
    }
}

/// The modules of a folder; none in a release from before there were any.
pub fn catalogue(root: &Path) -> Found<Catalogue> {
    if state(root, CATALOGUE)? == State::Absent { Ok(Catalogue::default()) } else { optional::catalogue(root) }
}

impl Release {
    /// The one of a folder. Each file has to be there as its inventory says: an update copies only what was seen here.
    pub fn read(folder: &Path, smff: &Path) -> Found<Self> {
        let place = from_os(folder.as_os_str());
        let Some(record) = Record::read(folder, smff)? else {
            return refuse!("the release {place} has no {INVENTORY}: give a folder that `export` wrote");
        };
        let mut files = BTreeMap::new();
        for (name, entry) in &record.files {
            if let State::Blocked(why) = state(folder, name)? {
                return refuse!("release file is not a regular file: {name} ({why})");
            }
            let Some(found) = piece(folder, name)? else {
                return refuse!("the release does not have {name}, which it lists");
            };
            if entry.baseline.as_deref() != Some(&sha256(&found.bytes)) {
                return refuse!("{name} of the release is not what it lists: export it again");
            }
            files.insert(name.clone(), found);
        }
        Ok(Self { root: folder.into(), files, record, catalogue: catalogue(folder)? })
    }

    /// Whether it has a path of the catalogue: a file, or a folder with `/` at its end.
    pub fn has(&self, path: &str) -> bool {
        if path.ends_with('/') { self.files.keys().any(|name| name.starts_with(path)) } else { self.files.contains_key(path) }
    }

    /// The text of a file, empty when it does not have it.
    pub fn text(&self, name: &str) -> String {
        self.files.get(name).map(|piece| String::from_utf8_lossy(&piece.bytes).into_owned()).unwrap_or_default()
    }
}
