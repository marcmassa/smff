//! What a turn of a talk that writes changed in its folder: the files, the features and the tasks.
use std::collections::BTreeSet;
use std::path::Path;

use base::error::Found;
use base::json::Value;
use base::text::from_os;
use held::changed::{changed, start};
use held::record::{dict, or_null, word};
use kernel::{look, spec_paths::SPEC_BASES};

use crate::channel::Fields;
use crate::moved::{Moment, Moved};

/// Names that are said.
const NAMED: usize = 1000;
const LARGEST: u64 = 4_000_000;

/// The spec and the number of each task that is marked.
type Marks = BTreeSet<(String, String)>;

fn done(line: &str) -> Option<&str> {
    let said = line.trim_start_matches([' ', '\t', '-', '*', '+']);
    let said = said.strip_prefix("[x]").or_else(|| said.strip_prefix("[X]"))?.trim_start_matches([' ', '*', '_']);
    let task = said.split(|one: char| !one.is_ascii_alphanumeric() && one != '.').next()?.trim_end_matches('.');
    task.strip_prefix('T')?.starts_with(|one: char| one.is_ascii_digit()).then_some(task)
}

fn marks(root: &Path) -> Found<Marks> {
    let mut all = Marks::new();
    for base in SPEC_BASES.map(|base| root.join(base)).iter().filter(|base| base.is_dir()) {
        for spec in base.read_dir()? {
            let spec = spec?;
            let said = look::read(&spec.path().join("tasks.md"), LARGEST)?.unwrap_or_default();
            let name = from_os(&spec.file_name());
            all.extend(String::from_utf8_lossy(&said).lines().filter_map(done).map(|task| (name.clone(), task.into())));
        }
    }
    Ok(all)
}

pub struct Before {
    files: Value,
    features: Moment,
    marks: Found<Marks>,
}

fn moved(one: Moved) -> Value {
    dict([
        ("id", word(one.id)),
        ("folder", word(from_os(one.folder.as_os_str()))),
        ("from", or_null(one.from)),
        ("to", or_null(one.to)),
        ("approved", Value::Bool(one.approved)),
    ])
}

impl Before {
    pub fn now(root: &Path) -> Found<Self> {
        Ok(Self { files: start(root)?, features: Moment::now(root)?, marks: marks(root) })
    }

    /// `files` and `marked` are null when they are not known, and `unknown` says why.
    pub fn since(&self, root: &Path) -> Fields {
        let mut unknown = Vec::new();
        let files = match changed(root, &self.files) {
            Ok(mut files) => {
                let more = files.len().saturating_sub(NAMED);
                files.truncate(NAMED);
                files.extend((more > 0).then(|| format!("and {more} more")));
                Value::List(files.into_iter().map(Value::Text).collect())
            }
            Err(error) => {
                unknown.push(error.to_string());
                Value::Null
            }
        };
        let not = |error| (Vec::new(), vec![format!("what moved is not known: {error}")]);
        let (features, not) = Moment::now(root).map_or_else(not, |now| now.since(&self.features));
        unknown.extend(not);
        let marked = self.marks.clone().and_then(|was| {
            let new = marks(root)?;
            let new = new.difference(&was).take(NAMED).map(|(spec, task)| dict([("spec", word(spec)), ("task", word(task))]));
            Ok(Value::List(new.collect()))
        });
        let marked = marked.unwrap_or_else(|error| {
            unknown.push(format!("which tasks were marked is not known: {error}"));
            Value::Null
        });
        vec![
            ("files", files),
            ("moved", Value::List(features.into_iter().map(moved).collect())),
            ("marked", marked),
            ("unknown", Value::List(unknown.into_iter().map(Value::Text).collect())),
        ]
    }
}
