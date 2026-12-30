//! The spec of each feature: its phases, its requirements, and those that its log joins to a test.
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};
use std::sync::{LazyLock, Mutex};
use std::time::{Duration, Instant};

use crate::features::Listed;
use crate::files::{Mark, entries, inside, is_folder, join, mark, text_of};
use crate::raw::Feature;
use crate::refs::Tree;
use crate::sync::locked;
use crate::tasks::{Phase, phases, requirements, tested};
use crate::text::strip;
use crate::trouble::{Found, Notes};

pub const BASES: [&str; 2] = ["specs", ".kiro/specs"];
/// For all the specs of a project.
const SECONDS: Duration = Duration::from_secs(15);
/// Texts whose findings are kept.
const KEPT: usize = 20_000;

/// Path of a text -> its mark, and what was found in it.
type Kept<T> = LazyLock<Mutex<HashMap<String, (Mark, T)>>>;

static PHASES: Kept<Vec<Phase>> = LazyLock::new(Mutex::default);
static REQUIREMENTS: Kept<Vec<u64>> = LazyLock::new(Mutex::default);
static TESTED: Kept<BTreeSet<u64>> = LazyLock::new(Mutex::default);

/// What `work` finds in a text. The last answer stands while the file is the same.
fn found<T: Clone>(kept: &Kept<T>, work: fn(&str) -> T, place: &str, folders: &[String]) -> Found<T> {
    let now = mark(&inside(place, folders)?);
    if let Some((_, said)) = locked(kept).get(place).filter(|(before, _)| *before == now) {
        return Ok(said.clone());
    }
    let said = work(&text_of(place, folders)?);
    let mut kept = locked(kept);
    if kept.len() > KEPT {
        kept.clear();
    }
    kept.insert(place.into(), (now, said.clone()));
    Ok(said)
}

/// What a worktree holds: its path, its folders of specs and its files of progress, each one by its name.
struct Held {
    tree: String,
    specs: BTreeMap<String, String>,
    logs: BTreeMap<String, String>,
}

/// The names that the folder of a spec can have: `<ID>-<name>`, and `<name>` as it was before.
fn names(feature: &Feature) -> Vec<String> {
    let said = |text: &Option<String>| text.clone().filter(|text| !strip(text).is_empty());
    let (id, name) = (said(&feature.id), said(&feature.name));
    let both = id.zip(name.clone()).map(|(id, name)| format!("{id}-{name}"));
    let each = both.into_iter().chain(name);
    each.flat_map(|name| BASES.map(|base| format!("{base}/{name}"))).collect()
}

/// Adds its spec to a feature, from its folder in its worktree or else in another. Gives the names that were used.
fn add_spec(item: &mut Listed, folders: &[String], held: &[Held], notes: &mut Notes) -> Vec<String> {
    let feature = &mut item.feature;
    let (names, mut used, mut log) = (names(feature), Vec::new(), None);
    let mut order: Vec<&Held> = held.iter().collect();
    order.sort_by_key(|one| one.tree != feature.worktree);
    for one in order {
        if let Some(name) = names.iter().find(|name| one.specs.contains_key(*name)) {
            used.push(name.clone());
            if feature.spec.is_none() {
                let (tasks, required) = (format!("{}/tasks.md", one.specs[name]), format!("{}/requirements.md", one.specs[name]));
                (feature.spec, feature.spec_in) = (Some(name.clone()), Some(one.tree.clone()));
                if feature.status.as_deref() == Some("spec_ready")
                    && let Some(approval) = &mut feature.approval
                {
                    approval.check(&one.specs[name], folders, item.digest.as_deref(), item.task_digest.as_deref());
                }
                feature.phases = notes.attempt("spec", &tasks, found(&PHASES, phases, &tasks, folders));
                feature.requirements = notes.attempt("spec", &required, found(&REQUIREMENTS, requirements, &required, folders));
            }
        }
        log = log.or_else(|| one.logs.get(&format!("impl_{}.md", feature.name.as_deref().unwrap_or("None"))));
    }
    if let (Some(log), Some(required)) = (log, feature.requirements.as_ref().filter(|required| !required.is_empty())) {
        let said = notes.attempt("spec", log, found(&TESTED, tested, log, folders));
        feature.tested = said.map(|said| required.iter().copied().filter(|number| said.contains(number)).collect());
    }
    used
}

/// Adds its spec to each feature. Gives the folders of specs that are of no feature.
pub fn add_specs(features: &mut [Listed], trees: &[Tree], folders: &[String], notes: &mut Notes) -> Vec<String> {
    let (mut held, mut used, late) = (Vec::new(), HashSet::new(), Instant::now() + SECONDS);
    for (tree, folder) in trees.iter().filter(|tree| tree.there).zip(folders) {
        let mut specs = BTreeMap::new();
        for base in BASES {
            let there = notes.attempt("spec", &join(folder, base), entries(folder, base, folders)).unwrap_or_default();
            specs.extend(there.into_iter().map(|(name, place)| (format!("{base}/{name}"), place)));
        }
        let logs = notes.attempt("spec", &join(folder, "progress"), entries(folder, "progress", folders)).unwrap_or_default();
        held.push(Held { tree: tree.path.clone(), specs, logs });
    }
    let (count, mut left_out) = (features.len(), false);
    for (number, item) in features.iter_mut().enumerate() {
        if !left_out && Instant::now() > late {
            notes.add("spec", "", format!("the specs of {} features take too long to read", count - number));
            held.clear();
            left_out = true;
        }
        used.extend(add_spec(item, folders, &held, notes));
    }
    let free = held.iter().flat_map(|one| &one.specs).filter(|(name, place)| !used.contains(*name) && is_folder(place));
    let free: BTreeSet<&str> = free.filter_map(|(name, _)| name.rsplit_once('/')).map(|(_, name)| name).collect();
    free.into_iter().filter(|name| *name != "templates").map(str::to_string).collect()
}
