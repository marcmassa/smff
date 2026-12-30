//! The processes of an order, and how all of them end.
//!
//! They are its CLI, with its group; what descends from them, or did once; and what has the mark of the order in its environment. A
//! process is its number and when it began. A verification in the background is of nobody, and goes on.
use std::collections::{BTreeMap, BTreeSet};
use std::path::PathBuf;
use std::process::{Command, id};
use std::thread::sleep;
use std::time::{Duration, Instant};

use base::error::{Found, wrong};
use base::process::Commands;
use base::text::from_system;
use rustix::process::{Pid, Signal, kill_process};

use crate::place::Id;
use crate::record::{PLAY, seconds};
use crate::words::{drains, words};
use crate::{MARK, complain};

/// After SIGTERM, after SIGKILL, and between two looks.
pub(crate) const CLEAN: Duration = Duration::from_secs(10);
pub(crate) const LAST: Duration = Duration::from_secs(4);
const STEP: Duration = Duration::from_millis(100);
const MONTHS: &str = "JanFebMarAprMayJunJulAugSepOctNovDec";

#[derive(Clone, Copy, Debug)]
pub(crate) struct Process {
    parent: i32,
    group: i32,
    start: i64,
}

type Table = BTreeMap<i32, Process>;

/// What `ps` says. One that does not answer is an error, so nobody waits for it.
pub(crate) fn ps(language: &str, args: &[&str]) -> Found<String> {
    static PS: Commands = Commands::new(1);
    let mut command = Command::new("ps");
    command.args(args).env("LC_ALL", language).env("TZ", "UTC0");
    Ok(from_system(&PS.execute(command, "ps", 10)?.1))
}

fn this() -> i32 {
    id().cast_signed()
}

fn started(words: &[&str]) -> Option<i64> {
    let [_, month, day, time, year] = words else { return None };
    let month = MONTHS.find(month)? / 3 + 1;
    seconds(&format!("{year}-{month:02}-{day:0>2}T{time}Z"))
}

/// All that runs, without what only waits for its parent.
fn listed() -> Found<Table> {
    let mut found = Table::new();
    for line in ps("C", &["-ax", "-o", "pid=,ppid=,pgid=,stat=,lstart="])?.lines() {
        let words: Vec<&str> = line.split_whitespace().collect();
        let numbers = words.iter().take(3).map_while(|word| word.parse().ok()).collect::<Vec<i32>>();
        let ([pid, parent, group], [_, _, _, state, start @ ..]) = (&numbers[..], &words[..]) else {
            return wrong("`ps` does not say what runs");
        };
        if state.starts_with('Z') {
            continue;
        }
        let Some(start) = started(start) else { return wrong(format!("`ps` does not say when the process {pid} began")) };
        found.insert(*pid, Process { parent: *parent, group: *group, start });
    }
    if found.contains_key(&this()) { Ok(found) } else { wrong("`ps` does not say what runs") }
}

fn near(one: i64, other: i64) -> bool {
    (one - other).abs() <= PLAY
}

/// Where the mark is in a text, as a whole variable.
fn has(said: &str, mark: &str) -> bool {
    said.match_indices(mark).any(|(at, _)| matches!(said.as_bytes().get(at + mark.len()), None | Some(b' ' | b'\n')))
}

/// The processes seen to have the mark in their environment.
fn marked(id: &Id) -> Found<BTreeSet<i32>> {
    let mut found = BTreeSet::new();
    let mark = format!("{MARK}={id}");
    if std::path::Path::new("/proc/self").is_dir() {
        for one in std::fs::read_dir("/proc")? {
            let one = one?;
            let Some(pid) = one.file_name().to_str().and_then(|name| name.parse().ok()) else { continue };
            // One of another person cannot be read, and one that ended is not there.
            if std::fs::read(one.path().join("environ"))
                .is_ok_and(|said| said.split(|byte| *byte == 0).any(|one| one == mark.as_bytes()))
            {
                found.insert(pid);
            }
        }
        return Ok(found);
    }
    // The environment comes after the words, and nothing says where: a program can have the mark in its words, or an end of line.
    let mark = format!(" {mark}");
    for line in ps("C", &["-axEww", "-o", "pid=,command="])?.lines().filter(|line| has(line, &mark)) {
        let Some(pid) = line.split_whitespace().next().filter(|pid| pid.parse::<i32>().is_ok()) else { continue };
        let plain = ps("C", &["-ww", "-o", "command=", "-p", pid])?;
        let whole = ps("C", &["-Eww", "-o", "command=", "-p", pid])?;
        // One that became another program between the two is looked at again the next time.
        if whole.strip_prefix(plain.trim_end_matches('\n')).is_some_and(|environment| has(environment, &mark)) {
            found.extend(pid.parse::<i32>());
        }
    }
    Ok(found)
}

/// These and all that descends from them, but this process, what it started, and the first ones.
fn below(found: BTreeSet<i32>, there: &Table) -> BTreeSet<i32> {
    let mut all = BTreeSet::new();
    let mut left: Vec<i32> = found.into_iter().collect();
    while let Some(pid) = left.pop() {
        if pid > 1 && pid != this() && all.insert(pid) {
            left.extend(there.iter().filter(|(_, one)| one.parent == pid).map(|(pid, _)| *pid));
        }
    }
    all
}

/// The process that a record names, or its group when it ended, without those that show the name of the order. Nothing says that they
/// are of it, so nobody ends them.
pub(crate) fn strange(pid: i32, start: Option<i64>, id: &Id) -> Found<BTreeSet<i32>> {
    let there = listed()?;
    let mut found: BTreeSet<i32> = match there.get(&pid) {
        Some(one) => start.is_none_or(|start| near(one.start, start)).then_some(pid).into_iter().collect(),
        None => there.iter().filter(|(_, one)| one.group == pid).map(|(pid, _)| *pid).collect(),
    };
    if !found.is_empty() {
        let marked = marked(id)?;
        found.retain(|one| !marked.contains(one));
    }
    let mut strange = BTreeSet::new();
    for one in found {
        if !words(one)?.contains(id.as_str()) {
            strange.insert(one);
        }
    }
    Ok(strange)
}

pub struct Tree {
    pub(crate) child: Option<i32>,
    id: Id,
    common: PathBuf,
    /// Each one that was seen, and when it began.
    pub(crate) seen: BTreeMap<i32, i64>,
}

impl Tree {
    /// `child`: the CLI and when it began. One without that moment is found only by its mark.
    pub(crate) fn new(child: Option<(i32, i64)>, id: &Id, common: PathBuf) -> Self {
        Self { child: child.map(|(pid, _)| pid), id: id.clone(), common, seen: child.into_iter().collect() }
    }

    /// What is known to run, and why that is not all. `marks`: also by the environment, and without what verifies.
    pub(crate) fn look(&mut self, marks: bool) -> (Table, Found<()>) {
        let there = match listed() {
            Ok(there) => there,
            Err(error) => return (Table::new(), Err(error)),
        };
        let mut whole = Ok(());
        let mut found: BTreeSet<i32> = self
            .seen
            .iter()
            .filter(|(pid, start)| there.get(pid).is_some_and(|one| near(one.start, **start)))
            .map(|(pid, _)| *pid)
            .collect();
        // A group keeps the number of its first process while it has any: nobody else can get it.
        let first = |group: &i32| self.seen.contains_key(group) && (found.contains(group) || !there.contains_key(group));
        let grouped: Vec<i32> = there.iter().filter(|(_, one)| first(&one.group)).map(|(pid, _)| *pid).collect();
        found.extend(grouped);
        if marks {
            match marked(&self.id) {
                Ok(marked) => found.extend(marked.into_iter().filter(|pid| there.contains_key(pid))),
                Err(error) => whole = Err(error),
            }
        }
        let mut found = below(found, &there);
        self.seen.retain(|pid, _| !there.contains_key(pid) && there.values().any(|one| one.group == *pid));
        self.seen.extend(found.iter().map(|pid| (*pid, there[pid].start)));
        if marks {
            let mut verify = BTreeSet::new();
            for pid in found.iter().filter(|pid| Some(**pid) != self.child) {
                let drains = drains(*pid, &self.common);
                if !matches!(drains, Ok(false)) {
                    verify.insert(*pid);
                    whole = whole.and(drains.map(drop));
                }
            }
            let verify = below(verify, &there);
            found.retain(|pid| !verify.contains(pid));
        }
        (found.into_iter().map(|pid| (pid, there[&pid])).collect(), whole)
    }

    pub(crate) fn runs(&mut self) -> bool {
        let (left, whole) = self.look(true);
        if let Err(error) = &whole {
            complain(format!("it is not known all that runs of {}: {error}", self.id));
        }
        whole.is_err() || !left.is_empty()
    }

    /// Ends all, and says whether nothing is left; false too when nobody knows. `between`: what to do meanwhile.
    pub(crate) fn end(&mut self, between: &mut dyn FnMut()) -> bool {
        let mut told = BTreeMap::new();
        for (signal, time) in [(Signal::TERM, CLEAN), (Signal::KILL, LAST)] {
            let limit = Instant::now() + time;
            while Instant::now() < limit {
                // The first look takes its time, and a number can be of another one since: what gets a signal is what is there now.
                // With a look that is not whole, what is known ends too.
                let (left, whole) = self.look(true);
                if left.is_empty() && whole.is_ok() {
                    return true;
                }
                let now = listed().unwrap_or_default();
                for (pid, one) in left {
                    let heard = told.get(&pid).is_some_and(|start| near(*start, one.start)) && signal == Signal::TERM;
                    if !heard && now.get(&pid).is_some_and(|now| near(now.start, one.start)) {
                        told.insert(pid, one.start);
                        let _ = Pid::from_raw(pid).map(|pid| kill_process(pid, signal)); // it can have ended
                    }
                }
                between();
                sleep(STEP);
            }
        }
        !self.runs()
    }
}
