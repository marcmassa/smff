//! The two files of the log of a repository, read under their lock, and only what is new in them.
use std::collections::HashMap;
use std::fs::TryLockError;
use std::hash::{BuildHasher, RandomState};
use std::io::{Read, Seek, SeekFrom};
use std::sync::{Arc, LazyLock, Mutex};
use std::time::{Duration, Instant};

use crate::events::{Event, Skipped, event_of};
use crate::files::{join, open, real};
use crate::record::record;
use crate::sync::locked;
use crate::trouble::{Found, Notes, Trouble};

pub const LOGS: [&str; 2] = ["activity.jsonl", "tests.jsonl"];
/// Bytes of a log that are read, from its end.
const LOG: u64 = 4_000_000;
/// For a program that is writing the log.
const WAIT: Duration = Duration::from_secs(2);

record! {
    /// How many lines were skipped, by the reason.
    Counts { lines: usize, events: usize, versions: usize }
}

type Told = Vec<Arc<Event>>;

/// What a log had the last time: how long its whole lines were, their digest, their events and what was skipped.
struct Last {
    long: usize,
    digest: u64,
    told: Told,
    skipped: [usize; 3],
}

static LAST: LazyLock<Mutex<HashMap<String, Last>>> = LazyLock::new(Mutex::default);
static HASH: LazyLock<RandomState> = LazyLock::new(RandomState::new);

/// The newest lines of a log, under its shared lock: a writer cuts the file in place.
fn newest(place: &str, folders: &[String]) -> Found<Vec<u8>> {
    let (mut log, late) = (open(place, folders)?, Instant::now() + WAIT);
    while let Err(TryLockError::WouldBlock) = log.try_lock_shared() {
        if Instant::now() > late {
            return Err(Trouble::Late("another program is writing in it".into()));
        }
        std::thread::sleep(Duration::from_millis(10));
    }
    let start = log.metadata()?.len().saturating_sub(LOG);
    let mut said = Vec::new();
    log.seek(SeekFrom::Start(start))?;
    log.take(LOG).read_to_end(&mut said)?;
    if start > 0 {
        let first = said.iter().position(|&byte| byte == b'\n').map_or(said.len(), |place| place + 1);
        said.drain(..first);
    }
    Ok(said)
}

fn take(part: &[u8], told: &mut Told, skipped: &mut [usize; 3]) {
    let is_space = |byte: &u8| matches!(byte, b' ' | b'\t'..=b'\r');
    for line in part.split(|&byte| byte == b'\n').filter(|line| !line.iter().all(is_space)) {
        match event_of(line) {
            Ok(event) => told.push(Arc::new(event)),
            Err(Skipped::Lines) => skipped[0] += 1,
            Err(Skipped::Events) => skipped[1] += 1,
            Err(Skipped::Versions) => skipped[2] += 1,
        }
    }
}

/// The events of a log, from the oldest. What it had the last time is not looked at again.
fn events_in(place: &str, said: &[u8]) -> (Told, [usize; 3]) {
    let before =
        locked(&LAST).remove(place).filter(|last| said.get(..last.long).is_some_and(|part| HASH.hash_one(part) == last.digest));
    let (from, mut told, mut skipped) = before.map_or((0, Vec::new(), [0; 3]), |last| (last.long, last.told, last.skipped));
    let whole = said.iter().rposition(|&byte| byte == b'\n').map_or(0, |place| place + 1);
    take(&said[from..whole], &mut told, &mut skipped);
    let last = Last { long: whole, digest: HASH.hash_one(&said[..whole]), told: told.clone(), skipped };
    locked(&LAST).insert(place.into(), last);
    take(&said[whole..], &mut told, &mut skipped); // a line that its writer has not finished, perhaps
    told.sort_by_key(|event| event.at);
    (told, skipped)
}

/// The events and the results of the tests in the log of a repository, from the oldest; and how many lines were skipped.
pub fn events_of(folder: &str, notes: &mut Notes) -> (Told, Told, Counts) {
    let home = [real(folder)];
    let mut read = |name: &str| {
        let place = join(folder, name);
        let said = notes.attempt("log", &place, newest(&place, &home)).unwrap_or_default();
        events_in(&place, &said)
    };
    let ((told, first), (tests, second)) = (read(LOGS[0]), read(LOGS[1]));
    let [lines, events, versions] = [0, 1, 2].map(|place| first[place] + second[place]);
    (told, tests, Counts { lines, events, versions })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_log_that_grows_or_is_cut_gives_what_it_has_now() {
        let line = |event: &str, second: usize| {
            format!("{{\"v\": 1, \"at\": \"2025-12-21T12:00:0{second}Z\", \"event\": \"{event}\"}}\n")
        };
        let count = |said: &str| {
            let (told, skipped) = events_in("a log of this test", said.as_bytes());
            (told.iter().map(|one| one.at % 60).collect::<Vec<_>>(), skipped)
        };
        let first = line("spec started", 2);
        assert_eq!(count(&first), (vec![2], [0; 3]));
        let half = format!("{first}{}", line("spec started", 1).trim_end());
        assert_eq!(count(&half), (vec![1, 2], [0; 3]));
        assert_eq!(count(&format!("{half}\n \nbroken\n{}", line("other", 3))), (vec![1, 2], [1, 1, 0]));
        assert_eq!(count(&line("spec checked", 5)), (vec![5], [0; 3]));
        assert_eq!(count(""), (vec![], [0; 3]));
    }
}
