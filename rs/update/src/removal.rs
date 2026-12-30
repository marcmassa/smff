//! `update-remove`: SMFF out of a project, by its inventory. What is as SMFF left it goes, with a copy; what the person changed or keeps,
//! and all that the inventory does not name, stays and is told. `update-restore` undoes it, as any other update.

use crate::data::*;

use crate::apply::{Last, Work};
use crate::plan;
use crate::release::Entry;
use crate::rendered::{self, RECORD};

/// What its journal says that the project went to.
const REMOVED: &str = "removed";

pub struct Removal {
    installed: Record,
    all: Vec<Action>,
}

/// `gone` is of a file that is not there.
fn word(act: Act) -> &'static str {
    if act == Act::Forget { "gone" } else { act.word() }
}

fn decide(entry: &Entry, current: Result<Option<&str>, &'static str>) -> (Act, &'static str) {
    let current = match current {
        Err(why) => return (Act::Keep, why),
        Ok(current) => current,
    };
    match plan::decide(Some(entry), None, current) {
        (Act::Remove, _) => (Act::Remove, "unchanged since install"),
        (Act::Conflict, _) if entry.baseline.is_some() => (Act::Keep, "changed locally"),
        (Act::Conflict, _) if entry.accepted.is_some() => {
            (Act::Keep, "accepted, and still yours: update-apply did not replace it")
        }
        (Act::Conflict, _) => (Act::Keep, "uncertain baseline (legacy adoption)"),
        said => said,
    }
}

impl Removal {
    pub fn look(root: &Path, smff: &Path) -> Found<Self> {
        let Some(installed) = Record::read(root, smff)? else {
            return refuse!("the project has no {INVENTORY}: nobody knows what in it is of SMFF");
        };
        journal::refuse_unfinished(root)?;
        let mut all = Vec::new();
        for (path, entry) in &installed.files {
            let state = mark(root, path, false)?;
            let (act, reason) = decide(entry, state.as_ref().map(Option::as_deref).map_err(|why| *why));
            all.push(Action { path: path.clone(), act, reason: reason.into(), current: state.unwrap_or(None), new: None });
        }
        Ok(Self { installed, all })
    }

    fn of(&self, act: Act) -> impl Iterator<Item = &Action> {
        self.all.iter().filter(move |one| one.act == act)
    }

    /// The same that the Python gives.
    fn digest(&self) -> String {
        let one = |one: &Action| {
            object([
                ("action", text(word(one.act))),
                ("current", maybe(&one.current)),
                ("path", text(&one.path)),
                ("reason", text(&one.reason)),
            ])
        };
        let actions = Value::List(self.all.iter().map(one).collect());
        let body = dict([("actions", actions), ("framework_version", self.installed.version.clone())]);
        sha256(Value::Dict(body).to_json().as_bytes())
    }

    pub fn lines(&self, root: &Path) -> Vec<String> {
        let mut lines = vec![format!("remove framework {}", str_of(&self.installed.version))];
        for one in &self.all {
            if one.act == Act::Keep && one.reason != plan::OWNED {
                lines.push(format!("  keep     {}  ({})", one.path, one.reason));
            }
        }
        lines.push(summary(self.all.iter().map(|one| word(one.act))));
        lines.push("Project-owned files, files changed locally, and anything outside the inventory stay.".into());
        let clis = rendered::rendered(root);
        if !clis.is_empty() {
            lines.push(format!(
                "note: the generated files of {} stay too, and what they call goes. To take them away, run before this, and look at the \
                 plan again: {}",
                clis.join(", "),
                rendered::orders(root, &["clean --all"])
            ));
        }
        lines.push(format!("plan digest: {}", self.digest()));
        lines
    }

    fn inventory_after(&self, id: &str) -> Value {
        let mut document = members(&self.installed.document);
        if let Some(Value::Dict(files)) = member(&mut document, "files") {
            files.retain(|(name, _)| self.of(Act::Keep).any(|one| one.path == *name));
        }
        put(&mut document, "removed", text(id));
        Value::Dict(document)
    }
}

/// Take away what the plan with this digest lists, or nothing.
pub fn remove(root: &Path, smff: &Path, digest: &str) -> Found<Answer> {
    let _turn = Turn::take(root)?;
    let _still = render::door::lock(root)?;
    let found = Removal::look(root, smff)?;
    if found.digest() != digest {
        return wrong(
            "nothing was removed: the project changed since that plan was made. Run update-remove again without --plan",
        );
    }
    let mut actions: Vec<Action> = found.of(Act::Remove).cloned().collect();
    let removed = actions.len();
    // Or a later install would take for generated what the team puts there.
    if let Ok(current @ Some(_)) = mark(root, RECORD, false)? {
        actions.push(Action { path: RECORD.into(), act: Act::Remove, reason: String::new(), current, new: None });
    }
    let id = format!("remove-{}", &digest[..12]);
    let nothing = Release {
        root: root.into(),
        files: BTreeMap::new(),
        record: Record::of(Value::Dict(Vec::new())),
        catalogue: Catalogue::default(),
    };
    let work = Work {
        from: found.installed.version.clone(),
        to: text(REMOVED),
        release: &nothing,
        actions: actions.iter().collect(),
        conflicts: Vec::new(),
        inventory: found.inventory_after(&id),
        modules: None,
        last: Last::Folders,
        id,
    };
    let journal = work.run(root, &Signals::listen()?)?;
    let kept = found.of(Act::Keep).map(|one| object([("path", text(&one.path)), ("reason", text(&one.reason))]));
    Ok(said_with(
        dict([
            ("backup", text(format!("{BACKUPS}/{}", journal.id))),
            ("kept", Value::List(kept.collect())),
            ("removed", Value::Int(removed as i64)),
        ]),
        Vec::new(),
    ))
}
