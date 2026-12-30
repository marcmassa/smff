//! `update-restore`, and what gives back an update that failed. All is looked at before the first change, so what somebody edited stops
//! it with nothing changed. From then on each journal says `started`, and running it again goes on where it was.

use crate::data::*;

use crate::beside;
use crate::journal::{Change, Journal, Stage};
use crate::release;
use crate::rendered::{self, RECORD};
use crate::write::Body;

/// They run the commands and the gates of a project. They change first and come back last, so that while an update is not whole what answers looks at
/// its journal. The program that they need is there before them and goes after them.
pub const ENTRIES: [&str; 3] = [".agents/bootstrap.sh", "check.sh", ".githooks/pre-commit"];
pub const PROGRAM: &str = ".agents/program/";
/// The first turn after the inventory.
const LAST: u8 = 4;
/// An accept is undone with the update before it.
const ACCEPT: &str = "accept-";

#[derive(Clone, Copy, Default)]
pub struct How {
    /// Replace what somebody edited, with a copy of it.
    pub overwrite: bool,
    /// Leave what somebody edited, and undo the rest.
    pub leave: bool,
    /// Leave what was given to the project since.
    pub keep_owners: bool,
}

pub struct Undone {
    pub count: usize,
    /// What somebody edited, and stays.
    pub left: Vec<String>,
    /// Copies of what somebody edited, and was replaced.
    pub copies: Vec<String>,
}

/// A path that these updates changed: how it was before the oldest and after the newest.
struct Wanted {
    before: Option<String>,
    after: Option<String>,
    copies: String,
    made: bool,
}

struct Step<'a> {
    path: &'a str,
    now: Option<String>,
    wanted: &'a Wanted,
    /// Somebody edited it, or no record says that nobody did: a copy stays.
    kept: bool,
}

/// From the newest journal to the oldest.
fn wanted(journals: &[Journal]) -> BTreeMap<String, Wanted> {
    let mut found: BTreeMap<String, Wanted> = BTreeMap::new();
    for journal in journals {
        for (folder, changes) in [("generated", &journal.generated), ("before", &journal.actions)] {
            for Change { path, before, after } in changes {
                let one = found.entry(path.clone()).or_insert_with(|| Wanted {
                    before: None,
                    after: after.clone(),
                    copies: String::new(),
                    made: false,
                });
                one.before = before.clone();
                one.copies = format!("{}/{folder}/{path}", journal.place());
                one.made |= folder == "generated";
            }
        }
    }
    found
}

/// The turn of a file: what had left, the catalogue, the rest, the record that says what a render wrote and, after the
/// inventory, what runs the commands and their program.
fn turn(path: &str, wanted: &Wanted) -> u8 {
    match path {
        _ if ENTRIES.contains(&path) => LAST,
        _ if path.starts_with(PROGRAM) => LAST + 1,
        RECORD => 3,
        _ if wanted.after.is_none() => 0,
        CATALOGUE => 1,
        _ => 2,
    }
}

fn is_seed(entry: &Value) -> bool {
    entry.get("ownership").and_then(Value::text) == Some("seed")
}

fn files(document: &Value) -> &[(String, Value)] {
    document.get("files").and_then(Value::dict).unwrap_or_default()
}

type Document = Option<(Piece, Value)>;

/// A file with what it says, or why it cannot be used.
fn document(root: &Path, name: &str) -> Found<Result<Document, &'static str>> {
    if let State::Blocked(why) = state(root, name)? {
        return Ok(Err(why));
    }
    let Some(found) = piece(root, name)? else { return Ok(Ok(None)) };
    Ok(parsed(&found.bytes).map(|said| Some((found, said))).ok_or("it is not JSON"))
}

/// The inventory of before, as it was, with its document.
fn inventory_of_before(root: &Path, place: &str) -> Found<(Piece, Value)> {
    let refused = |why: &str| refuse!("nothing was restored: the inventory of before in {place} cannot be used ({why})");
    let (found, document) = match document(root, &format!("{place}/installed.json"))? {
        Ok(Some(found)) => found,
        Ok(None) => return refused("it is not there"),
        Err(why) => return refused(why),
    };
    let known = |(_, entry): &(String, Value)| matches!(entry.get("ownership").and_then(Value::text), Some("framework" | "seed"));
    match document.get("files").and_then(Value::dict) {
        Some(files) if files.iter().all(known) => Ok((found, document)),
        Some(_) => refused("an owner that no inventory has"),
        None => refused("it has no files"),
    }
}

/// The inventory that the project has now; its version does not matter, as this one may be older.
fn inventory_now(root: &Path) -> Found<Value> {
    match document(root, INVENTORY)? {
        Ok(found) => Ok(found.map_or(Value::Dict(Vec::new()), |(_, document)| document)),
        Err(why) => refuse!(
            "nothing was restored: {INVENTORY} cannot be used ({why}), so nobody knows what update-keep gave to the project"
        ),
    }
}

/// The inventory of before, with the files that the person has given to the project since.
fn with_owners(root: &Path, before: Value, wanted: &BTreeMap<String, Wanted>) -> Found<Value> {
    let Value::Dict(mut document) = before else { return Ok(before) };
    let mut all = files(&Value::Dict(document.clone())).to_vec();
    for (path, entry) in files(&inventory_now(root)?).iter().filter(|(_, entry)| is_seed(entry)) {
        let stays = match wanted.get(path) {
            Some(wanted) => wanted.before.is_some(),
            None => state(root, path)? != State::Absent,
        };
        let had = all.iter().find(|(name, _)| name == path).map(|(_, entry)| entry.clone());
        if had.is_none() && !stays {
            continue;
        }
        let Value::Dict(mut entry) = had.unwrap_or_else(|| entry.clone()) else { continue };
        put(&mut entry, "ownership", text("seed"));
        put(&mut all, path, Value::Dict(entry));
        if let Some(Value::List(conflicts)) = member(&mut document, "conflicts") {
            conflicts.retain(|one| one.text() != Some(path));
        }
    }
    put(&mut document, "files", Value::Dict(all));
    Ok(Value::Dict(document))
}

/// Where the copy of an edit goes: a place where no other text is.
fn copy_of_edit(root: &Path, place: &str, path: &str, now: &str) -> Found<String> {
    let mut number = 1;
    loop {
        let name = if number == 1 { format!("{place}/edited/{path}") } else { format!("{place}/edited/{path}.{number}") };
        match mark(root, &name, true)? {
            Ok(None) => return Ok(name),
            Ok(Some(there)) if there == now => return Ok(name),
            Ok(Some(_)) => number += 1,
            Err(why) => return refuse!("nothing was restored: {name} cannot be written ({why})"),
        }
    }
}

/// Undo these updates, from the newest to the oldest. A file that somebody edited, or something in its place, stops it before any change.
pub fn undo(root: &Path, journals: &mut [Journal], how: How) -> Found<Undone> {
    let mut render_cut = Vec::new();
    for journal in journals.iter_mut() {
        if let Some(snapshot) = &journal.snapshot {
            journal.generated = rendered::cut(root, snapshot, &journal.clis)?;
            render_cut.extend(snapshot.clone());
        }
    }
    let wanted = wanted(journals);
    let record: BTreeMap<String, String> = rendered::record(root).into_values().flatten().collect();
    let Some(oldest) = journals.last_mut() else { return wrong("no update to restore") };
    oldest.keep_owners |= how.keep_owners;
    let (place, keep_owners) = (oldest.place(), oldest.keep_owners);
    let mut paths: Vec<(&String, &Wanted)> = wanted.iter().collect();
    paths.sort_by_key(|(path, wanted)| turn(path, wanted));

    let (mut steps, mut edited, mut stays, mut in_the_way, mut lost) =
        (Vec::new(), Vec::new(), Vec::new(), Vec::new(), Vec::new());
    for (path, wanted) in paths {
        let now = match mark(root, path, wanted.made)? {
            Ok(now) if now == wanted.before => continue, // it never changed, or it is back
            // The person's own file, beside that of SMFF: it goes only as the update left it.
            found if beside::of(path).is_some() && found != Ok(wanted.after.clone()) => {
                stays.push(path.clone());
                continue;
            }
            Ok(now) => now,
            Err(why) => {
                in_the_way.push(format!("{path} ({why})"));
                edited.push(path.clone());
                continue;
            }
        };
        let rendered = wanted.made && (path == RECORD || now.is_some() && now.as_ref() == record.get(path));
        let ours = now == wanted.after || rendered;
        if !ours {
            edited.push(path.clone());
        }
        if ours || how.overwrite {
            let kept = !ours || wanted.made && !record.contains_key(path);
            if let Some(now) = now.as_ref().filter(|_| kept) {
                copy_of_edit(root, &place, path, now)?;
            }
            if wanted.before.is_some() && mark(root, &wanted.copies, true)? != Ok(wanted.before.clone()) {
                lost.push(path.as_str());
            }
            steps.push(Step { path, now, wanted, kept });
        }
    }
    if !in_the_way.is_empty() && !how.leave {
        return refuse!(
            "nothing was restored: {} is in the way. Move it to another place and run update-restore again",
            in_the_way.join(", ")
        );
    }
    if !edited.is_empty() && !how.overwrite && !how.leave {
        return refuse!(
            "nothing was restored: edited after the update, and restoring would replace it: {}. To go on, with a copy of each one in \
             {place}, run it again with --overwrite-edits",
            edited.join(", ")
        );
    }
    if !lost.is_empty() {
        return refuse!("nothing was restored: the copy of {} is not there or has changed", lost.join(", "));
    }
    let (as_it_was, document) = inventory_of_before(root, &place)?;
    let merged = if keep_owners { Some(with_owners(root, document, &wanted)?) } else { None };

    let back = || -> Found<Vec<String>> {
        rendered::clean_cut(root, &render_cut)?;
        // The oldest first: if it is cut here, running it again takes them all.
        journals.iter_mut().rev().try_for_each(|journal| journal.undoing(root))?;
        let mut copies = Vec::new();
        let (entries, rest): (Vec<_>, Vec<_>) = steps.iter().partition(|step| turn(step.path, step.wanted) >= LAST);
        for step in rest {
            copies.extend(step.back(root, &place)?);
        }
        match merged {
            Some(document) => write::json(root, INVENTORY, document)?,
            None => write::put(root, INVENTORY, &Body::File(&as_it_was), || Ok(()))?,
        }
        for step in entries {
            copies.extend(step.back(root, &place)?);
        }
        wanted.keys().for_each(|path| write::clean(root, path));
        let mut folders: Vec<&String> = journals.iter().flat_map(|journal| &journal.folders).collect();
        folders.sort();
        folders.iter().rev().for_each(|folder| write::remove_folder(root, folder));
        for journal in journals.iter_mut() {
            journal.become_stage(root, Stage::Restored)?;
            journal.put_away(root)?;
        }
        Ok(copies)
    };
    let copies = back()
        .map_err(|error| Trouble::Other(format!("{error}. Some files may be back and others not: run update-restore again")))?;
    let left = if how.overwrite { stays } else { [edited, stays].concat() };
    // Their folder has its other name by now.
    let put_away = journals.last().map(Journal::place).unwrap_or_default();
    let copies = copies.iter().map(|copy| copy.replacen(&place, &put_away, 1)).collect();
    Ok(Undone { count: steps.len(), left, copies })
}

impl Step<'_> {
    /// Gives where the copy of an edit is.
    fn back(&self, root: &Path, place: &str) -> Found<Option<String>> {
        let Self { path, now, wanted, kept } = self;
        let sure = || match mark(root, path, wanted.made)? {
            Ok(there) if there == *now => Ok(()),
            _ => refuse!("{path} changed while it was being restored"),
        };
        sure()?;
        let mut copy = None;
        if let Some(now) = now.as_ref().filter(|_| *kept) {
            let name = copy_of_edit(root, place, path, now)?;
            write::copy(root, path, &name, now, || Ok(()))?;
            copy = Some(name);
        }
        match (&wanted.before, now) {
            (Some(before), _) => write::copy(root, &wanted.copies, path, before, sure)?,
            (None, Some(_)) => {
                sure()?;
                write::remove(root, path)?;
            }
            (None, None) => {}
        }
        Ok(copy)
    }
}

fn restored(id: &str, count: usize, accepted: &[String], notes: Vec<String>) -> Answer {
    let mut said = dict([("files", Value::Int(count as i64)), ("restored", text(id))]);
    if !accepted.is_empty() {
        put(&mut said, "accepted", list(accepted));
    }
    said_with(said, notes)
}

/// The end of one that was cut when all was back and only its folder had still its name: running it again must not undo an older one.
fn was_whole(root: &Path, found: &mut [Journal], id: Option<&str>) -> Found<Option<Answer>> {
    let first = found.iter().rposition(|one| one.stage != Stage::Restored).map_or(0, |place| place + 1);
    let ended = &mut found[first..];
    if ended.is_empty() || id.is_some_and(|id| ended.iter().all(|one| one.id != id)) {
        return Ok(None);
    }
    let names: Vec<String> = ended.iter().map(|one| one.id.clone()).collect();
    ended.iter_mut().try_for_each(|one| one.put_away(root))?;
    Ok(Some(restored(&names[0], 0, &names[1..], vec!["it was undone already, and only this was left to say".into()])))
}

/// What the person gave to the project after these updates, and is lost with the inventory of before.
fn given(root: &Path, before: &Value) -> Vec<String> {
    let Ok(now) = inventory_now(root) else { return Vec::new() };
    let had = |path: &str| files(before).iter().any(|(name, entry)| name == path && is_seed(entry));
    files(&now).iter().filter(|(path, entry)| is_seed(entry) && !had(path)).map(|(path, _)| path.clone()).collect()
}

/// Undo the newest update, or one with what was accepted after it: nothing, if the last of that is not the one that was shown.
pub fn restore(root: &Path, overwrite: bool, id: Option<&str>, through: Option<&str>) -> Found<Answer> {
    if state(root, BACKUPS)? == State::Absent {
        return wrong("no update to restore");
    }
    let _turn = Turn::take(root)?;
    // A render that runs ends first, and none begins with half of the files.
    let _still = render::door::lock(root)?;
    let mut found = journal::journals(root)?;
    if !found.iter().any(|one| one.stage == Stage::Started)
        && let Some(said) = was_whole(root, &mut found, id)?
    {
        return Ok(said);
    }
    let (mut found, mut ended): (Vec<_>, Vec<_>) = found.into_iter().partition(|one| one.stage != Stage::Restored);
    let Some(last) = found.last() else { return wrong("no update to restore") };
    if through.is_some_and(|id| id != last.id) {
        return Ok(Answer::Changed(format!(
            "nothing was restored: {} was done after what was shown. Look again at what would be undone",
            last.id
        )));
    }
    let first = match id {
        Some(id) => found.iter().position(|one| one.id == id).map_or_else(|| refuse!("no update {id} to restore"), Ok)?,
        // The one that was cut, or else the newest.
        None => found.iter().position(|one| one.stage == Stage::Started).unwrap_or(found.len() - 1),
    };
    if let Some(later) = found[first + 1..].iter().rfind(|one| !one.id.starts_with(ACCEPT)) {
        return refuse!("nothing was restored: update {} is later than {}: restore it first", later.id, found[first].id);
    }
    let after = found[..first].iter().filter_map(|one| one.order).max().unwrap_or(0).max(0);
    let mut chosen = found.split_off(first);
    // An old one has only its date, which changes from here on.
    for (number, journal) in (1..).zip(&mut chosen) {
        journal.order = Some(after.saturating_add(number));
    }
    let names: Vec<String> = chosen.iter().map(|one| one.id.clone()).collect();
    let newest = &chosen[chosen.len() - 1];
    let since = newest.stage == Stage::Complete && newest.record != Some(mark(root, RECORD, true)?.unwrap_or(None));
    let keep_owners = id.is_some() || chosen[0].keep_owners;
    let given = if keep_owners { Vec::new() } else { given(root, &inventory_of_before(root, &chosen[0].place())?.1) };

    // What was begun is ended, also if somebody stops it: it is the shortest way to a project that works.
    let signals = Signals::listen()?;
    signals.proceed()?;
    chosen.reverse();
    let undone = undo(root, &mut chosen, How { overwrite, leave: false, keep_owners })?;
    // One that was undone before a cut has still its name.
    ended.iter_mut().for_each(|one| drop(one.put_away(root)));

    let mut notes = Vec::new();
    if !undone.copies.is_empty() {
        notes.push(format!(
            "what somebody edited after the update, or may have edited, was replaced. The copies: {}",
            undone.copies.join(", ")
        ));
    }
    if !undone.left.is_empty() {
        notes.push(format!("these stay, because somebody changed what the update had left there: {}", undone.left.join(", ")));
    }
    let given: Vec<&str> =
        given.iter().map(String::as_str).filter(|path| there(root, path).is_ok_and(|one| one.is_some())).collect();
    if !given.is_empty() {
        let order = order("update-keep", root, &given);
        notes.push(format!(
            "what update-keep gave to the project after this update is no longer noted. To keep it, run in the SMFF checkout: {order}"
        ));
    }
    if since {
        let changes = chosen.iter().flat_map(|one| {
            // A file that a render changed counts as one that it reads.
            let made = one.generated.iter().map(|change| (".agents/adapters/", change));
            one.actions.iter().map(|change| (change.path.as_str(), change)).chain(made)
        });
        let changes = changes.map(|(path, change)| (path, change.before.is_none() != change.after.is_none()));
        // It is undone, whatever the project has now.
        let catalogue = release::catalogue(root).unwrap_or_default();
        notes.extend(rendered::stale(root, &catalogue, changes, "Run"));
    }
    Ok(restored(&names[0], undone.count, &names[1..], notes))
}
