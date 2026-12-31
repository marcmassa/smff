//! Which code is shared, what is deduced, and how many pieces are drawn.
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};

use crate::names::speaks;
use crate::{Kind, Member, Piece, Work, file_name, folder_of};

/// Pieces that fit in a map.
pub(crate) const MANY: usize = 24;
/// Those that are drawn when their folders do not join them.
const MOST: usize = 120;
/// Groups that use a library for it to be shared.
const SHARED: usize = 3;

/// The two first folders.
fn group(path: &str) -> &str {
    path.match_indices('/').nth(1).map_or(path, |(at, _)| &path[..at])
}

fn first(path: &str) -> &str {
    path.split('/').next().unwrap_or(path)
}

/// Libraries that pieces of several groups use, and that use none of them.
pub(crate) fn shared(work: &mut Work) {
    let mut users: HashMap<&str, HashSet<&str>> = HashMap::new();
    for (from, to) in work.uses.keys() {
        users.entry(to).or_default().insert(from);
    }
    for (id, users) in users {
        let groups: HashSet<&str> = users.iter().map(|one| group(one)).filter(|one| *one != group(id)).collect();
        let back = || users.iter().any(|user| work.uses.contains_key(&(id.to_owned(), (*user).to_owned())));
        if groups.len() >= SHARED
            && !back()
            && let Some(piece) = work.pieces.get_mut(id).filter(|piece| piece.kind == Kind::Module)
        {
            piece.kind = Kind::Shared;
        }
    }
}

/// What no file says: who speaks with each store, and which application a page asks.
pub(crate) fn deduce(work: &mut Work) {
    let mut found = Vec::new();
    for store in work.pieces.values().filter(|piece| piece.kind == Kind::Store) {
        for piece in work.pieces.values().filter(|piece| piece.libraries.iter().any(|one| speaks(one, &store.tech))) {
            found.push((piece.id.clone(), store.id.clone()));
        }
    }
    // An application also serves with the libraries of the project that it uses.
    let mut users: HashMap<&str, Vec<&str>> = HashMap::new();
    for (from, to) in work.uses.keys() {
        users.entry(to).or_default().push(from);
    }
    let kind = |id: &str| work.pieces.get(id).map(|piece| piece.kind);
    let mut left: Vec<&str> = work.pieces.values().filter(|piece| piece.serves).map(|piece| piece.id.as_str()).collect();
    let mut seen: HashSet<&str> = left.iter().copied().collect();
    let mut servers = BTreeSet::new();
    while let Some(id) = left.pop() {
        match kind(id) {
            Some(Kind::App) => {
                servers.insert(id);
            }
            Some(Kind::Ui) => (),
            _ => left.extend(users.get(id).into_iter().flatten().filter(|one| seen.insert(one))),
        }
    }
    let asks: HashSet<&str> =
        work.uses.keys().filter(|(_, to)| kind(to) == Some(Kind::App)).map(|(from, _)| from.as_str()).collect();
    for page in work.pieces.values().filter(|piece| piece.kind == Kind::Ui && !asks.contains(piece.id.as_str())) {
        found.extend(servers.iter().map(|to| (page.id.clone(), (*to).to_owned())));
    }
    for (from, to) in found {
        work.uses(&from, &to, false);
    }
}

/// Above `MANY`, those of the same two first folders are one piece, and then those of the same first folder.
pub(crate) fn gather(work: &mut Work) {
    if work.pieces.len() <= MANY {
        return;
    }
    let free = |piece: &Piece| {
        !piece.fixed && piece.kind != Kind::Store && piece.path.as_deref().is_some_and(|path| path != "." && path == piece.id)
    };
    let by = |work: &Work, key: fn(&str) -> &str| {
        let mut groups: BTreeMap<String, Vec<String>> = BTreeMap::new();
        for piece in work.pieces.values().filter(|piece| free(piece)) {
            groups.entry(key(&piece.id).into()).or_default().push(piece.id.clone());
        }
        groups.retain(|_, ids| ids.len() > 1);
        groups
    };
    for (folder, ids) in by(work, group) {
        join(work, &folder, file_name(&folder), &ids, Some(&folder));
    }
    // A folder that only has libraries, each one alone, and some of them shared, is the shared code.
    for (folder, ids) in by(work, first) {
        let alone = |id: &String| {
            work.pieces.get(id).is_some_and(|one| one.members.len() == 1 && folder_of(id) == folder && one.kind >= Kind::Module)
        };
        let some = ids.iter().any(|id| work.pieces.get(id).is_some_and(|one| one.kind == Kind::Shared));
        if some && ids.iter().all(alone) {
            join(work, &folder, &folder, &ids, Some(&folder));
            if let Some(piece) = work.pieces.get_mut(&folder).filter(|piece| !piece.fixed) {
                piece.kind = Kind::Shared;
            }
        }
    }
    if work.pieces.len() > MANY {
        let groups = by(work, first);
        // Not when all would be one piece, if they still fit.
        if work.pieces.len() > 2 * MANY || groups.values().all(|ids| ids.len() < work.pieces.len()) {
            for (folder, ids) in groups {
                join(work, &folder, &folder, &ids, Some(&folder));
            }
        }
    }
    settle(work);
    if work.pieces.len() > MOST {
        let mut order: Vec<(bool, usize, String)> =
            work.pieces.values().map(|piece| (!piece.fixed, usize::MAX - piece.members.len(), piece.id.clone())).collect();
        order.sort();
        for (_, _, id) in order.drain(MOST..) {
            work.pieces.remove(&id);
        }
        work.uses.retain(|(from, to), _| work.pieces.contains_key(from) && work.pieces.contains_key(to));
        work.problem("", "many", "");
    }
}

/// Makes one piece of several. If the person said something of the one with its id, its name and kind stay. What each one used, the
/// new one uses after `settle`.
pub(crate) fn join(work: &mut Work, id: &str, name: &str, ids: &[String], path: Option<&str>) {
    let mut parts: Vec<Piece> = ids.iter().filter_map(|id| work.pieces.remove(id)).collect();
    parts.extend(work.pieces.remove(id));
    let said = parts.last().filter(|own| own.id == id && own.fixed).map(|own| (own.name.clone(), own.kind));
    let Some(nearest) = parts.iter().map(|part| part.kind).min() else { return };
    let mut piece = Piece::apart(id.into(), name, nearest, "");
    piece.path = path.map(str::to_owned);
    let mut techs: BTreeMap<&str, usize> = BTreeMap::new();
    let (mut all, mut shared) = (0, 0);
    for part in &parts {
        let weight = part.members.len().max(1);
        *techs.entry(&part.tech).or_default() += weight;
        all += weight;
        shared += if part.kind == Kind::Shared { weight } else { 0 };
        piece.serves |= part.serves;
        piece.fixed |= part.fixed;
    }
    if nearest == Kind::Module && shared * 2 > all {
        piece.kind = Kind::Shared;
    }
    piece.tech = techs.into_iter().max_by_key(|(_, count)| *count).map_or("", |(tech, _)| tech).into();
    for part in parts {
        piece.libraries.extend(part.libraries);
        let own = part.members.is_empty();
        piece.members.extend(part.members);
        if part.was.is_empty() {
            piece.was.push(part.id);
        }
        piece.was.extend(part.was);
        if own {
            piece.members.push(Member { path: String::new(), name: part.name });
        }
    }
    if let Some((name, kind)) = said {
        (piece.name, piece.kind) = (name, kind);
    }
    work.pieces.insert(id.into(), piece);
}

/// The connections of the pieces that were joined, all at once: a project can have many of both.
pub(crate) fn settle(work: &mut Work) {
    let mut now: HashMap<String, String> = HashMap::new();
    for piece in work.pieces.values_mut() {
        now.extend(std::mem::take(&mut piece.was).into_iter().map(|one| (one, piece.id.clone())));
    }
    if now.is_empty() {
        return;
    }
    let of = |one: String| now.get(&one).cloned().unwrap_or(one);
    let mut uses: BTreeMap<(String, String), bool> = BTreeMap::new();
    for ((from, to), declared) in std::mem::take(&mut work.uses) {
        let (from, to) = (of(from), of(to));
        if from != to {
            *uses.entry((from, to)).or_default() |= declared;
        }
    }
    work.uses = uses;
}

pub(crate) type Uses = Vec<(String, String, bool)>;

/// The connections that are drawn, and those that another path already explains. Only what is declared explains what is declared.
pub(crate) fn reduce(uses: BTreeMap<(String, String), bool>, place: &HashMap<&str, usize>) -> (Uses, Uses) {
    // After gather each set of neighbours fits in one word. Keep the order of removal: it decides which edges survive a cycle.
    const _: () = assert!(MOST <= u128::BITS as usize);
    let mut hidden = [0u128; MOST];
    for wanted in [false, true] {
        let mut out = [0u128; MOST];
        for ((from, to), declared) in &uses {
            if !wanted || *declared {
                out[place[from.as_str()]] |= 1 << place[to.as_str()];
            }
        }
        for ((from, to), _) in uses.iter().filter(|(_, declared)| **declared == wanted) {
            let (start, goal) = (place[from.as_str()], 1u128 << place[to.as_str()]);
            let mut seen = 1u128 << start;
            let mut left = out[start] & !goal;
            while left != 0 && left & goal == 0 {
                let at = left.trailing_zeros() as usize;
                seen |= 1 << at;
                left = (left | out[at]) & !seen;
            }
            if left & goal != 0 {
                hidden[start] |= goal;
                out[start] &= !goal;
            }
        }
    }
    let all = uses.into_iter().map(|((from, to), declared)| (from, to, declared));
    all.partition(|(from, to, _)| hidden[place[from.as_str()]] & (1 << place[to.as_str()]) == 0)
}

#[cfg(test)]
#[path = "../tests/unit/shape.rs"]
mod tests;
