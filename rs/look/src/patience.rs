//! Questions to disks that may not answer. A thread that waits for one is left behind, and ends with its process.
use std::sync::mpsc::{Receiver, channel};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use crate::workers::locked;

/// How long another folder than the one that is looked at has to answer.
pub(crate) const SECONDS: Duration = Duration::from_secs(2);
const AT_ONCE: usize = 8;

/// What each question gets, some at once: one that waits holds no other.
pub(crate) struct Asked<T> {
    hear: Receiver<(usize, T)>,
    answers: Vec<Option<T>>,
    pub until: Instant,
}

pub(crate) fn ask<Q: Send + 'static, T: Send + 'static>(all: Vec<Q>, work: impl Fn(Q) -> T + Send + Sync + 'static) -> Asked<T> {
    let (tell, hear) = channel();
    let count = all.len();
    let (left, work) = (Arc::new(Mutex::new(all.into_iter().enumerate())), Arc::new(work));
    for _ in 0..count.min(AT_ONCE) {
        let (left, work, tell) = (Arc::clone(&left), Arc::clone(&work), tell.clone());
        thread::spawn(move || {
            loop {
                let next = locked(&left).next();
                let Some((at, one)) = next else { return };
                if tell.send((at, work(one))).is_err() {
                    return;
                }
            }
        });
    }
    Asked { hear, answers: std::iter::repeat_with(|| None).take(count).collect(), until: Instant::now() + SECONDS }
}

impl<T> Asked<T> {
    /// The answers that came in time, each one in the place of its question.
    pub fn answers(mut self) -> Vec<Option<T>> {
        while let Ok((at, said)) = self.hear.recv_timeout(self.until.saturating_duration_since(Instant::now())) {
            self.answers[at] = Some(said);
        }
        self.answers
    }
}

/// The answer to one question, or None when it takes too long.
pub(crate) fn within<T: Send + 'static>(work: impl Fn() -> T + Send + Sync + 'static) -> Option<T> {
    ask(vec![()], move |()| work()).answers().pop().flatten()
}
