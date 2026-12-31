//! `update-apply`: a plan that was read is made again in the turn of the update and, if it is the same, done whole or not at all. First
//! the copies and the journal, then the changes. What fails, or is stopped, is given back at once.
use crate::data::*;
use std::fs;
use std::io::{self, Write};

use base::text::visible;
use render::door::Coming;

use crate::build::made;
use crate::journal::{Journal, Stage};
use crate::modules::Selected;
use crate::plan;
use crate::rendered::RECORD;
use crate::rerender::{Chosen, Render};
use crate::undo::{ENTRIES, How, PROGRAM, undo};
use crate::write::Body;
use crate::{begin, beside, notes};

/// All that is known before an update begins.
pub struct Looked<'a> {
    pub plan: Plan,
    case: Case<'a>,
    pub refusals: Vec<String>,
    pub notes: Vec<String>,
}

/// What a plan has besides the files of the release.
#[derive(Default)]
pub struct Wish {
    pub render: bool,
    pub modules: Option<Vec<String>>,
}

pub fn look<'a>(root: &'a Path, release: &'a Release, smff: &'a Path, wish: &Wish) -> Found<Looked<'a>> {
    let case = Case::read(root, release, smff)?;
    let mut plan = plan::plan(&case, wish.modules.as_deref())?;
    if wish.render {
        let of = |act| plan.of(act).map(|one| one.path.clone()).collect::<BTreeSet<_>>();
        let (added, removed) = (of(Act::Add), of(Act::Remove));
        let catalogue = added.contains(CATALOGUE).then(|| release.catalogue.clone());
        plan.render = Some(Chosen::look(root, &Coming { catalogue, added, removed })?);
    }
    let (refusals, notes) = (begin::refusals(&case, &plan)?, notes::notes(&case, &plan)?);
    Ok(Looked { plan, case, refusals, notes })
}

/// The turn of a file: the program, what runs the commands, the rest, the inventory that it is looked at with, the catalogue, and what goes.
fn turn(path: &str, goes: bool) -> u8 {
    match path {
        _ if path.starts_with(PROGRAM) => 0,
        _ if ENTRIES.contains(&path) => 1,
        INVENTORY => 3,
        _ if goes => 5,
        CATALOGUE => 4,
        _ => 2,
    }
}

/// The inventory of the project after a plan. What stays as it was keeps its line: never the digest of what it did not take.
fn inventory_after(case: &Case, plan: &Plan) -> Value {
    let Case { release, installed, .. } = case;
    let line = |document: &Value, name: &str| document.get("files").and_then(|files| files.get(name)).cloned();
    let mut files = Vec::new();
    for one in &plan.actions {
        let entry = match one.act {
            Act::Add | Act::Replace | Act::Current if one.path != MANIFEST => line(&release.record.document, &one.path),
            Act::Keep | Act::Replace | Act::Conflict => line(&installed.document, &one.path),
            _ => None,
        };
        files.extend(entry.map(|entry| (one.path.clone(), entry)));
    }
    let mut document = members(&release.record.document);
    put(&mut document, "files", Value::Dict(files));
    for (name, all) in [("conflicts", true), ("unshipped", false)] {
        let mut paths = plan.of(Act::Conflict).filter(|one| all || one.new.is_none()).map(|one| &one.path).peekable();
        if paths.peek().is_some() {
            put(&mut document, name, list(paths));
        }
    }
    Value::Dict(document)
}

/// The folders that these files need and are not there: undoing takes them away if nothing else is in them.
pub fn missing_folders<'a>(root: &Path, names: impl Iterator<Item = &'a str>) -> Found<Vec<String>> {
    let mut found = BTreeSet::new();
    for name in names {
        for (end, _) in name.match_indices('/') {
            if there(root, &name[..end])?.is_none() {
                found.insert(name[..end].to_string());
            }
        }
    }
    Ok(found.into_iter().collect())
}

/// A name for its folder. One of the same name without a journal is of an update that changed nothing.
fn free_name(root: &Path, wanted: &str) -> Found<String> {
    let (mut name, mut number) = (wanted.to_string(), 1);
    loop {
        let place = root.join(BACKUPS).join(path(&name));
        let Some(found) = look::entry(&place)? else { return Ok(name) };
        if found.is_dir() && look::entry(&place.join("journal.json"))?.is_none() {
            fs::remove_dir_all(&place).map_err(|error| os_error(&error, &place))?;
            return Ok(name);
        }
        number += 1;
        name = format!("{wanted}-{number}");
    }
}

/// The changes of an update, with the files that they write and the inventory that they leave.
pub struct Work<'a> {
    pub id: String,
    pub from: Value,
    pub to: Value,
    pub release: &'a Release,
    pub actions: Vec<&'a Action>,
    pub conflicts: Vec<&'a Action>,
    pub inventory: Value,
    pub modules: Option<&'a Selected>,
    pub last: Last<'a>,
}

/// What is done after its files, before it is whole.
pub enum Last<'a> {
    Nothing,
    Render(Render<'a>),
    /// Take away the folders that it left empty.
    Folders,
}

impl Work<'_> {
    fn journal(&self, root: &Path, id: String, order: i64) -> Found<Journal> {
        let made = self.actions.iter().filter(|one| one.current.is_none()).map(|one| one.path.as_str());
        let change = |one: &&Action| {
            object([
                ("path", text(&one.path)),
                ("action", text(one.act.word())),
                ("before", maybe(&one.current)),
                ("after", maybe(&one.new)),
            ])
        };
        let conflict = |one: &&Action| object([("path", text(&one.path)), ("reason", text(&one.reason))]);
        let mut document = dict([
            ("id", text(&id)),
            ("from", self.from.clone()),
            ("to", self.to.clone()),
            ("state", text("started")),
            ("order", Value::Int(order)),
            ("folders", list(missing_folders(root, made)?)),
            ("actions", Value::List(self.actions.iter().map(change).collect())),
            ("conflicts", Value::List(self.conflicts.iter().map(conflict).collect())),
        ]);
        document.extend(self.modules.map(|change| ("modules".into(), change.json())));
        Journal::of(&id, document).map_err(Trouble::Other)
    }

    /// Everything that undoing needs, and its journal the last: until then nothing of the project has changed.
    fn prepare(&self, root: &Path, journal: &mut Journal, signals: &Signals) -> Found<()> {
        let place = journal.place();
        // The copies may have what Git must not see.
        let ignore = made("*\n");
        write::put(root, &format!("{place}/.gitignore"), &Body::File(&ignore), || Ok(()))?;
        let Some(before) = piece(root, INVENTORY)? else { return refuse!("{INVENTORY} is gone") };
        write::put(root, &format!("{place}/installed.json"), &Body::File(&before), || Ok(()))?;
        for one in &self.actions {
            signals.proceed()?;
            if let Some(current) = &one.current {
                write::copy(root, &one.path, &format!("{place}/before/{}", one.path), current, || Ok(()))
                    .or_else(|error| refuse!("{} changed after planning, or cannot be copied: {error}", one.path))?;
            }
        }
        if let Some(change) = self.modules.filter(|_| self.actions.iter().any(|one| one.path == MANIFEST)) {
            write::put(root, &format!("{place}/after/{MANIFEST}"), &Body::File(&change.manifest), || Ok(()))?;
        }
        for one in &self.conflicts {
            if let Some(incoming) = self.release.files.get(&one.path).filter(|_| one.new.is_some()) {
                write::put(root, &format!("{place}/incoming/{}", one.path), &Body::File(incoming), || Ok(()))?;
            }
        }
        signals.proceed()?;
        journal.become_stage(root, Stage::Started)
    }

    fn change(&self, root: &Path, one: &Action, place: &str) -> Found<()> {
        let sure = || {
            if mark(root, &one.path, false)? == Ok(one.current.clone()) {
                Ok(())
            } else {
                refuse!("{} changed after planning", one.path)
            }
        };
        sure()?;
        let Some(new) = &one.new else { return write::remove(root, &one.path) };
        if let Some(theirs) = beside::of(&one.path) {
            return write::copy(root, &format!("{place}/before/{theirs}"), &one.path, new, sure);
        }
        let made = self.modules.filter(|_| one.path == MANIFEST).map(|change| &change.manifest);
        match made.or_else(|| self.release.files.get(&one.path)) {
            Some(piece) if sha256(&piece.bytes) == *new => write::put(root, &one.path, &Body::File(piece), sure),
            _ => refuse!("{} of the release is not what it lists", one.path),
        }
    }

    fn go(&self, root: &Path, journal: &mut Journal, signals: &Signals) -> Found<()> {
        let mut order: Vec<(u8, Option<&Action>)> =
            self.actions.iter().map(|one| (turn(&one.path, one.new.is_none()), Some(*one))).collect();
        order.push((turn(INVENTORY, false), None));
        order.sort_by_key(|(turn, _)| *turn);
        for (_, one) in order {
            signals.proceed()?;
            match one {
                Some(one) => self.change(root, one, &journal.place())?,
                None => write::json(root, INVENTORY, self.inventory.clone())?,
            }
        }
        match &self.last {
            Last::Nothing => {}
            Last::Render(render) => render.run(root, journal, signals)?,
            Last::Folders => {
                self.actions.iter().filter(|one| one.new.is_none()).try_for_each(|one| write::empty_parents(root, &one.path))?;
            }
        }
        signals.proceed()?;
        let record = mark(root, RECORD, true)?.unwrap_or(None);
        put(&mut journal.document, "record", maybe(&record));
        journal.become_stage(root, Stage::Complete)
    }

    /// Do it. After a failure the project is as it was, or it is said what is not. The turn is of who calls.
    pub fn run(&self, root: &Path, signals: &Signals) -> Found<Journal> {
        let others = journal::journals(root)?;
        let order = others.iter().filter_map(|one| one.order).max().unwrap_or(0).max(0).saturating_add(1);
        let mut journal = self.journal(root, free_name(root, &self.id)?, order)?;
        if let Err(error) = self.prepare(root, &mut journal, signals) {
            // Its journal first: a folder without one is of an update that changed nothing.
            let place = root.join(path(&journal.place()));
            let _ = fs::remove_file(place.join("journal.json"));
            let _ = fs::remove_dir_all(&place);
            return Err(with(error, "nothing was applied"));
        }
        match self.go(root, &mut journal, signals) {
            Ok(()) => Ok(journal),
            Err(error) => Err(with(error, &give_back(root, journal))),
        }
    }
}

/// What stopped it, with what was done of it. For a signal it is said here, as nobody writes it later.
fn with(error: Trouble, said: &str) -> Trouble {
    if let Trouble::Stopped(_) = error {
        let _ = writeln!(io::stderr(), "{}", visible(&format!("stopped: {said}"), true));
        return error;
    }
    Trouble::Other(format!("{error}; {said}"))
}

/// Undo at once an update that failed, and say how that went.
fn give_back(root: &Path, journal: Journal) -> String {
    let place = journal.place();
    let mut journals = [journal];
    match undo(root, &mut journals, How { leave: true, ..How::default() }) {
        Err(error) => {
            format!("and what had changed could not be given back: {error}. The copies are in {place}: run update-restore")
        }
        Ok(undone) if undone.left.is_empty() => "nothing was applied: the project is as it was".into(),
        Ok(undone) => format!(
            "nothing was applied: the project is as it was, but for what somebody edited meanwhile: {}. Its text of before is in {}",
            undone.left.join(", "),
            journals[0].place()
        ),
    }
}

pub fn apply(root: &Path, release: &Release, smff: &Path, digest: &str, wish: &Wish) -> Found<Answer> {
    let _turn = Turn::take(root)?;
    // Nobody renders with files of two versions, nor what this renders.
    let lock = render::door::lock(root)?;
    let looked = look(root, release, smff, wish)?;
    let plan = &looked.plan;
    if plan.digest() != digest {
        return Ok(Answer::Changed(
            "nothing was applied: the project or the release changed since that plan was made. Run update-plan again, with --render and \
             --modules if update-apply has them"
                .into(),
        ));
    }
    if !looked.refusals.is_empty() {
        return refuse!("nothing was applied: {}", looked.refusals.join("\n"));
    }
    let work = Work {
        id: format!("{}-{}", str_of(&plan.to), &digest[..12]),
        from: plan.from.clone(),
        to: plan.to.clone(),
        release,
        actions: plan.actions.iter().filter(|one| one.act.writes()).collect(),
        conflicts: plan.of(Act::Conflict).collect(),
        inventory: inventory_after(&looked.case, plan),
        modules: plan.modules.as_ref(),
        last: plan.render.as_ref().map_or(Last::Nothing, |chosen| Last::Render(Render { chosen, lock: &lock })),
    };
    let journal = work.run(root, &Signals::listen()?)?;
    let id = &journal.id;
    let mut said = dict([
        ("applied", text(id)),
        ("backup", text(format!("{BACKUPS}/{id}"))),
        ("changed", Value::Int(work.actions.len() as i64)),
        ("conflicts", list(work.conflicts.iter().map(|one| &one.path))),
    ]);
    said.extend(plan.modules.as_ref().map(|change| ("modules".into(), change.json())));
    said.extend(plan.render.iter().flat_map(|chosen| chosen.said(root, &journal)));
    Ok(said_with(said, looked.notes))
}
