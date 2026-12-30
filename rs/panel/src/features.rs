//! The features of a project: one for each, from the lists of all its worktrees. What a text does not say is None.
use std::collections::{HashMap, HashSet};
use std::hash::{Hash, Hasher};

use crate::files::{ENTRIES, entries, join, load, mark, word};
use crate::history::Branch;
use crate::json::Value;
use crate::names::Names;
use crate::raw::{Approval, Feature, Other};
use crate::refs::Tree;
use crate::specs::BASES;
use crate::trouble::{Found, wrong};

pub const FEATURE_LIST: &str = "feature_list.json";

/// A feature as one list has it, with the digest of the spec that was approved.
#[derive(Clone, Debug)]
pub struct Listed {
    pub feature: Feature,
    pub digest: Option<String>,
    pub task_digest: Option<String>,
}

type Named = (Option<String>, Option<String>);

fn approval(said: Option<&Value>) -> (Option<Approval>, Option<String>) {
    let Some(said) = said.filter(|said| said.dict().is_some()) else { return (None, None) };
    let digest =
        said.get("spec_digest").and_then(Value::text).filter(|digest| digest.len() == 64 && crate::events::is_commit(digest));
    let approval =
        Approval { by: word(said.get("reviewer"), 200), reference: word(said.get("evidence_ref"), 500), ..Approval::default() };
    (Some(approval), digest.map(str::to_string))
}

/// The features of the list of a worktree, and how many entries were left out.
pub fn listed(folder: &str, folders: &[String]) -> Found<(Vec<Listed>, usize)> {
    let said = load(&join(folder, FEATURE_LIST), folders)?;
    let Some(items) = said.get("features").and_then(Value::list) else { return wrong("it has no list of features") };
    let (mut found, mut seen): (Vec<Listed>, HashSet<Named>) = (Vec::new(), HashSet::new());
    for item in items.iter().take(ENTRIES).filter(|item| item.dict().is_some()) {
        let short = |name: &str, limit: usize| word(item.get(name), limit);
        let named = (short("id", 200), short("name", 200));
        if named == (None, None) || !seen.insert(named.clone()) {
            continue;
        }
        let record = item.get("spec_approval");
        let (approval, digest) = approval(record);
        let task_digest = record.and_then(|r| r.get("task_digest")).and_then(Value::text).map(str::to_string);
        let feature = Feature {
            key: String::new(),
            id: named.0,
            name: named.1,
            title: short("title", 300),
            status: short("status", 50),
            r#type: short("type", 50),
            sdd: item.get("sdd") != Some(&Value::Bool(false)),
            blocked_from: short("blocked_from", 50),
            approval,
            worktree: String::new(),
            own: false,
            elsewhere: Vec::new(),
            spec: None,
            spec_in: None,
            phases: None,
            requirements: None,
            tested: None,
        };
        found.push(Listed { feature, digest, task_digest });
    }
    let left = items.len() - found.len();
    Ok((found, left))
}

/// One feature of the several lists of the worktrees, the first one that of the main line. For each one the worktree on its own
/// branch wins; one in `stale` leaves the word to the main line.
pub fn merge(lists: Vec<(&Tree, Vec<Listed>)>, main: Option<&str>, stale: &HashSet<String>) -> (Vec<Listed>, Names) {
    let mut order: Vec<Vec<(&Tree, Listed)>> = Vec::new();
    let mut places: HashMap<Named, usize> = HashMap::new();
    for (tree, features) in lists {
        for item in features {
            let named = (item.feature.id.clone(), item.feature.name.clone());
            let place = *places.entry(named).or_insert_with(|| {
                order.push(Vec::new());
                order.len() - 1
            });
            order[place].push((tree, item));
        }
    }
    let mut repeated: HashMap<Option<String>, usize> = HashMap::new();
    for (id, _) in places.keys() {
        *repeated.entry(id.clone()).or_default() += 1;
    }
    let mut keys = HashSet::new();
    for found in &mut order {
        let Feature { id, name, .. } = &found[0].1.feature;
        let once = id.clone().filter(|_| repeated.get(id) == Some(&1));
        let mut key = once.unwrap_or_else(|| [id, name].into_iter().flatten().cloned().collect::<Vec<_>>().join("-"));
        while !keys.insert(key.clone()) {
            key.push('+');
        }
        found.iter_mut().for_each(|(_, item)| item.feature.key = key.clone());
    }
    let names =
        Names::new(order.iter().map(|found| &found[0].1.feature).map(|one| (&*one.key, one.id.as_deref(), one.name.as_deref())));
    let features = order.into_iter().map(|found| {
        let first = found[0].0;
        let own = found.iter().position(|(tree, item)| {
            tree.branch.as_deref() != main
                && tree.branch.as_deref().and_then(|branch| names.owner(branch)).as_ref() == Some(&item.feature.key)
                && !(stale.contains(&tree.path) && first.branch.as_deref() == main)
        });
        let (tree, mut chosen) = found[own.unwrap_or(0)].clone();
        let others = found.iter().filter(|(_, other)| other.feature.status != chosen.feature.status);
        let elsewhere =
            others.map(|(tree, other)| Other { worktree: tree.path.clone(), status: other.feature.status.clone() }).collect();
        (chosen.feature.worktree, chosen.feature.own, chosen.feature.elsewhere) = (tree.path.clone(), own.is_some(), elsewhere);
        chosen
    });
    (features.collect(), names)
}

/// The worktrees whose list of features is older than the one of the main line, which already has all their commits.
pub fn stale(trees: &[Tree], branches: &[Branch], main: Option<&str>) -> HashSet<String> {
    let merged: HashSet<&str> = branches.iter().filter(|branch| branch.commits == Some(0)).map(|branch| &*branch.name).collect();
    let there: Vec<(&Tree, i64)> = trees
        .iter()
        .filter(|tree| tree.there)
        .map(|tree| (tree, mark(&join(&tree.path, FEATURE_LIST)).map_or(0, |[_, _, changed, _]| changed)))
        .collect();
    let of_main = there.iter().filter(|(tree, _)| main.is_some() && tree.branch.as_deref() == main);
    let last = of_main.map(|(_, at)| *at).max().unwrap_or(0);
    let old = there
        .iter()
        .filter(|(tree, at)| tree.branch.as_deref().is_some_and(|name| merged.contains(name)) && !tree.listed && *at < last);
    old.map(|(tree, _)| tree.path.clone()).collect()
}

/// Adds to a stamp what tells that the features of a worktree, their specs or their logs are others.
pub fn add_marks(folder: &str, folders: &[String], hash: &mut impl Hasher) {
    mark(&join(folder, FEATURE_LIST)).hash(hash);
    for base in BASES.into_iter().chain(["progress"]) {
        for (name, place) in entries(folder, base, folders).unwrap_or_default() {
            if base != "progress" {
                name.hash(hash);
                for file in ["tasks.md", "requirements.md", "design.md"] {
                    mark(&join(&place, file)).hash(hash);
                }
            } else if name.starts_with("impl_") {
                (&name, mark(&place)).hash(hash);
            }
        }
    }
}
