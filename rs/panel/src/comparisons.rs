//! A result belongs to the project as it was when the comparison started.
use std::collections::{BTreeMap, HashMap};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex, OnceLock};

use crate::framework::Origin;

#[derive(Default)]
pub(super) struct Source {
    found: OnceLock<Option<Mutex<Origin>>>,
    stopped: Arc<AtomicBool>,
}

impl Source {
    pub fn get(&self, started: &str) -> Option<&Mutex<Origin>> {
        self.found
            .get_or_init(|| {
                let mut origin = Origin::of(started)?;
                origin.stopped = Arc::clone(&self.stopped);
                Some(Mutex::new(origin))
            })
            .as_ref()
    }

    pub fn stop(&self) {
        self.stopped.store(true, Ordering::Release);
    }
}

#[derive(Default)]
pub(super) struct Comparisons {
    turns: HashMap<String, u64>,
    pub results: BTreeMap<String, String>,
}

impl Comparisons {
    pub fn turn(&self, root: &str) -> u64 {
        self.turns.get(root).copied().unwrap_or(0)
    }

    pub fn publish(&mut self, root: String, turn: u64, state: String) {
        if self.turn(&root) == turn {
            self.results.insert(root, state);
        }
    }

    pub fn changed(&mut self, root: &str) {
        *self.turns.entry(root.to_owned()).or_default() += 1;
        self.results.remove(root);
    }
}

#[cfg(test)]
#[path = "../tests/unit/comparisons.rs"]
mod tests;
