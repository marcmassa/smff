//! Admission for project reads. A reader keeps working after its place expires.
//! The next waiter wakes at the earliest deadline, without a timer thread per read.
use std::collections::HashMap;
use std::sync::{Condvar, Mutex, PoisonError};
use std::time::{Duration, Instant};

use crate::files::is_folder;
use crate::sync::locked;

pub const PATIENCE: Duration = Duration::from_secs(3);
pub const AGAIN: Duration = Duration::from_secs(1);
const ASKED: u8 = 3;

pub struct Readers {
    times: Mutex<HashMap<String, u8>>,
    new: Room,
    known: Room,
    slow: Room,
}

impl Default for Readers {
    fn default() -> Self {
        Self { times: Mutex::default(), new: Room::new(4), known: Room::new(1), slow: Room::new(1) }
    }
}

impl Readers {
    pub fn enter(&self, root: &str, slow: bool) -> Place<'_> {
        // This probe can block forever. It must precede both the lock and admission.
        let _ = is_folder(root);
        let (room, duration) = self.next(root, slow);
        room.enter(duration)
    }

    fn next(&self, root: &str, slow: bool) -> (&Room, Duration) {
        let mut times = locked(&self.times);
        let count = times.entry(root.into()).or_default();
        *count = count.saturating_add(1);
        let known = *count > ASKED;
        let room = if slow {
            &self.slow
        } else if known {
            &self.known
        } else {
            &self.new
        };
        (room, if known { AGAIN } else { PATIENCE })
    }
}

struct Room {
    deadlines: Mutex<Vec<Option<Instant>>>,
    changed: Condvar,
}

pub struct Place<'a> {
    room: &'a Room,
    index: usize,
    until: Instant,
}

impl Room {
    fn new(size: usize) -> Self {
        Self { deadlines: Mutex::new(vec![None; size]), changed: Condvar::new() }
    }

    fn enter(&self, duration: Duration) -> Place<'_> {
        let mut deadlines = locked(&self.deadlines);
        loop {
            let now = Instant::now();
            let (index, &first) = deadlines.iter().enumerate().min_by_key(|(_, end)| **end).unwrap();
            if let Some(end) = first.filter(|end| *end > now) {
                deadlines = self.changed.wait_timeout(deadlines, end - now).unwrap_or_else(PoisonError::into_inner).0;
            } else {
                let until = now + duration;
                deadlines[index] = Some(until);
                return Place { room: self, index, until };
            }
        }
    }
}

impl Drop for Place<'_> {
    fn drop(&mut self) {
        let mut deadlines = locked(&self.room.deadlines);
        // An expired place can already belong to another reader.
        if deadlines[self.index] == Some(self.until) {
            deadlines[self.index] = None;
            self.room.changed.notify_all();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::ptr::eq;

    #[test]
    fn slow_has_its_own_room_but_its_duration_still_depends_on_the_count() {
        let readers = Readers::default();
        for (slow, room, time) in [
            (false, &readers.new, PATIENCE),
            (true, &readers.slow, PATIENCE),
            (false, &readers.new, PATIENCE),
            (true, &readers.slow, AGAIN),
            (false, &readers.known, AGAIN),
        ] {
            let (which, duration) = readers.next("a", slow);
            assert!(eq(which, room));
            assert_eq!(duration, time);
        }
        assert!(eq(readers.next("b", false).0, &readers.new));
    }

    #[test]
    fn waiting_ends_when_the_reader_finishes_or_expires_only_once() {
        let room = Room::new(1);
        let held = room.enter(Duration::from_millis(30));
        let next = room.enter(PATIENCE);
        assert!(Instant::now() >= held.until);
        drop(held);
        assert_eq!(*locked(&room.deadlines), [Some(next.until)]);
        drop(next);
        assert_eq!(*locked(&room.deadlines), [None]);
    }
}
