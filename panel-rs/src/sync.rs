//! Locks, and work that is done side by side.
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::sync::{Condvar, Mutex, MutexGuard, PoisonError};
use std::thread;

/// What a lock holds, also after a thread that held it failed: each change under a lock here is whole by itself.
pub fn locked<T>(lock: &Mutex<T>) -> MutexGuard<'_, T> {
    lock.lock().unwrap_or_else(PoisonError::into_inner)
}

/// Room for so many at once.
pub struct Room {
    left: Mutex<usize>,
    free: Condvar,
}

pub struct Place<'a>(&'a Room);

impl Room {
    pub const fn new(size: usize) -> Self {
        Room { left: Mutex::new(size), free: Condvar::new() }
    }

    pub fn enter(&self) -> Place<'_> {
        let left = self.free.wait_while(locked(&self.left), |left| *left == 0);
        *left.unwrap_or_else(PoisonError::into_inner) -= 1;
        Place(self)
    }
}

impl Drop for Place<'_> {
    fn drop(&mut self) {
        *locked(&self.0.left) += 1;
        self.0.free.notify_one();
    }
}

/// What `work` gives of each one, in their order, each in a thread of its own.
pub fn each<T: Sync, R: Send>(items: &[T], work: impl Fn(&T) -> R + Sync) -> Vec<R> {
    if let [one] = items {
        return vec![work(one)];
    }
    let work = &work;
    thread::scope(|scope| {
        let workers: Vec<_> = items.iter().map(|item| scope.spawn(move || work(item))).collect();
        workers.into_iter().map(|worker| worker.join().unwrap_or_else(|failed| std::panic::resume_unwind(failed))).collect()
    })
}

/// What `work` gives, or what it said when it failed: a fault of the panel in one project hides no other.
pub fn guarded<T>(work: impl FnOnce() -> T) -> Result<T, String> {
    catch_unwind(AssertUnwindSafe(work)).map_err(|failed| {
        let said = failed.downcast_ref::<String>().cloned();
        said.or_else(|| failed.downcast_ref::<&str>().map(|said| said.to_string())).unwrap_or_else(|| "it failed".into())
    })
}
