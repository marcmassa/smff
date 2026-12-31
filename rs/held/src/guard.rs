//! The guard: a second process, which ends an order or a talk when who follows it is killed, or is suspended when the CLI must end.
//!
//! It is told what runs by a socket, and the end of that socket is the death of the other one. A pipe has one byte: who reads it writes
//! the end, so none is written twice.
use std::fs::File;
use std::io::{ErrorKind, PipeReader, Read, Write, pipe};
use std::os::fd::{AsFd, AsRawFd, BorrowedFd, OwnedFd};
use std::os::unix::net::UnixStream;
use std::process::{Child, Command, Stdio};
use std::time::Duration;

use base::error::{Found, wrong};
use base::json::{Json, Value, parse_bytes};
use base::text::path;
use kernel::git_state;
use rustix::event::{PollFd, PollFlags, Timespec, poll};
use rustix::io::{dup, ioctl_fionread};
use rustix::process::setsid;
use rustix::stdio::{dup2_stderr, dup2_stdin, dup2_stdout};
use rustix::time::{ClockId, clock_gettime};

use crate::place::{Id, Kind, Place};
use crate::processes::{CLEAN, LAST, Tree};
use crate::record::{dict, named, number, of, seconds, word};
use crate::steps::{GUARD, listen};
use crate::sys;
use crate::turn::Turn;

/// One that goes on while the computer sleeps.
#[cfg(target_os = "linux")]
const CLOCK: ClockId = ClockId::Boottime;
#[cfg(not(target_os = "linux"))]
const CLOCK: ClockId = ClockId::Monotonic;
/// What the guard needs to begin, and who follows the order to tell it the end.
const WAIT: Duration = Duration::from_secs(10);
/// Seconds that who follows an order has to end it before the guard does.
const LATE: f64 = (CLEAN.as_secs() + LAST.as_secs() + 6) as f64;
/// Between two looks at the time.
const LOOK: f64 = 1.0;

/// Seconds, the same for both processes.
pub fn clock() -> f64 {
    let now = clock_gettime(CLOCK);
    now.tv_sec as f64 + now.tv_nsec as f64 / 1e9
}

/// Which of these has something to say, or closed. None: a signal came, or nothing did in this time.
pub fn ready<const N: usize>(from: [Option<(BorrowedFd, PollFlags)>; N], seconds: f64) -> [bool; N] {
    let mut polled: Vec<PollFd> = from.iter().flatten().map(|(one, flags)| PollFd::from_borrowed_fd(*one, *flags)).collect();
    let time = Timespec { tv_sec: seconds as i64, tv_nsec: (seconds.fract() * 1e9) as _ };
    let mut found = [false; N];
    if poll(&mut polled, Some(&time)).is_err() {
        std::thread::sleep(Duration::from_millis(5)); // an error that stays does not keep the processor busy
        return found;
    }
    let mut polled = polled.iter();
    for (one, found) in from.iter().zip(&mut found) {
        *found = one.is_some() && polled.next().is_some_and(|one| !one.revents().is_empty());
    }
    found
}

/// Takes what is there. None when it closed; nothing when there is nothing now.
pub fn take(from: &OwnedFd) -> Option<Vec<u8>> {
    let mut part = vec![0; 1 << 16];
    match rustix::io::read(from, &mut part) {
        Ok(0) => None,
        Ok(size) => {
            part.truncate(size);
            Some(part)
        }
        Err(error) if matches!(error.kind(), ErrorKind::WouldBlock | ErrorKind::Interrupted) => Some(Vec::new()),
        Err(_) => None,
    }
}

/// It is read each time: macOS does not say that a pipe with a name closed.
pub fn closed(panel: Option<&OwnedFd>) -> bool {
    panel.is_some_and(|panel| take(panel).is_none())
}

/// The CLI in a record.
pub fn noted(pid: i32, start: i64) -> Value {
    dict([("pid", Value::Int(pid.into())), ("since", word(git_state::moment(start)))])
}

/// The CLI in a record, as it was noted.
pub fn child(said: &Value) -> (Option<i32>, Option<i64>) {
    (said.get("pid").and_then(number), of(said, "since").text().and_then(seconds))
}

/// Why the guard ends what it watches.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Cause {
    /// Who followed it was killed.
    Cut,
    Limit,
    Panel,
}

/// What the guard has to end.
pub struct Over {
    pub cause: Cause,
    /// Whether the end is for the guard to write.
    pub mine: bool,
    pub child: Option<(i32, i64)>,
    pub tree: Tree,
}

fn taken(token: &mut impl Read) -> bool {
    matches!(token.read(&mut [0]), Ok(1))
}

pub struct Guard {
    child: Child,
    tell: UnixStream,
    token: PipeReader,
    told: String,
    pending: Vec<u8>,
}

impl Guard {
    /// Once this gives one, the guard is there, and it has the turn and what it must know. `limit`: by `clock`.
    /// `more`: what this needs to write the end.
    pub fn begin<K: Kind>(
        place: &Place<K>,
        id: &Id,
        limit: f64,
        more: Value,
        turn: &Turn,
        panel: Option<&OwnedFd>,
    ) -> Found<Self> {
        let (mut tell, hear) = UnixStream::pair()?;
        let (token, mut once) = pipe()?;
        once.write_all(b".")?;
        drop(once);
        let given = sys(dup(&token))?; // open for what is started now, and only for that
        let mut command = Command::new(std::env::current_exe()?);
        command.args([K::NAME, GUARD, id.as_str()]).stdin(OwnedFd::from(hear)).stdout(turn.as_fd().try_clone_to_owned()?);
        command.stderr(panel.map_or_else(|| Ok(Stdio::null()), |panel| panel.try_clone().map(Stdio::from))?);
        let mut child = command.spawn()?;
        drop(command); // it has the other end of the socket
        let plan = dict([
            ("common", named(place.common())),
            ("id", word(id.as_str())),
            ("limit", Value::Float(limit)),
            ("token", Value::Int(given.as_raw_fd().into())),
            ("panel", Value::Bool(panel.is_some())),
            ("more", more),
        ]);
        let mut begin = || -> std::io::Result<()> {
            tell.set_write_timeout(Some(WAIT))?;
            tell.set_read_timeout(Some(WAIT))?;
            tell.write_all(format!("{}\n", plan.to_json()).as_bytes())?;
            tell.read_exact(&mut [0])?;
            tell.set_nonblocking(true)
        };
        if let Err(error) = begin() {
            let _ = child.kill(); // it is not collected yet, so its number is its own
            let _ = child.wait();
            return wrong(format!("who ends it if this process is killed does not begin: {}", base::error::words(&error)));
        }
        Ok(Self { child, tell, token, told: String::new(), pending: Vec::new() })
    }

    /// Tells what runs. It never waits: one that does not listen now hears the last of it later. An error when the guard is not there.
    pub fn tell(&mut self, tree: &Tree) -> Found<()> {
        self.flush()?;
        if self.pending.is_empty() {
            let seen = tree.seen.iter().map(|(pid, start)| (pid.to_string(), Value::Int(*start))).collect();
            let child = tree.child.map_or(Value::Null, |pid| Value::Int(pid.into()));
            let said = format!("{}\n", dict([("child", child), ("seen", Value::Dict(seen))]).to_json());
            if said != self.told {
                self.pending = said.clone().into_bytes();
                self.told = said;
            }
        }
        self.flush()
    }

    fn flush(&mut self) -> Found<()> {
        while !self.pending.is_empty() {
            match self.tell.write(&self.pending) {
                Ok(size) => drop(self.pending.drain(..size)),
                Err(error) if error.kind() == ErrorKind::WouldBlock => break,
                Err(error) if error.kind() == ErrorKind::Interrupted => (),
                Err(error) => return Err(error.into()),
            }
        }
        Ok(())
    }

    pub fn told(&self) -> bool {
        self.pending.is_empty()
    }

    /// Whether nobody took yet to write the end.
    pub fn waits(&self) -> bool {
        ioctl_fionread(&self.token) == Ok(1)
    }

    /// Whether the end is for this process to write.
    pub fn mine(&mut self) -> bool {
        taken(&mut self.token)
    }

    /// Waits until the guard is not there. `over`: the end is written, and it has nothing to do.
    pub fn close(mut self, over: bool) {
        if over && self.tell.set_nonblocking(false).is_ok() {
            self.pending.extend(b"null\n");
            let _ = self.tell.write_all(&self.pending); // without it, it looks for what is left, and leaves the end as it is
        }
        drop(self.tell);
        let _ = self.child.wait();
    }
}

#[derive(Default)]
struct Told {
    child: Option<i32>,
    seen: Vec<(i32, i64)>,
}

impl Told {
    fn read(said: &Value) -> Option<Self> {
        let seen = said.get("seen")?.dict()?.iter().map(|(pid, start)| {
            let Value::Int(start) = start else { return None };
            Some((pid.parse().ok()?, *start))
        });
        Some(Self { child: said.get("child").and_then(number), seen: seen.collect::<Option<_>>()? })
    }
}

struct Plan<K> {
    place: Place<K>,
    id: Id,
    limit: f64,
    token: File,
    panel: bool,
}

impl<K: Kind> Plan<K> {
    fn read(said: &Value) -> Found<Self> {
        let text = |name: &str| of(said, name).text().unwrap_or_default();
        let (Some(Value::Float(limit)), Some(Value::Int(token))) = (said.get("limit"), said.get("token")) else {
            return wrong("the guard was not told what to do");
        };
        Ok(Self {
            place: Place::required(&path(text("common")))?,
            id: Id::of::<K>(text("id"))?,
            limit: *limit,
            token: File::open(format!("/dev/fd/{token}"))?,
            panel: of(said, "panel").is_true(),
        })
    }

    fn tree(&self, told: &Told) -> Tree {
        let mut tree = Tree::new(None, &self.id, self.place.common());
        tree.child = told.child;
        tree.seen = told.seen.iter().copied().collect();
        tree
    }
}

/// The step that is the guard. Its input is where it is told, its output the turn, and its errors the pipe of the panel.
/// `finish`: ends all, writes it by the place, the name and `more`, and says whether nothing is left.
pub fn guard<K: Kind>(finish: impl FnOnce(Place<K>, &Id, &Value, Over) -> Found<bool>) -> Found<u8> {
    let hear = std::io::stdin().as_fd().try_clone_to_owned()?;
    let turn = Turn::given(std::io::stdout().as_fd().try_clone_to_owned()?);
    let panel = std::io::stderr().as_fd().try_clone_to_owned()?;
    let nothing = File::options().read(true).write(true).open("/dev/null")?;
    sys(dup2_stdin(&nothing).and_then(|()| dup2_stdout(&nothing)).and_then(|()| dup2_stderr(&nothing)))?;
    sys(setsid())?;
    let _signals = listen()?; // they are for who follows it

    let mut rest = Vec::new();
    let mut lines = |hear: &OwnedFd| -> Option<Vec<Value>> {
        rest.extend(take(hear)?);
        let mut found = Vec::new();
        while let Some(end) = rest.iter().position(|byte| *byte == b'\n') {
            found.extend(parse_bytes(&rest.drain(..=end).collect::<Vec<u8>>()));
        }
        Some(found)
    };
    let (mut plan, more) = loop {
        let Some(said) = lines(&hear) else { return Ok(2) };
        if let Some(said) = said.first() {
            break (Plan::read(said)?, of(said, "more").clone());
        }
    };
    let mut hear = UnixStream::from(hear);
    hear.write_all(b".")?;
    let hear = OwnedFd::from(hear);

    let (mut panel, mut told, mut over) = (plan.panel.then_some(panel), Told::default(), false);
    let mut due: Option<(Cause, f64)> = None;
    let (mine, cause) = loop {
        let open = PollFlags::IN;
        let [says, _] = ready([Some((hear.as_fd(), open)), panel.as_ref().map(|panel| (panel.as_fd(), open))], LOOK);
        if closed(panel.as_ref()) {
            panel = None;
            due = due.or(Some((Cause::Panel, clock() + LATE)));
        }
        if clock() >= plan.limit {
            due = due.or(Some((Cause::Limit, clock() + LATE))); // from when it is seen: the computer can have slept
        }
        if says {
            let Some(said) = lines(&hear) else { break (taken(&mut plan.token), Cause::Cut) };
            for one in said {
                over |= one == Value::Null;
                told = Told::read(&one).unwrap_or(told);
            }
        }
        // What ended, who follows it says how.
        if let Some((cause, at)) = due
            && !over
            && clock() >= at
            && plan.tree(&told).runs()
            && taken(&mut plan.token)
        {
            break (true, cause);
        }
    };
    if over {
        return Ok(0);
    }
    let child = told.child.and_then(|pid| told.seen.iter().find(|(one, _)| *one == pid)).copied();
    let over = Over { cause, mine, child, tree: plan.tree(&told) };
    if finish(plan.place, &plan.id, &more, over)? {
        turn.free()?; // what may still run keeps the folder
    }
    Ok(0)
}
