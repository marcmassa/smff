//! One queue for all worktrees. Only the drain takes drain.lock. Enqueuers and the drain
//! take state.lock for a short read or replacement, never for a candidate or its check.
use std::collections::{HashMap, HashSet};
use std::fs::File;
use std::io::Write;
use std::os::unix::fs::MetadataExt;
use std::path::Path;
use std::time::Duration;

use base::error::{Found, Trouble, wrong};
use base::files::LIST;
use base::json::{Value, parse_bytes};
use base::text::{decoded, from_os, path, squeezed};
use kernel::events::Listener;
use kernel::git_state::{Env, git_as, is_object_id, repository};
use kernel::judge::{Judge, Kind};
use kernel::look;
use kernel::python::str_of;
use kernel::safe_fs::{self, Name};

use crate::candidate::{self, Failure};
use crate::tree::{commit_of, home};
use crate::verify::{self, Caller, INSTALLATION, RESULTS, kept, kind_name, proceed, render};

#[path = "verify_cli.rs"]
mod cli;
pub(crate) use cli::main;

const QUEUE: &str = "queue.json";

fn field<'a>(item: &'a Value, key: &str) -> Option<&'a str> {
    item.get(key)?.text()
}

/// A damaged result grants no hit. A damaged queue is different: writing an empty
/// list over it could lose the only record that a commit still needs a check.
fn read(place: &Path) -> Found<Vec<Value>> {
    let bytes = safe_fs::read(place, &Name::new(QUEUE)?, Some(LIST)).map_err(|why| Trouble::Other(format!("{QUEUE}: {why}")))?;
    let Some(bytes) = bytes else { return Ok(Vec::new()) };
    let valid = |item: &Value| {
        field(item, "commit").is_some_and(is_object_id) && matches!(item.get("root"), None | Some(Value::Null | Value::Text(_)))
    };
    if let Some(Value::List(items)) = parse_bytes(&bytes)
        && items.iter().all(valid)
    {
        return Ok(items);
    }
    let file = place.join(QUEUE);
    wrong(format!(
        "{} is not a queue of commits. Please move it away, then queue again what is still needed with verify --queue <commit>",
        file.display()
    ))
}

fn write(place: &Path, items: Vec<Value>) -> Found<()> {
    let mut text = String::new();
    render(&Value::List(items), 1, &mut text);
    text.push('\n');
    if text.len() as u64 > LIST {
        return wrong(format!("{QUEUE} would be larger than {LIST} bytes"));
    }
    proceed()?;
    safe_fs::replace(place, &Name::new(QUEUE)?, text.as_bytes()).map_err(|why| Trouble::Other(format!("{QUEUE}: {why}")))
}

fn alias(file: &Path) -> Trouble {
    Trouble::Other(format!("{} is a link to another file. When verification is idle, delete that file", file.display()))
}

fn lock(place: &Path, name: &str, wait: Option<Duration>) -> Found<Option<File>> {
    verify::lock(place, name, wait).map_err(|why| {
        let file = place.join(name);
        if matches!(look::entry(&file), Ok(Some(meta)) if meta.is_symlink()) { alias(&file) } else { why }
    })
}

/// A hook that cannot take the turn within a second leaves the exact object id to its worker.
fn enqueue(caller: &Caller, place: &Path, commit: &str, hook: bool) -> Found<bool> {
    let Some(_turn) = lock(place, "state.lock", hook.then_some(Duration::from_secs(1)))? else { return Ok(false) };
    caller.again()?;
    let mut items = read(place)?;
    if !items.iter().any(|item| field(item, "commit") == Some(commit)) {
        items.push(Value::Dict(vec![
            ("commit".into(), Value::Text(commit.into())),
            ("root".into(), Value::Text(from_os(caller.root().as_os_str()))),
        ]));
    }
    write(place, items)?;
    Ok(true)
}

// Always subtract from the live queue, including when the last snapshot was empty.
fn remove(caller: &Caller, place: &Path, done: &HashSet<&str>) -> Found<()> {
    let _turn = lock(place, "state.lock", None)?;
    caller.again()?;
    let mut items = read(place)?;
    items.retain(|item| !done.contains(field(item, "commit").unwrap()));
    write(place, items)
}

fn results(place: &Path) -> Found<Option<Value>> {
    kept(place, RESULTS).map_err(|why| Trouble::Other(format!("{RESULTS}: {why}")))
}

/// A row from Python without a judge belongs to the kind of its commit.
/// Status and the queue only use exact commit hits.
fn record<'a>(data: &'a Option<Value>, judge: &Judge, commit: &str) -> Option<&'a Value> {
    let row = data.as_ref()?.get(commit)?;
    if row.get("judge").is_some_and(|who| who.text() != Some(kind_name(judge.kind())))
        || !crate::integrate::program(row, judge, false)
        || !matches!(field(row, "result"), Some("pass" | "fail" | "zones"))
    {
        return None;
    }
    Some(row)
}

fn attribution(out: &mut dyn Write, prefix: &str, judge: &Judge, row: &Value) -> Found<()> {
    if judge.kind() == Kind::Installation {
        let who =
            field(row, "program").map_or_else(|| "a program that it does not name".into(), |id| format!("the program {id}"));
        writeln!(out, "[INFO] {prefix}{INSTALLATION} {who}")?;
    }
    Ok(())
}

fn report(id: &str, row: &Value, out: &mut dyn Write) -> Found<u8> {
    let passed = field(row, "result") == Some("pass");
    let mark = if passed { "PASS" } else { "FAIL" };
    let show = |name| row.get(name).map_or_else(|| "?".into(), str_of);
    writeln!(out, "[{mark}] {} verified {}: log {}", &id[..12], show("finished"), show("log"))?;
    Ok(u8::from(!passed))
}

fn status(caller: &Caller, rev: &str, out: &mut dyn Write) -> Found<u8> {
    let root = caller.root();
    let commit = commit_of(root, rev)?;
    if let Some(id) = &commit {
        let candidate = candidate::of(root, id)?;
        caller.again()?;
        if let Some(row) =
            record(&results(&home(root)?)?, &candidate.judge, id).filter(|row| field(row, "result") != Some("zones"))
        {
            attribution(out, "", &candidate.judge, row)?;
            return report(id, row, out);
        }
    }
    writeln!(out, "[NONE] {} has no full verification", commit.as_ref().map_or(rev, |id| &id[..12]))?;
    Ok(3)
}

fn has_check(root: &Path) -> Found<bool> {
    let check = root.join("check.sh");
    match look::seen(&check)? {
        None => Ok(false),
        Some(meta) if meta.is_file() => Ok(true),
        Some(_) => wrong(format!("{} is not a regular file", check.display())),
    }
}

/// A worktree may have gone since it queued. Borrow the current installation first,
/// then the main one. Never take a start from an unrelated checkout in queue.json.
fn source(caller: &Caller, running: &str, item: &Value) -> Found<Caller> {
    let root = caller.root();
    let mut folder = field(item, "root").filter(|s| !s.is_empty()).map_or_else(|| root.to_owned(), path);
    if !has_check(&folder)? {
        folder = if has_check(root)? { root.to_owned() } else { repository(root, None)? };
    }
    Caller::new(root, running, &folder)
}

struct Pending<'a> {
    id: &'a str,
    from: Caller,
}

struct Drain<'a> {
    caller: &'a Caller,
    place: &'a Path,
    running: &'a str,
    listeners: &'a [&'a dyn Listener],
    out: &'a mut dyn Write,
    code: u8,
    warned: HashMap<String, bool>,
    aside: HashSet<String>,
}

impl Drain<'_> {
    // Both looks, including the one after unlock, ignore the same ids. Only
    // this drain does so. remove() still reads the complete live queue.
    fn snapshot(&self) -> Found<Vec<Value>> {
        let _turn = lock(self.place, "state.lock", None)?;
        let mut items = read(self.place)?;
        items.retain(|item| !self.aside.contains(field(item, "commit").unwrap()));
        Ok(items)
    }

    // A failed comparison can hide a missing parent on either side or both.
    // Diagnose each history once. This cache can never authorize a skip.
    fn warned(&mut self, id: &str, code: i32) -> Found<bool> {
        if let Some(&known) = self.warned.get(id) {
            return Ok(known);
        }
        proceed()?;
        let history = git_as(Env::Place, self.caller.root(), &["rev-list", "--quiet", id], None, None)?;
        if !history.well() {
            let why = squeezed(&decoded(&history.errors));
            writeln!(self.out, "[WARN] git merge-base --is-ancestor exited {code}. Cannot read history of {id}: {why}")?;
        }
        self.warned.insert(id.to_owned(), !history.well());
        Ok(!history.well())
    }

    fn ancestor(&mut self, id: &str, other: &str) -> Found<bool> {
        proceed()?;
        let root = self.caller.root();
        let answer = git_as(Env::Place, root, &["merge-base", "--is-ancestor", id, other], None, None)?;
        match answer.code {
            0 => return Ok(true),
            1 if answer.errors.is_empty() => (),
            // An older Git ends with 1 too if it cannot read a parent.
            code => {
                let left = self.warned(id, code)?;
                let right = self.warned(other, code)?;
                if !left && !right && code != 1 {
                    let why = squeezed(&decoded(&answer.errors));
                    writeln!(self.out, "[WARN] git merge-base --is-ancestor {id} {other} exited {code}: {why}")?;
                    self.warned.insert(id.to_owned(), true);
                }
            }
        }
        Ok(false)
    }

    fn failed<'a>(&mut self, id: &'a str, failure: Failure, done: &mut HashSet<&'a str>) -> Found<()> {
        proceed()?;
        if matches!(failure, Failure::Shared(_)) {
            // A lost caller or a cut update stops the whole drain.
            self.caller.again()?;
            self.aside.insert(id.to_owned());
        } else {
            done.insert(id);
        }
        let build = matches!(failure, Failure::Program(_));
        let why = Trouble::from(failure);
        writeln!(self.out, "[FAIL] full verification of {}: {why}", &id[..12])?;
        if build {
            writeln!(self.out, "[INFO] To retry, build it, then queue it again with verify --queue {id}")?;
        }
        self.code = 2;
        Ok(())
    }

    /// Check the whole snapshot before dropping even an ancestor. A missing program
    /// cannot authorize a skip, even if verified.json still says pass.
    fn pending<'a>(&mut self, items: &'a [Value], done: &mut HashSet<&'a str>) -> Found<Vec<Pending<'a>>> {
        let mut inspected = Vec::new();
        let mut seen = HashSet::new();
        for item in items {
            proceed()?;
            let id = field(item, "commit").unwrap();
            if !seen.insert(id) {
                continue;
            }
            let inspect = || {
                let from = source(self.caller, self.running, item)?;
                if commit_of(from.root(), id)?.as_deref() != Some(id) {
                    return Err(Failure::Invalid(Trouble::Other(format!("not a commit: {id}"))));
                }
                let candidate = candidate::of(from.root(), id)?;
                Ok((from, candidate))
            };
            match inspect() {
                Err(why) => self.failed(id, why, done)?,
                Ok((from, candidate)) => inspected.push((Pending { id, from }, candidate.judge)),
            }
        }
        let mut pending = Vec::new();
        if !inspected.is_empty() {
            self.caller.again()?;
            let data = results(self.place)?;
            for (item, judge) in inspected {
                if let Some(row) = record(&data, &judge, item.id) {
                    attribution(self.out, &format!("{} ", &item.id[..12]), &judge, row)?;
                    done.insert(item.id);
                } else {
                    pending.push(item);
                }
            }
        }
        Ok(pending)
    }

    // Retire ancestors only after their covering check completed. A refused
    // tip leaves its ancestors eligible on the very next look.
    fn check_one<'a>(&mut self, pending: &[Pending<'a>], done: &mut HashSet<&'a str>) -> Found<()> {
        'choose: for next in pending {
            for other in pending {
                if next.id != other.id && self.ancestor(next.id, other.id)? {
                    continue 'choose;
                }
            }
            let mut covered = Vec::new();
            for item in pending {
                if item.id != next.id && self.ancestor(item.id, next.id)? {
                    covered.push(item.id);
                }
            }
            match self.run(next) {
                Ok(code) => {
                    done.insert(next.id);
                    if self.code == 0 {
                        self.code = code;
                    }
                    for id in covered {
                        writeln!(self.out, "[SKIP] {} is contained in a later queued commit", &id[..12])?;
                        done.insert(id);
                    }
                }
                Err(failure) => self.failed(next.id, failure, done)?,
            }
            return Ok(());
        }
        wrong("Git did not identify a tip of the queued commits")
    }

    fn run(&mut self, next: &Pending<'_>) -> Result<u8, Failure> {
        let held = verify::holding(next.from.root())?;
        // A foreground verify or integrate could have finished while we waited.
        if commit_of(next.from.root(), next.id)?.as_deref() != Some(next.id) {
            return Err(Failure::Invalid(Trouble::Other(format!("not a commit: {}", next.id))));
        }
        let candidate = candidate::of(next.from.root(), next.id)?;
        if let Some(row) = record(&results(self.place)?, &candidate.judge, next.id) {
            attribution(self.out, &format!("{} ", &next.id[..12]), &candidate.judge, row)?;
            return if field(row, "result") == Some("fail") {
                report(next.id, row, self.out).map_err(Failure::Shared)
            } else {
                Ok(0)
            };
        }
        verify::run_held(&next.from, &held, next.id, false, self.listeners, self.out).map(|code| code as u8)
    }

    fn drain(mut self) -> Found<u8> {
        loop {
            let Some(turn) = lock(self.place, "drain.lock", Some(Duration::ZERO))? else {
                writeln!(self.out, "[SKIP] a drain of this repository is already running")?;
                break;
            };
            // A second name for the same lock could make us wait for ourselves.
            let mut locks = HashSet::new();
            for name in ["drain.lock", "tree.lock", "state.lock"] {
                if let Some(meta) = look::entry(&self.place.join(name))?
                    && !locks.insert((meta.dev(), meta.ino()))
                {
                    return Err(alias(&self.place.join(name)));
                }
            }
            loop {
                let items = self.snapshot()?;
                let mut done = HashSet::new();
                let pending = self.pending(&items, &mut done)?;
                if !pending.is_empty() {
                    self.check_one(&pending, &mut done)?;
                }
                if !done.is_empty() || self.aside.is_empty() {
                    remove(self.caller, self.place, &done)?;
                }
                if pending.is_empty() {
                    break;
                }
            }
            // An enqueuer may have seen our lock and left the work to us.
            drop(turn);
            if self.snapshot()?.is_empty() {
                break;
            }
        }
        let count = self.aside.len();
        if count > 0 {
            let noun = if count == 1 { "commit" } else { "commits" };
            writeln!(self.out, "[INFO] Kept {count} {noun} queued. Fix the problem and run verify --drain again.")?;
            writeln!(
                self.out,
                "To drop a commit, wait until hooks and verification are idle, then remove its entry from the JSON array in {}.",
                self.place.join(QUEUE).display()
            )?;
        }
        Ok(self.code)
    }
}
