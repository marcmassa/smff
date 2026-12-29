//! Commands of a project and the questions it delegates to a planner. Files and commands use base::text's
//! lossless system strings. Check declarations stay as JSON until validation, including missing and mistyped fields.
use std::ffi::OsString;
use std::path::{Path, PathBuf};
use std::process::Stdio;
use std::time::Duration;

use base::error::{Found, Trouble};
use base::json::Value;

pub use kernel::judge::{self, Judge};

mod edit;
pub mod inputs;
pub mod limits;
pub mod phase;
pub mod quality;
mod records;
pub mod run;
pub mod stacks;
pub mod turns;

pub type Name = String;
/// The entire quality_checks entry, including id, command, required, when, paths, cache, stack,
/// timeout_seconds and the planner's heavy, cores, uses, needs, group and parts. Keeping the original
/// value lets wrong distinguish missing from malformed fields and report the declaration number.
pub type Check = Value;

/// Keep the executable and all arguments available until the supervisor chooses a process group
/// or re-executes smff to start a new session. argv includes argv[0]. None inherits the working
/// directory. env is the complete child environment, including any deliberate removals.
#[derive(Debug)]
pub struct Launch {
    pub argv: Vec<OsString>,
    pub cwd: Option<PathBuf>,
    pub env: run::Environment,
    pub stdin: Stdio,
    pub stdout: Stdio,
    pub stderr: Stdio,
}

#[derive(Clone, Copy, Debug)]
pub struct Limits {
    pub memory_mib: u64,
    pub cores: u64,
    pub timeout: Option<Duration>,
}

/// Only a selector calls select. Even an unknown reach must expand the command, for the whole workspace.
#[derive(Debug, PartialEq)]
pub enum Selected {
    Skip,
    Whole { command: Vec<String> },
    Packages { command: Vec<String>, packages: Vec<String> },
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Stage {
    Delivery,
    Full,
    Phase,
}

/// A group restricts delivery or full. Execution, stacks and the cache belong to judge.root().
/// For a phase the declarations can come from the worktree that holds the spec instead.
#[derive(Debug)]
pub struct Asked {
    pub declarations: PathBuf,
    pub stage: Stage,
    pub group: Option<String>,
    pub fresh: bool,
    pub logs: Option<PathBuf>,
    pub discovered: Vec<Check>,
    /// A failed prerequisite (e.g. syntax) blocks the heavy stage even if every light check passes.
    pub ready: bool,
}

impl Asked {
    /// All the checks that `declarations` has for a stage.
    pub fn new(declarations: PathBuf, stage: Stage) -> Self {
        Self { declarations, stage, group: None, fresh: false, logs: None, discovered: vec![], ready: true }
    }
}

/// check_work reports failures by declaration id, even when several parts fail. Run-level lines (including
/// totals and warnings) have no check id. An exit without an end marker cannot establish success.
#[derive(Debug)]
pub enum Outcome {
    Check { id: String, name: String, required: bool, result: run::Result },
    Lines(Vec<String>),
}

pub trait Decides {
    /// Some(reason) for invalid declarations, None for a valid plan. Err if validation itself could not run.
    fn wrong(&self, checks: &[Check]) -> Found<Option<String>>;
    /// None means unknown changes or a full run. Some([]) means no changes. Invalid selectors are errors.
    fn select(&self, check: &Check, changed: Option<&[Name]>) -> Found<Selected>;
    /// The caller holds a slot. A child killed by a signal gives 128+signal, a resource limit 125.
    /// A deadline gives Trouble::Late, interruption of the supervisor Trouble::Stopped after cleanup.
    /// Propagate turns::spawn_session errors before interpreting any child status.
    fn supervise(&self, run: Launch, limits: &Limits) -> Found<u8>;
    /// Keep and report each result as it ends, even for skips and failures. Propagate a failed tell,
    /// a lost phase end marker or a stop. A failed prerequisite or required failure returns false.
    /// The caller has no slot, limits or session for `Stage::Phase`: this takes them, with `turns::run` of a check-worker.
    fn run(&self, judge: &Judge, asked: &Asked, tell: &mut dyn FnMut(Outcome) -> Found<()>) -> Found<bool>;
}

/// Selection needs Cargo metadata from the execution tree, even when its declarations came from another tree.
pub type Planner = for<'a> fn(&'a Path) -> Box<dyn Decides + 'a>;

/// The simple runner is used without a plan. Selectors still require the installed pace module.
pub struct Simple<'a> {
    pub worktree: &'a Path,
    pub planner: Planner,
}

impl Decides for Simple<'_> {
    fn wrong(&self, checks: &[Check]) -> Found<Option<String>> {
        let mut ids = std::collections::BTreeSet::new();
        for check in checks {
            let id = check.get("id").unwrap_or(&Value::Null);
            if !id.text().is_some_and(|s| !s.is_empty() && ids.insert(s)) {
                let id = kernel::python::str_of(id);
                return Ok(Some(format!("check identifiers must be nonempty and unique: {id}")));
            }
            if let Err(error) = run::validate(check) {
                return Ok(Some(error.to_string()));
            }
        }
        Ok(None)
    }

    fn select(&self, check: &Check, changed: Option<&[Name]>) -> Found<Selected> {
        (self.planner)(self.worktree).select(check, changed)
    }

    fn supervise(&self, run: Launch, limits: &Limits) -> Found<u8> {
        turns::supervise(run, limits)
    }

    fn run(&self, judge: &Judge, asked: &Asked, tell: &mut dyn FnMut(Outcome) -> Found<()>) -> Found<bool> {
        quality::sequential(self, judge, asked, tell)
    }
}

/// None only for another unit's command. Each gate checks the running digest against its parsed project root.
pub fn serve(command: &str, args: &[String], running: Option<&str>, planner: Planner) -> Option<Found<u8>> {
    let main = match command {
        "check-turn" => turns::main,
        "project-checks" => quality::main,
        "phase-checks" => phase::main,
        "suggest-checks" => return Some(phase::suggest(args)),
        "on-edit" => edit::main,
        _ => return None,
    };
    Some(main(args, running, planner))
}

/// The program and any probe re-entered as a worker must report the same stop to their parent.
pub fn exit_code(result: Found<u8>) -> u8 {
    match result {
        Ok(code) => code,
        Err(Trouble::Stopped(signal)) => u8::try_from(128_i32.saturating_add(signal)).unwrap_or(2),
        Err(error) => {
            use std::io::{self, Write};
            let _ = writeln!(io::stderr(), "{}", error.why());
            2
        }
    }
}

// Leave space for the failing name and the reason in Trouble::why on a long checkout path.
fn relative_error(root: &Path, error: Trouble) -> Trouble {
    use base::text::{from_os, quoted};
    match error {
        Trouble::Other(s) => Trouble::Other(s.replace(&quoted(&from_os(root.as_os_str())), ".")),
        other => other,
    }
}

/// The on-disk representation of run::Cache. The caller owns merging concurrent changes.
pub mod cache {
    use std::{
        fs::{File, TryLockError},
        os::unix::fs::MetadataExt,
        time::Duration,
    };

    use base::error::{Found, wrong};
    use base::files::{LIST, mark_of};
    use base::json::{Value, parse};
    use kernel::{
        look,
        safe_fs::{self, Name},
    };

    use crate::{Judge, inputs, judge, run::Cache};

    const CACHE: &str = ".harness/check-cache.json";

    pub(super) fn current(evidence: &Judge) -> Found<()> {
        let home = evidence.home();
        let mut now = judge::of(home, evidence.program()).map_err(|e| super::relative_error(home, e))?;
        if home != evidence.root() {
            now = now.for_worktree(evidence.root())?;
        }
        if now.kind() != evidence.kind() {
            return wrong("the installation that judges the check changed");
        }
        Ok(())
    }

    pub(super) fn valid_base(value: &Value) -> bool {
        value.dict().is_some_and(|items| items.len() == 3)
            && value.get("commit").and_then(Value::text).is_some_and(kernel::git_state::is_object_id)
            && value
                .get("command")
                .and_then(Value::list)
                .is_some_and(|cmd| !cmd.is_empty() && cmd.iter().all(|s| s.text().is_some()))
            && value.get("dirty").and_then(Value::dict).is_some_and(|entries| {
                entries
                    .iter()
                    .all(|(name, value)| !name.is_empty() && value.text().is_some_and(|s| s == "absent" || inputs::hash(s)))
            })
    }

    fn valid((name, value): &(String, Value)) -> bool {
        !name.is_empty() && (value.text().is_some_and(inputs::hash) || name.ends_with("#base") && valid_base(value))
    }

    /// Python writes this record with each other one. When it is there, reading and writing it would only take time.
    pub(super) fn touch(evidence: &Judge) -> Found<()> {
        if look::entry(&evidence.root().join(CACHE))?.is_some() { Ok(()) } else { save(evidence, &Cache::new()) }
    }

    /// Reject a damaged file as a whole and discard malformed entries individually.
    /// A failed Judge must stop the run before looking at any pass.
    pub fn load(evidence: &Judge) -> Found<Cache> {
        current(evidence)?;
        read(evidence.root(), || {})
    }

    /// Under the lock, by who asks the Judge again before it writes.
    pub(super) fn latest(evidence: &Judge) -> Found<Cache> {
        read(evidence.root(), || {})
    }

    fn read(root: &std::path::Path, after_read: impl FnOnce()) -> Found<Cache> {
        let name = Name::new(CACHE)?;
        let record = || -> Option<Cache> {
            let mark = || {
                let meta = look::entry(&root.join(CACHE)).ok()??;
                (meta.is_file() && meta.nlink() == 1 && meta.len() <= LIST).then(|| mark_of(&meta))
            };
            let before = mark()?;
            let bytes = safe_fs::read(root, &name, Some(LIST)).ok()??;
            after_read();
            if before != mark()? {
                return None;
            }
            let Value::Dict(items) = parse(std::str::from_utf8(&bytes).ok()?)? else { return None };
            Some(items.into_iter().filter(valid).collect())
        };
        Ok(record().unwrap_or_default())
    }

    // Replacement changes the cache inode. Lock the root only for each read-modify-write.
    pub(super) fn lock(j: &Judge) -> Found<File> {
        held(j, super::quality::proceed)
    }

    /// The same with another reason to give up: what was not checked is also written after a stop.
    pub(super) fn held(j: &Judge, go_on: fn() -> Found<()>) -> Found<File> {
        let f = File::options().read(true).open(j.root())?;
        for _ in 0..12000 {
            go_on()?;
            match f.try_lock() {
                Ok(()) => return Ok(f),
                Err(TryLockError::Error(e)) => return Err(e.into()),
                Err(TryLockError::WouldBlock) => std::thread::sleep(Duration::from_millis(10)),
            }
        }
        wrong("check-cache.json lock timeout")
    }

    /// Recheck the program and unfinished updates at publication, even after a successful check.
    pub fn save(evidence: &Judge, cache: &Cache) -> Found<()> {
        current(evidence)?;
        if let Err(error) = write(evidence, cache, true) {
            super::quality::warn(format!("[WARN] could not save {CACHE}: {error}"));
        }
        Ok(())
    }

    /// Read the latest disk contents even for --fresh, which starts with an empty map.
    /// Never publish other in-flight results when removing a single check.
    pub(crate) fn evict(evidence: &Judge, id: &str, report: &mut dyn FnMut(String)) -> Found<()> {
        let _guard = lock(evidence)?;
        if !matches!(look::entry(&evidence.root().join(CACHE)), Ok(Some(_))) {
            return Ok(());
        }
        let mut disk = latest(evidence)?;
        let count = disk.len();
        crate::run::forget(&mut disk, id)?;
        if disk.len() != count {
            current(evidence)?;
            if let Err(error) = write(evidence, &disk, false) {
                report(format!("[WARN] {id}: could not remove old pass from {CACHE}: {error}"));
            }
        }
        Ok(())
    }

    pub(super) fn write(evidence: &Judge, cache: &Cache, create_ignore: bool) -> Found<()> {
        super::records::write(
            evidence.root(),
            &Name::new(CACHE)?,
            &Value::Dict(cache.clone().into_iter().collect()),
            create_ignore,
        )
    }

    #[test]
    fn r4_cache_replaced_between_read_and_validation() {
        use std::fs;
        let root = crate::test_folder("cache");
        fs::create_dir(root.join(".harness")).unwrap();
        let record = root.join(CACHE);
        fs::write(&record, format!(r#"{{"ok":"{}"}}"#, "a".repeat(64))).unwrap();
        assert!(read(&root, || {}).unwrap().contains_key("ok"));
        let next = root.join("new");
        fs::write(&next, "{}").unwrap();
        let cache = read(&root, || fs::rename(next, record).unwrap()).unwrap();
        fs::remove_dir_all(root).unwrap();
        assert!(cache.is_empty());
    }
}

#[cfg(test)]
fn test_folder(name: &str) -> PathBuf {
    use std::hash::{BuildHasher, RandomState};
    let dir = std::env::temp_dir().join(format!("checks-{name}-{}", RandomState::new().hash_one(())));
    std::fs::create_dir(&dir).unwrap();
    dir
}

// Preserve both Git order and the first error when a large list is split.
fn collect_inputs(files: &[Name], collect: impl Fn(&[Name]) -> Found<inputs::Snapshot> + Sync) -> Found<inputs::Snapshot> {
    if files.len() < 512 {
        return collect(files);
    }
    let available = std::thread::available_parallelism().map_or(1, usize::from);
    let limit = std::env::var("HARNESS_CHECK_CORES").ok().and_then(|n| n.parse().ok()).unwrap_or(4);
    let workers = available.min(limit).clamp(1, 4).min(files.len() / 256);
    let width = files.len().div_ceil(workers);
    std::thread::scope(|scope| {
        let mut helpers = Vec::new();
        let mut work = files;
        while work.len() > width {
            let (left, right) = work.split_at(work.len() - width);
            let Ok(helper) = std::thread::Builder::new().spawn_scoped(scope, || collect(right)) else { break };
            helpers.push(helper);
            work = left;
        }
        let mut hashes = collect(work)?;
        for helper in helpers.into_iter().rev() {
            hashes.extend(helper.join().unwrap()?);
        }
        Ok(hashes)
    })
}

/// Streaming SHA-256 for project files. base::digest::sha256 takes a complete byte slice.
/// The caller verifies the file identity, length and timestamps on both sides of this read.
mod stream {
    use std::io::{self, Read};

    // SHA-256 initial state and round constants (FIPS 180-4, sections 5.3.3 and 4.2.2).
    const INITIAL: [u32; 8] = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    const K: [u32; 64] = [
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01,
        0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc,
        0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
        0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
        0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08,
        0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
        0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
    ];

    fn compress(state: &mut [u32; 8], block: &[u8; 64]) {
        let mut words = [0u32; 64];
        for (word, bytes) in words.iter_mut().zip(block.as_chunks::<4>().0) {
            *word = u32::from_be_bytes(*bytes);
        }
        let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut h] = *state;
        for (i, k) in K.into_iter().enumerate() {
            if i >= 16 {
                let (x, y) = (words[i - 15], words[i - 2]);
                let s0 = x.rotate_right(7) ^ x.rotate_right(18) ^ (x >> 3);
                let s1 = y.rotate_right(17) ^ y.rotate_right(19) ^ (y >> 10);
                words[i] = words[i - 16].wrapping_add(s0).wrapping_add(words[i - 7]).wrapping_add(s1);
            }

            let w = words[i];
            let choose = g ^ (e & (f ^ g));
            let majority = (a & b) | ((a | b) & c);
            let sum1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let sum0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let t = h.wrapping_add(sum1).wrapping_add(choose).wrapping_add(k).wrapping_add(w);
            (a, b, c, d, e, f, g, h) = (t.wrapping_add(sum0).wrapping_add(majority), a, b, c, d.wrapping_add(t), e, f, g);
        }
        for (slot, word) in state.iter_mut().zip([a, b, c, d, e, f, g, h]) {
            *slot = slot.wrapping_add(word);
        }
    }

    pub(super) fn digest(mut input: impl Read, len: u64) -> io::Result<String> {
        let mut state = INITIAL;
        let mut buf = vec![0; len.min(128 * 1024) as usize];
        let mut end = [0; 128];
        let mut left = len;
        while left > 0 {
            let n = left.min(buf.len() as u64) as usize;
            input.read_exact(&mut buf[..n])?;
            let (blocks, tail) = buf[..n].as_chunks::<64>();
            end[..tail.len()].copy_from_slice(tail);
            for block in blocks {
                compress(&mut state, block);
            }
            left -= n as u64;
        }
        if input.read(&mut [0])? != 0 {
            return Err(io::Error::other("file grew during hashing"));
        }
        let n = (len % 64) as usize;
        end[n] = 0x80;
        let size = if n < 56 { 64 } else { 128 };
        end[size - 8..size].copy_from_slice(&len.wrapping_mul(8).to_be_bytes());
        for block in end[..size].as_chunks::<64>().0 {
            compress(&mut state, block);
        }
        Ok(state.iter().map(|word| format!("{word:08x}")).collect())
    }
}

#[test]
fn r2_socket_is_a_known_non_file() {
    use std::os::{fd::AsRawFd, unix::net::UnixStream};
    let (stream, _peer) = UnixStream::pair().unwrap();
    let name = stream.as_raw_fd().to_string();
    let check = base::json::parse(r#"{"command":["true"],"paths":["*"]}"#).unwrap();
    let expected = base::digest::sha256(format!("[\"true\"]\0{name}\0absent").as_bytes());
    assert_eq!(inputs::input_digest(Path::new("/dev/fd"), &check, &[name]).unwrap(), Some(expected));
}
