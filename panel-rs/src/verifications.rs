//! The full verifications of a repository: where they are kept, what each one said, and whether one still runs.
use std::collections::{HashMap, HashSet};
use std::process::{Command, Stdio};
use std::sync::Arc;

use crate::changes::at_home;
use crate::clock::DAY;
use crate::digest::sha256;
use crate::events::{Event, Number, is_commit};
use crate::files::{base_name, is_file, join, load, real, word};
use crate::json::Value;
use crate::raw::{Opened, Queued, Verifications, Verified};
use crate::refs::Id;
use crate::text::{from_os, path};
use crate::trouble::Notes;

/// The last ones without an end whose process is looked for.
pub(crate) const OPEN: usize = 5;
/// As `verify.py` and `integrate.py` name them: the results, the queue, and the merges on their way.
pub const FILES: [&str; 3] = ["verified.json", "queue.json", "integrate-queue.json"];
/// `verify.py` leaves it in the tree where it checks a commit.
const MARK: &str = ".harness/verification-tree";

fn parent(place: &str) -> &str {
    place.rsplit_once('/').map_or("", |(folder, _)| if folder.is_empty() { "/" } else { folder })
}

/// Where the commits of a repository are verified.
pub fn place(root: &str, common: Option<&str>) -> String {
    let cache = std::env::var_os("XDG_CACHE_HOME").filter(|set| !set.is_empty()).map(|set| from_os(&set));
    let cache = cache.unwrap_or_else(|| at_home("~/.cache"));
    let own = common.map_or_else(|| join(root, ".git"), str::to_string);
    let identity = if base_name(&own) == ".git" { parent(&own) } else { &own };
    let digest = sha256(path(identity).as_os_str().as_encoded_bytes());
    format!("{}/harness-verify/{}-{}", cache.trim_end_matches('/'), base_name(identity), &digest[..10])
}

/// Whether a worktree is one where commits are verified, and not work.
pub fn is_tree(tree: &str, place: &str) -> bool {
    is_file(&join(tree, MARK)) || tree == join(place, "tree")
}

/// Commit -> the branch that it is of.
pub type Branches = HashMap<Id, Option<Id>>;

fn commit_of(value: Option<&Value>) -> Option<Id> {
    value.and_then(Value::text).filter(|said| is_commit(said)).map(Id::from)
}

/// What the full verification has left. Our record has the last result of each commit, and the log the ones before.
pub fn read(
    place: &str,
    told: &[Arc<Event>],
    notes: &mut Notes,
    branches: impl FnOnce(&[&Id], &mut Notes) -> Branches,
) -> Verifications {
    let home = [real(place)];
    let [results, queue, merges] = FILES.map(|name| {
        let file = join(place, name);
        notes.attempt("verifications", &file, load(&file, &home)).unwrap_or(Value::Null)
    });
    let moment = |said: &Value, name: &str| said.get(name).and_then(Value::text).and_then(crate::clock::moment);
    let passed = |said: Option<&str>| said.filter(|said| matches!(*said, "pass" | "fail")).map(str::to_string);
    let mut results: Vec<Verified> = results
        .dict()
        .unwrap_or_default()
        .iter()
        .filter_map(|(commit, said)| {
            Some(Verified {
                commit: Some(commit).filter(|commit| is_commit(commit))?.as_str().into(),
                result: passed(said.get("result").and_then(Value::text))?,
                from: moment(said, "started").map(Number::Whole),
                to: moment(said, "finished"),
                tree: said.get("tree").and_then(Value::text).filter(|tree| is_commit(tree)).map(str::to_string),
                branch: None,
            })
        })
        .collect();
    let of = |name: &'static str| told.iter().filter(move |event| event.event == name);
    let mut open = unfinished(told, true);
    let began: HashMap<Id, f64> = results.iter().map(|one| (one.commit.clone(), one.from.map_or(0.0, Number::value))).collect();
    let earlier = of("verification finished").filter_map(|event| {
        let commit = commit_of(event.get("commit"))?;
        let result = passed(event.text("result"))?;
        let from = event.seconds().map(|seconds| Number::Whole(event.at).minus(seconds));
        let before = began.get(&commit).is_none_or(|from| (event.at as f64) < *from);
        before.then(|| Verified { commit, result, from, to: Some(event.at), tree: None, branch: None })
    });
    results.extend(earlier.collect::<Vec<_>>());
    let queue = queue.list().unwrap_or_default().iter().filter_map(|item| commit_of(item.get("commit")));
    let mut queued: Vec<Queued> = queue.map(|commit| Queued { commit, branch: None }).collect();
    let merges = merges.list().unwrap_or_default().iter().filter_map(|item| word(item.get("branch"), 200));
    let asked = results.iter().map(|one| &one.commit).chain(open.iter().filter_map(|one| one.commit.as_ref()));
    let asked: Vec<&Id> = asked.chain(queued.iter().map(|one| &one.commit)).collect();
    let names = branches(&asked, notes);
    let branch = |commit: &Id| names.get(commit).cloned().flatten();
    results.iter_mut().for_each(|one| one.branch = branch(&one.commit));
    open.iter_mut().for_each(|one| one.branch = one.commit.as_ref().and_then(branch));
    queued.iter_mut().for_each(|one| one.branch = branch(&one.commit));
    results.sort_by_key(|one| one.to.unwrap_or(0));
    Verifications { results, open, queued, merging: merges.collect() }
}

/// Starts without an end in the log, before consulting results or the process table.
pub(crate) fn unfinished(told: &[Arc<Event>], require_run: bool) -> Vec<Opened> {
    let of = |name: &'static str| told.iter().filter(move |event| event.event == name);
    let ended: HashSet<_> = of("verification finished").map(|event| event.text("run")).collect();
    let open = of("verification started").filter_map(|event| {
        let run = event.text("run");
        if (require_run && run.is_none()) || ended.contains(&run) {
            return None;
        }
        Some(Opened {
            run: run.unwrap_or_default().into(),
            commit: commit_of(event.get("commit")),
            from: event.at,
            pid: event.count("pid"),
            since: event.count("since"),
            alive: None,
            branch: None,
        })
    });
    open.collect()
}

/// When a process of this machine started; None when there is none. `ps` can vary by a second.
pub(crate) fn process_start(pid: i64) -> Option<i64> {
    let said = Command::new("ps")
        .args(["-o", "lstart=", "-p", &pid.to_string()])
        .envs([("LC_ALL", "C"), ("TZ", "UTC0")])
        .stdin(Stdio::null())
        .stderr(Stdio::null())
        .output()
        .ok()?;
    let said = String::from_utf8(said.stdout).ok()?;
    let parts: Vec<&str> = said.split_whitespace().collect();
    let [_, month, day, clock, year] = parts[..] else { return None };
    let month = "JanFebMarAprMayJunJulAugSepOctNovDec".find(month).filter(|_| month.len() == 3)? as i64 / 3 + 1;
    let day = crate::clock::dated(year.parse().ok()?, month, day.parse().ok()?)?;
    let clock = clock.split(':').try_fold(0, |all, part| Some(all * 60 + part.parse::<i64>().ok()?))?;
    Some(day * DAY + clock)
}

/// Whether the process that began a verification is still the same; None when the log does not say which it is.
pub(crate) fn alive(one: &Opened) -> Option<bool> {
    let known = one.pid.filter(|pid| *pid != 0).zip(one.since);
    let Some((pid, since)) = known.filter(|_| one.alive != Some(false)) else { return one.alive };
    process_alive(pid, since)
}

pub(crate) fn process_alive(pid: i64, since: i64) -> Option<bool> {
    match process_start(pid) {
        Some(began) => Some((began - since).abs() <= 2),
        None => process_start(std::process::id().into()).map(|_| false), // else this machine does not say it of any process
    }
}

/// The same, with whether each of the last ones that began still runs.
pub fn running(said: &Verifications) -> Verifications {
    let mut said = said.clone();
    let from = said.open.len().saturating_sub(OPEN);
    said.open[from..].iter_mut().for_each(|one| one.alive = alive(one));
    said
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_process_that_runs_is_told_from_one_that_does_not() {
        let me = i64::from(std::process::id());
        let since = process_start(me);
        assert!(since.is_none_or(|since| (crate::clock::now() - since).abs() < 3600));
        let one = |pid, since| Opened { run: "a".into(), commit: None, from: 0, pid, since, alive: None, branch: None };
        assert_eq!(alive(&one(Some(me), since)), since.map(|_| true));
        assert_eq!(alive(&one(Some(me), Some(5))), since.map(|_| false));
        assert_eq!(alive(&one(None, since)), None);
    }

    #[test]
    fn the_place_of_a_repository_has_its_name() {
        let found = place("/a/shop", Some("/a/shop/.git"));
        assert!(found.contains("/harness-verify/shop-"), "{found}");
        assert_eq!(found, place("/a/shop", None));
        assert!(place("/b", Some("/b.git")).contains("/b.git-"));
    }
}
