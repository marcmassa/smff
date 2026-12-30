//! Whose an approval is: what the orders of a repository left approved or begun, until the person approves it.
//!
//! An order that may write can also approve. So before its CLI there is, what every feature had is noted (`begin`), also in the copies
//! inside its folder. At its end what is new goes to `left` of the ledger. If that look cannot be made the note stays, also without the
//! record of the order, and each later look compares with it. `person` has the approvals that a person is known to have given.

use std::path::{Path, PathBuf};

use base::error::{Found, Trouble, wrong};
use base::files::MANIFEST;
use base::json::{Value, parse_bytes};
use base::text::{from_os, path};
use flow::rules::find_feature;
use kernel::candidate::optional_blob_at;
use kernel::events::{Fields, Kind, Listener};
use kernel::{git_state, look};

use crate::changed::head;
use crate::copies::{inside, resolved, within};
use crate::ledger::{self, Item, Ledger, Marks, State, States, digest, distinct};
use crate::place::{Id, LARGEST, Orders};
use crate::record::{dict, of, or_null, word};
use crate::{complain, in_order, not};

const LIST: &str = "feature_list.json";

/// As in the record of the order. Of what was moved: `id`, `status`, `folder` and `approval`, the mark of the one that is new; null when
/// it was only begun.
#[derive(Clone, Default)]
pub struct Ended {
    pub added: Vec<Value>,
    pub moved: Vec<Value>,
}

/// Why a feature of a folder waits for the person.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Left {
    /// An order that makes a new feature works in this folder now.
    Order,
    /// An order left it approved or begun, and the person has not approved it since.
    Moved,
}

/// An object of a file of the project, through a link as the panel reads it; None when it is missing.
pub(crate) fn here(root: &Path, name: &str) -> Found<Option<Value>> {
    let place = root.join(path(name));
    match look::read(&place, LARGEST)? {
        Some(bytes) => parsed(&place, &bytes).map(Some),
        None if look::entry(&place)?.is_some() => not(place, "leads nowhere"),
        None => Ok(None),
    }
}

fn parsed(place: &Path, bytes: &[u8]) -> Found<Value> {
    parse_bytes(bytes).filter(|said| said.dict().is_some()).map_or_else(|| not(place, "is not an object of JSON"), Ok)
}

/// The same of the last commit of a folder.
fn saved(root: &Path, name: &str) -> Found<Option<Value>> {
    optional_blob_at(root, "HEAD", name, name)?.map(|bytes| parsed(&root.join(path(name)), &bytes)).transpose()
}

/// `here` or `saved`.
pub(crate) type Read = fn(&Path, &str) -> Found<Option<Value>>;

/// What a feature has now, and whether the record of its work could be read.
fn now(root: &Path, entry: &Value, from: Read) -> (State, Found<()>) {
    let mark = |approval: Option<&Value>| approval.filter(|said| said.is_true()).map(digest);
    let name = of(entry, "name").text();
    let work = name.map_or(Ok(None), |name| from(root, &format!("progress/work/{name}.json")));
    let (work, read) = match work {
        Ok(work) => (mark(work.as_ref().and_then(|work| work.get("approval"))), Ok(())),
        Err(error) => (None, Err(error)),
    };
    let state = State {
        status: of(entry, "status").text().map(str::to_owned),
        list: mark(entry.get("spec_approval")),
        work,
        needs: entry.get("sdd") != Some(&Value::Bool(false)),
    };
    (state, read)
}

/// The mark of the approval that counts: with a policy of a team, that of the record of the work.
fn valid(root: &Path, now: &State) -> Found<Option<String>> {
    let work = here(root, MANIFEST)?.map_or(now.list.is_none(), |said| of(&said, "team_policy").is_true());
    Ok(if work { &now.work } else { &now.list }.clone())
}

/// What the features of a folder have; and why it is not known whole, when the record of a work cannot be read.
pub(crate) fn seen(root: &Path, from: Read) -> Found<Option<(States, Found<()>)>> {
    let list = root.join(LIST);
    let Some(said) = from(root, LIST)? else { return Ok(None) };
    let Some(features) = of(&said, "features").list() else {
        return not(list, "has no list of features");
    };
    let (mut found, mut whole) = (States::new(), Ok(()));
    for entry in features {
        let Some(id) = of(entry, "id").text() else {
            return not(list, "has a feature without a name");
        };
        let (state, read) = now(root, entry, from);
        whole = whole.and(read);
        if found.insert(id.into(), state).is_some() {
            return not(list, "has a feature twice");
        }
    }
    Ok(Some((found, whole)))
}

/// What an order in a folder can write: each copy, and what its features have. For what cannot be known, why.
struct Looks(Vec<Look>);

struct Look {
    folder: String,
    states: Found<States>,
    /// The folder is there without a list. If it had one, this is not a list where nothing happened: it can come back.
    bare: bool,
}

impl Look {
    fn hides(&self, was: &Option<States>) -> bool {
        self.bare && was.as_ref().is_none_or(|was| !was.is_empty())
    }
}

impl Looks {
    fn new(root: &Path) -> Found<Self> {
        let look = |place: PathBuf| {
            let folder = from_os(place.as_os_str());
            match seen(&place, here) {
                Ok(None) => Look { folder, states: Ok(States::new()), bare: place.exists() },
                Ok(Some((states, Ok(())))) => Look { folder, states: Ok(states), bare: false },
                Ok(Some((_, Err(error)))) | Err(error) => Look { folder, states: Err(error), bare: false },
            }
        };
        Ok(Self(within(root)?.into_iter().map(look).collect()))
    }

    fn states(&self, folder: &str) -> Option<&Found<States>> {
        self.0.iter().find(|look| look.folder == folder).map(|look| &look.states)
    }
}

/// What a look before an order can say of a folder whose works cannot be read whole: what it saw, without them.
fn before(folder: &str, states: &Found<States>) -> Option<States> {
    states.clone().ok().or_else(|| Some(seen(&path(folder), here).ok()??.0))
}

/// Notes what there is before an order that may write, which has the turn of the folder. With an error it must not begin.
pub fn begin(orders: &Orders, id: &Id, root: &Path, new: bool) -> Found<()> {
    let looks = Looks::new(root)?;
    ledger::change(orders, |ledger| {
        // No other order works here: what one that was cut left is settled now.
        let others: Vec<String> = ledger.open.keys().cloned().collect();
        for look in &looks.0 {
            let Ok(states) = &look.states else { continue };
            let noted = |other: &&String| ledger.open[*other].folders.get(&look.folder).is_some_and(|was| !look.hides(was));
            for other in others.iter().filter(noted).collect::<Vec<_>>() {
                close(ledger, other, &look.folder, states, None);
            }
        }
        let folders = looks.0.iter().map(|look| (look.folder.clone(), before(&look.folder, &look.states))).collect();
        ledger.open.insert(id.as_str().into(), Item { new, folders });
        Ok(())
    })
}

pub fn forget(orders: &Orders, id: &Id) -> Found<()> {
    ledger::change(orders, |ledger| {
        ledger.open.remove(id.as_str());
        Ok(())
    })
}

/// What an order that ended added and moved, also in the last commit if it is not `commit`, that of before. With an error it is not
/// known: its note stays, and the record says null.
pub fn end(orders: &Orders, id: &Id, root: &Path, commit: Option<&str>) -> Found<Ended> {
    let new = root.is_dir() && head(root)?.as_deref() != commit;
    let last = if new { seen(root, saved)? } else { None };
    let name = from_os(resolved(root).as_os_str());
    ledger::change(orders, |ledger| {
        let Some(item) = ledger.open.get(id.as_str()) else { return wrong(format!("{id} has no note of before")) };
        let (was, looks) = (item.folders.clone(), Looks::new(root)?);
        let Some(base) = was.get(&name) else { return wrong(format!("{id} has no note of {name}")) };
        for look in &looks.0 {
            let had = was.get(&look.folder);
            match &look.states {
                // A copy whose list could not be read before either stays noted.
                Err(error) if look.folder == name || had != Some(&None) => return Err(error.clone()),
                Ok(_) if had.is_some_and(|had| look.hides(had)) => {
                    return wrong(format!("the list of {} is not there any more", look.folder));
                }
                _ => (),
            }
        }
        let mut ended = Ended::default();
        // A copy that is not there has nothing, and one that the order made is compared with what its folder had.
        let gone = was.keys().filter(|folder| looks.states(folder).is_none()).cloned();
        let folders: Vec<String> = looks.0.iter().map(|look| look.folder.clone()).chain(gone).collect();
        for folder in folders {
            let states = match looks.states(&folder) {
                Some(Ok(states)) => states.clone(),
                Some(Err(_)) => continue,
                None => States::new(),
            };
            let (added, moved) = close(ledger, id.as_str(), &folder, &states, base.as_ref());
            if folder == name {
                ended.added = added;
            }
            ended.moved.extend(moved);
        }
        if let Some((states, whole)) = last {
            whole.unwrap_or_else(complain);
            for one in close(ledger, id.as_str(), &name, &states, base.as_ref()).1 {
                if !ended.moved.iter().any(|told| ["id", "approval"].iter().all(|name| told.get(name) == one.get(name))) {
                    ended.moved.push(one);
                }
            }
        }
        Ok(ended)
    })
}

/// Takes what an order left in a folder out of its note. `base`: what a copy without a note is compared with.
fn close(ledger: &mut Ledger, order: &str, folder: &str, now: &States, base: Option<&States>) -> (Vec<Value>, Vec<Value>) {
    let (mut added, mut moved) = (Vec::new(), Vec::new());
    let Some(item) = ledger.open.get_mut(order) else { return (added, moved) };
    let was = item.folders.remove(folder).unwrap_or_else(|| base.cloned());
    let new = item.new;
    for (id, state) in now {
        let had = was.as_ref().and_then(|was| was.get(id));
        let (marks, begun) = state.news(had, new, ledger.person.get(id));
        let mut left: Marks = marks.iter().cloned().map(Some).collect();
        if begun && !state.approved() {
            left.push(None);
        }
        if !left.is_empty() {
            distinct(ledger.left.entry(id.clone()).or_default(), left);
        }
        if begun || !marks.is_empty() {
            moved.push(dict([
                ("id", word(id)),
                ("status", or_null(state.status.as_ref())),
                ("approval", or_null(marks.first())),
                ("folder", word(folder)),
            ]));
        }
        if was.is_some() && had.is_none() {
            added.push(word(id));
        }
    }
    (added, moved)
}

/// Whether a feature of a folder waits for the person: `entry` is what the list there says of it. An error is no permission to start.
pub fn left(common: &Path, folder: &Path, entry: &Value) -> Found<Option<Left>> {
    let Some(orders) = Orders::of(common)? else { return Ok(None) };
    let (ledger, folder) = (Ledger::read(&orders), resolved(folder));
    let id = of(entry, "id").text().unwrap_or_default();
    let (state, read) = now(&folder, entry, here);
    read?;
    let (mark, person) = (valid(&folder, &state)?, ledger.person.get(id));
    let waits = match &mark {
        None => state.begun(),
        Some(mark) => person.is_none_or(|person| !person.contains(mark)),
    };
    let mut moved =
        waits && (ledger.lost && (mark.is_some() || state.needs) || ledger.left.get(id).is_some_and(|left| left.contains(&mark)));
    let name = from_os(folder.as_os_str());
    for (order, item) in &ledger.open {
        let mut of = item.folders.get(&name);
        for (one, states) in &item.folders {
            if of.is_none() && inside(&folder, &path(one))? {
                of = Some(states);
            }
        }
        let Some(was) = of else { continue };
        if item.new && runs(&orders, order)? {
            return Ok(Some(Left::Order));
        }
        let (marks, begun) = state.news(was.as_ref().and_then(|was| was.get(id)), item.new, person);
        moved |= mark.as_ref().map_or(begun, |mark| marks.contains(mark));
    }
    Ok(moved.then_some(Left::Moved))
}

/// One whose record is gone or broken does not run: its note is compared as it is.
fn runs(orders: &Orders, order: &str) -> Found<bool> {
    orders.find(order).map_or(Ok(false), |(_, record)| record.runs())
}

/// The approval that a feature has now is of the person, who gave it in the panel. For one of a terminal, see `Approvals`.
pub fn trust(common: &Path, folder: &Path, entry: &Value) -> Found<()> {
    let Some(orders) = Orders::of(common)? else { return Ok(()) }; // there is nothing to tell apart
    let (state, read) = now(folder, entry, here);
    read?;
    let (Some(mark), Some(id)) = (valid(folder, &state)?, of(entry, "id").text()) else { return Ok(()) };
    ledger::change(&orders, |ledger| {
        if let Some(left) = ledger.left.get_mut(id) {
            left.retain(|one| one.as_ref().is_some_and(|one| *one != mark));
        }
        distinct(ledger.person.entry(id.into()).or_default(), [mark]);
        Ok(())
    })
}

/// Hears each approval of a terminal. It is of the person only out of an order and while none may write: it could be of that one,
/// without its mark.
pub struct Approvals;

impl Listener for Approvals {
    fn place(&self) -> (&'static str, &'static str) {
        ("orders", "approvals")
    }

    fn receive(&self, root: &Path, event: &str, _: Option<&Fields>, log: Option<&Fields>) -> Found<()> {
        let feature = log.and_then(|log| log.iter().find(|(name, _)| name == "feature")).map(|(_, value)| value);
        match feature.filter(|feature| event == "approval recorded" && Kind::Word.holds(feature)).and_then(Value::text) {
            Some(feature) if !in_order() => heard(root, feature),
            _ => Ok(()),
        }
    }
}

fn heard(root: &Path, feature: &str) -> Found<()> {
    let Some(common) = git_state::common_folder(root)? else { return Ok(()) };
    let Some(orders) = Orders::of(&common)? else { return Ok(()) };
    if orders.writes()? {
        return Ok(());
    }
    let list = here(root, LIST)?.ok_or_else(|| Trouble::Missing(format!("there is no {LIST}")))?;
    trust(&common, root, find_feature(&list, feature)?)
}
