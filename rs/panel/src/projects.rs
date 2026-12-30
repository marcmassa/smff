//! What the page is given. A project is read again only when its stamp is another, and in a thread of its own: one that is slow
//! is given as it was, with the time of that in `late`, or as one that is being `reading`, and holds no other.
use std::collections::{BTreeMap, HashMap, HashSet};
use std::sync::{Arc, Condvar, Mutex, PoisonError};
use std::thread::{self, JoinHandle};
use std::time::{Duration, Instant};

use crate::clock::now;
#[path = "comparisons.rs"]
mod comparisons;
use crate::files::base_name;
use crate::framework::{NO_ORIGIN, Origin};
use crate::list;
use crate::raw::{Raw, Verifications};
use crate::read::{look, read, stamp};
use crate::readers::{AGAIN, PATIENCE, Readers};
use crate::sync::{guarded, locked};
use crate::text::clean;
use crate::trouble::Found;
use comparisons::{Comparisons, Source};

/// A question so soon after `/data` takes what that one read.
const FRESH: Duration = Duration::from_secs(2);

/// What is worked out of a project once for each time that its verifications or its stamp change, as JSON.
#[derive(Clone, Debug)]
pub struct Told {
    pub waiting: Vec<crate::moments::Waiting>,
    pub moments: String,
    pub past: u32,
    pub marks: crate::json::Value,
}

/// What was read of a project, and what was worked out of it.
#[derive(Clone)]
pub struct Read {
    pub raw: Arc<Raw>,
    told: Arc<Mutex<Option<(Verifications, Told)>>>,
}

impl Read {
    /// What `work` gives, unless it did with the same verifications: nothing else that it comes from changes.
    pub fn told(&self, work: impl FnOnce(&Raw) -> Told) -> Told {
        let mut told = locked(&self.told);
        if let Some((_, found)) = told.as_ref().filter(|(by, _)| *by == self.raw.verifications) {
            return found.clone();
        }
        let found = work(&self.raw);
        *told = Some((self.raw.verifications.clone(), found.clone()));
        found
    }
}

struct Known {
    stamp: u64,
    read: Read,
    /// When to try again what could not be read.
    again: Instant,
}

struct Shown {
    said: Result<Read, String>,
    at: i64,
    took: Duration,
}

/// A thread that reads a project, and until when an answer waits for it.
#[derive(Clone, Copy)]
struct Reader {
    number: u64,
    until: Instant,
}

#[derive(Default)]
struct Held {
    known: HashMap<String, Known>,
    shown: HashMap<String, Shown>,
    reading: HashMap<String, Reader>,
    /// How far each project is from the release, as JSON.
    framework: Comparisons,
    readers: u64,
    told: Option<Instant>,
}

/// A project of an answer.
pub struct One {
    pub root: String,
    pub name: String,
    /// None: it is being read for the first time, or it could not be.
    pub read: Option<Read>,
    pub why: Option<String>,
    /// It is given as it was then.
    pub late: Option<i64>,
    pub is_reading: bool,
}

#[derive(Default)]
struct Wake {
    asked: bool,
    stopped: bool,
}

pub struct Projects {
    pub(crate) started: String,
    source: Source,
    held: Mutex<Held>,
    ended: Condvar,
    rooms: Readers,
    wake: Mutex<Wake>,
    woken: Condvar,
    comparing: Mutex<Option<JoinHandle<()>>>,
}

impl Projects {
    pub(crate) fn idle(started: &str) -> Arc<Self> {
        Arc::new(Projects {
            started: started.into(),
            source: Source::default(),
            held: Mutex::default(),
            ended: Condvar::new(),
            rooms: Readers::default(),
            wake: Mutex::default(),
            woken: Condvar::new(),
            comparing: Mutex::default(),
        })
    }

    pub fn new(started: &str) -> std::io::Result<Arc<Self>> {
        let found = Self::idle(started);
        let own = Arc::clone(&found);
        *locked(&found.comparing) = Some(thread::Builder::new().name("compare".into()).spawn(move || own.compare())?);
        Ok(found)
    }

    /// Ends the commands that run, and waits for the rest: nothing is left behind.
    pub fn stop(&self) {
        locked(&self.wake).stopped = true;
        self.source.stop();
        crate::panel_git::stop();
        self.woken.notify_all();
        if let Some(comparing) = locked(&self.comparing).take() {
            let _ = crate::sync::within("", 5, move || comparing.join()); // a fault there was already said
        }
    }

    /// The folders of the list.
    pub fn roots(&self) -> Found<Vec<String>> {
        list::projects(&self.started)
    }

    pub(crate) fn origin(&self) -> Option<&Mutex<Origin>> {
        self.source.get(&self.started)
    }

    pub(crate) fn revision(&self, root: &str) -> u64 {
        locked(&self.held).framework.turn(root)
    }

    /// The action completed. Drop both the old answer and any comparison already in progress.
    pub fn changed(&self, root: &str) {
        locked(&self.held).framework.changed(root);
        locked(&self.wake).asked = true;
        self.woken.notify_all();
    }

    /// Compares the framework of each project, apart: the first time it makes a release, which takes some seconds.
    fn compare(&self) {
        let origin = self.origin();
        loop {
            let waiting = locked(&self.wake);
            let mut wake =
                self.woken.wait_while(waiting, |wake| !wake.asked && !wake.stopped).unwrap_or_else(PoisonError::into_inner);
            if wake.stopped {
                return;
            }
            wake.asked = false;
            drop(wake);
            if let Some(origin) = origin {
                let _ = guarded(|| locked(origin).renew()); // each project says why it could not be made
            }
            let mut roots: Vec<String> = locked(&self.held).known.keys().cloned().collect();
            roots.sort_unstable();
            for root in roots {
                if locked(&self.wake).stopped {
                    return;
                }
                let turn = locked(&self.held).framework.turn(&root);
                let state = match origin {
                    None => NO_ORIGIN.into(),
                    Some(origin) => {
                        guarded(|| crate::json::Json::to_json(&locked(origin).state(&root))).unwrap_or_else(|_| "null".into())
                    }
                };
                locked(&self.held).framework.publish(root, turn, state);
            }
        }
    }

    fn raw(&self, root: &str) -> Read {
        let (stamp, began) = (stamp(root), Instant::now());
        let known = locked(&self.held).known.get(root).map(|known| (known.stamp, known.read.clone(), known.again));
        if let Some((_, read, _)) = known.filter(|(before, read, again)| *before == stamp && !(read.raw.retry && began > *again))
        {
            return Read { raw: Arc::new(look(&read.raw)), told: read.told };
        }
        let read = Read { raw: Arc::new(read(root)), told: Arc::default() };
        let again = Instant::now() + 10 * began.elapsed(); // a slow one that fails never holds the others
        locked(&self.held).known.insert(root.into(), Known { stamp, read: read.clone(), again });
        read
    }

    fn read(&self, root: &str, slow: bool) {
        let place = self.rooms.enter(root, slow);
        let (at, began) = (now(), Instant::now());
        let said = guarded(|| self.raw(root));
        drop(place);
        let mut held = locked(&self.held);
        held.shown.insert(root.into(), Shown { said, at, took: began.elapsed() });
        held.reading.remove(root);
        self.ended.notify_all();
    }

    /// A thread for each project that is to be read now, and those that already read one.
    fn begin(self: &Arc<Self>, roots: &[String], again: bool) -> Vec<Option<Reader>> {
        let mut held = locked(&self.held);
        let held = &mut *held;
        let listed: HashSet<&String> = roots.iter().collect();
        held.known.retain(|root, _| listed.contains(root));
        held.shown.retain(|root, _| listed.contains(root));
        let again = again || held.told.is_none_or(|told| told.elapsed() > FRESH);
        for root in roots {
            if held.reading.contains_key(root) || !again && held.shown.contains_key(root) {
                continue;
            }
            let slow = held.shown.get(root).is_some_and(|shown| shown.took > PATIENCE);
            held.readers += 1;
            let reader = Reader { number: held.readers, until: Instant::now() + if slow { AGAIN } else { PATIENCE } };
            let (own, folder) = (Arc::clone(self), root.clone());
            if thread::Builder::new().name("read".into()).spawn(move || own.read(&folder, slow)).is_ok() {
                held.reading.insert(root.clone(), reader);
            }
        }
        roots.iter().map(|root| held.reading.get(root).copied()).collect()
    }

    /// Each project, read now unless it already was.
    pub fn each(self: &Arc<Self>, again: bool) -> Found<Vec<One>> {
        let roots = self.roots()?;
        let readers = self.begin(&roots, again);
        let one = |(root, reader): (String, Option<Reader>)| {
            let mut held = locked(&self.held);
            let reads =
                |held: &Held| reader.is_some_and(|own| held.reading.get(&root).is_some_and(|one| one.number == own.number));
            if let Some(reader) = reader {
                let wait = reader.until.saturating_duration_since(Instant::now());
                held = self.ended.wait_timeout_while(held, wait, |held| reads(held)).unwrap_or_else(PoisonError::into_inner).0;
            }
            let (late, shown) = (reads(&held), held.shown.get(&root));
            let (read, why) = match shown.map(|shown| &shown.said) {
                Some(Ok(read)) => (Some(read.clone()), None),
                Some(Err(why)) => (None, Some(why.clone())),
                None => (None, None),
            };
            let at = shown.map(|shown| shown.at).filter(|_| late);
            One { name: clean(base_name(&root)), read, why, late: at, is_reading: late && at.is_none(), root }
        };
        Ok(roots.into_iter().zip(readers).map(one).collect())
    }

    /// `/data` was given: the comparison goes on, and a question just after takes what it read.
    pub fn given(&self) {
        locked(&self.held).told = Some(Instant::now());
        locked(&self.wake).asked = true;
        self.woken.notify_all();
    }

    pub fn known(&self, root: &str) -> Option<Read> {
        locked(&self.held).known.get(root).map(|known| known.read.clone())
    }

    /// These projects and their copies, where no program is taken from.
    pub(crate) fn excluded<'a>(&self, roots: impl IntoIterator<Item = &'a String>) -> crate::bridge::Excluded {
        let copies = |read: Read| read.raw.worktrees.iter().map(|one| one.path.clone()).chain([read.raw.root.clone()]).collect();
        crate::bridge::for_roots(roots, |root| self.known(root).map(copies).unwrap_or_default(), &[])
    }

    pub(crate) fn cached_roots(&self) -> Vec<String> {
        let held = locked(&self.held);
        held.shown.keys().chain(held.reading.keys().filter(|root| !held.shown.contains_key(*root))).cloned().collect()
    }

    /// How far each project is from the release.
    pub fn framework(&self) -> BTreeMap<String, String> {
        locked(&self.held).framework.results.clone()
    }
}
