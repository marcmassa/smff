//! Verify the exact two-parent merge on a detached HEAD under Python's tree lock.
use std::io::{Write, stdout};
use std::os::unix::fs::MetadataExt;
use std::os::unix::process::{CommandExt, ExitStatusExt};
use std::path::Path;
use std::process::{Command, Stdio};
use std::thread::sleep;
use std::time::{Duration, Instant};

use base::error::{Found, Trouble, wrong};
use base::json::Value;
use base::text::decoded;
use checks::turns;
use kernel::events::{self, Listener};
use kernel::git_state::{self, Env, MADE, git_as};
use kernel::judge::{Judge, Kind};
use kernel::look;
use kernel::python::os_error;
use kernel::safe_fs::{self, Name};
use kernel::workflow_store::{FEATURE_LIST, parse_json};
use proofs::{code, runs};
use rustix::process::{Pid, Signal, kill_process_group};

use crate::candidate::{self, Failure};
use crate::tree::{self, commit_of, git, home};
use crate::verify::{self, Caller, Held, proceed, rules};
use crate::written::Note;

#[path = "advance.rs"]
mod advance;
#[path = "integrate_queue.rs"]
mod queue;

const ATTEMPTS: usize = 3;

impl From<std::io::Error> for Failure {
    fn from(why: std::io::Error) -> Self {
        Self::Shared(why.into())
    }
}

pub(crate) fn main(args: &[String], running: Option<&str>, listeners: &[&dyn Listener]) -> Found<u8> {
    turns::listen()?;
    let result = queue::answer(args, running.unwrap_or_default(), listeners, &mut stdout());
    proceed()?;
    result.map_err(|why| match why {
        Trouble::Stopped(_) => why,
        _ => Trouble::Refused(format!("[FAIL] integrate: {why}")),
    })
}

// A reader leads the private group and stays until the check is collected.
// Only this process holds the writer. On EOF give check-turn time to stop
// its separate session while it still holds the turn. The guard ignores
// its own TERM and keeps the group reserved until the final KILL.
pub(crate) fn check(mut command: Command) -> Found<i32> {
    let mut guard = Command::new("/bin/bash")
        .args(["-pc", "trap '' TERM; read -r line || { kill -TERM 0; /bin/sleep 15; kill -KILL 0; }"])
        .stdin(Stdio::piped())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .process_group(0)
        .spawn()?;
    let group = Pid::from_child(&guard);
    let mut child = match command.process_group(group.as_raw_pid()).spawn() {
        Ok(child) => child,
        Err(e) => {
            let _ = guard.kill();
            guard.wait()?;
            return Err(os_error(&e, Path::new("./check.sh")));
        }
    };
    let watch = || -> Found<()> {
        let mut since = None;
        while !base::process::ended(&child)? {
            if base::process::ended(&guard)? {
                return wrong("lost the check process group leader");
            }
            if turns::stopped().is_some() {
                if let Some(at) = since {
                    if Instant::now().duration_since(at) >= Duration::from_secs(15) {
                        break;
                    }
                } else {
                    let _ = kill_process_group(group, Signal::TERM);
                    since = Some(Instant::now());
                }
            }
            sleep(Duration::from_millis(40));
        }
        Ok(())
    };
    let result = watch();
    let _ = kill_process_group(group, Signal::KILL);
    guard.wait()?;
    let status = child.wait()?;
    proceed()?;
    result?;
    Ok(status.code().or_else(|| status.signal().map(|signal| -signal)).unwrap_or(-1))
}

fn locks(place: &Path) -> Found<()> {
    for name in ["tree.lock", "state.lock", queue::DRAIN] {
        let file = place.join(name);
        if let Some(meta) = look::entry(&file)?
            && (!meta.is_file() || meta.nlink() != 1)
        {
            return wrong(format!("{} must be a regular lock with one name", file.display()));
        }
    }
    Ok(())
}

// Do not put an identity in the shared lock file: Python opens it for
// append and would leave our old PID there. A cut can leave the last note.
struct Owner<'a>(&'a Path, Name);

impl Drop for Owner<'_> {
    fn drop(&mut self) {
        let _ = safe_fs::remove(self.0, &self.1);
    }
}

fn holding(root: &Path, place: &Path) -> Found<Held> {
    verify::holding(root).map_err(|why| {
        if !why.said().starts_with("the verification tree is busy") {
            return why;
        }
        let last = match look::read(&place.join("integrate.owner"), 128) {
            Ok(Some(bytes)) => format!(" Last recorded integrator: {}.", decoded(&bytes).trim()),
            _ => String::new(),
        };
        Trouble::Other(format!(
            "{why}. Another verify or integrate holds tree.lock, possibly a drain running a full check.{last}"
        ))
    })
}

fn revision(root: &Path, name: &str) -> Result<String, Failure> {
    if !name.starts_with('-')
        && !name.is_empty()
        && let Some(id) = commit_of(root, name)?
    {
        return Ok(id);
    }
    Err(Failure::Invalid(Trouble::Missing(format!("not a branch or commit: {name}"))))
}

fn merge_base(root: &Path, args: &[&str]) -> Found<bool> {
    let args = [&MADE[..], &["merge-base"], args].concat();
    let base = git_as(Env::Place, root, &args, None, None)?;
    match base.code {
        0 => Ok(true),
        1 if base.errors.is_empty() => Ok(false), // Older Git also returns 1 for an unreadable parent.
        _ => wrong(format!("git merge-base: {}", decoded(&base.errors))),
    }
}

fn topic_refused(tree: &Path, old: &str, topic: &str) -> Found<bool> {
    if !merge_base(tree, &[old, topic])? {
        return Ok(git(tree, &["rev-parse", "--is-shallow-repository"])?.text() == "false\n");
    }
    let ask = |args: &[&str]| git_as(Env::Place, tree, args, None, None);
    Ok(ask(&["config", "--bool", "--get", "merge.verifySignatures"])?.text() == "true\n"
        && ask(&[MADE[0], MADE[1], "verify-commit", topic])?.code == 1)
}

fn merge(caller: &Caller, place: &Path, old: &str, topic: &str, message: &str) -> Found<Option<String>> {
    let root = caller.root();
    caller.again()?;
    tree::checkout(root, old, place)?;
    let tree = &place.join("tree");
    // The merge itself may need an ignored driver or hook.
    let tracked: std::collections::HashSet<_> = tree::listed(tree, &["ls-files", "-z"])?.into_iter().collect();
    caller.again()?;
    for name in tree::harness_files(root)? {
        if !tracked.contains(&name) {
            tree::put(tree, &tree::read(root, &name)?)?;
        }
    }
    let mut note = Note::read(place)?;
    let before = std::mem::take(&mut note.rules);
    note.commit.clear();
    caller.again()?;
    note.write(place)?;
    // A post-checkout hook can change HEAD. Never merge on an attached branch.
    if git_as(Env::Place, tree, &["symbolic-ref", "-q", "HEAD"], None, None)?.code != 1
        || tree::object(tree, "HEAD^{commit}")?.as_deref() != Some(old)
    {
        return wrong("the verification tree is no longer detached at the tip");
    }
    proceed()?;
    let args = [MADE[0], MADE[1], "merge", "--no-ff", "--no-edit", "-m", message, topic];
    let ended = git_as(Env::Place, tree, &args, None, None)?;
    if !ended.well() {
        caller.again()?;
        let abort = git_as(Env::Place, tree, &[MADE[0], MADE[1], "merge", "--abort"], None, None)?;
        // Unrelated histories and unsigned topics can fail before MERGE_HEAD exists.
        if ended.code != 1 && !abort.well() && !topic_refused(tree, old, topic)? {
            return wrong(format!("git merge: {}", decoded(&ended.errors).trim()));
        }
        return Ok(None);
    }
    let new = git(tree, &["rev-parse", "--verify", "HEAD"])?.text();
    let new = new.trim_end();
    if !git_state::is_object_id(new)
        || git(tree, &["rev-list", "--parents", "-1", new, "--"])?.text() != format!("{new} {old} {topic}\n")
    {
        return wrong("git merge did not leave the requested two parents on HEAD");
    }
    // A changed filter or attribute needs a complete rewrite before checking.
    if rules(tree, new)?.as_deref() == Some(&before) {
        note.rules = before;
    }
    note.commit = new.into();
    caller.again()?;
    note.write(place)?;
    Ok(Some(new.into()))
}

// Legacy Python rows have neither field. A partial Rust row proves nothing.
pub(crate) fn program(record: &Value, judge: &Judge, merging: bool) -> bool {
    match (record.get("judge"), record.get("program")) {
        (None, None) => true,
        (Some(_), Some(Value::Text(id))) if !id.is_empty() => {
            id == judge.program() || (!merging && judge.kind() == Kind::Installation)
        }
        _ => false,
    }
}

// runs() checks the kind, including the origin of a Python row. Integration
// additionally compares explicit programs. Check the same snapshot at both ends.
fn full(candidate: &candidate::Candidate, id: &str) -> Found<bool> {
    let judge = &candidate.judge;
    let root = judge.root();
    let digest = code::code(root, Some(id))?;
    let common = git_state::common_folder(root)?.ok_or_else(|| Trouble::Other("lost the repository".into()))?;
    let read = || verify::kept(&common, "smff/checks.json");
    let before = read()?;
    let kept = runs::runs(judge)?;
    let Some(row) = before.as_ref().and_then(|v| v.get(&digest)) else { return Ok(false) };
    Ok(kept.get(&digest).is_some_and(|run| run.full == Some(true)) && program(row, judge, true) && before == read()?)
}

/// The id of the feature of a branch, by the rule of the gates: its last part is the name of one feature of the list. A fix has
/// none, and a spec is not its work.
fn feature_of(root: &Path, branch: &str) -> Value {
    let found = || -> Option<Value> {
        if branch.split('/').any(|part| matches!(part, "fix" | "hotfix" | "spec")) {
            return None;
        }
        let name = branch.rsplit('/').next()?;
        let said = look::read(&root.join(FEATURE_LIST), base::files::LIST).ok()??;
        let list = parse_json(std::str::from_utf8(&said).ok()?, FEATURE_LIST).ok()?;
        let mut named = list.get("features")?.list()?.iter().filter(|one| one.get("name").and_then(Value::text) == Some(name));
        let id = named.next()?.get("id")?.clone();
        named.next().is_none().then_some(id)
    };
    found().unwrap_or(Value::Null)
}

struct Integration<'a> {
    caller: &'a Caller,
    into: &'a str,
    selected: Option<String>,
    /// The branch that is being integrated.
    branch: String,
    listeners: &'a [&'a dyn Listener],
    out: &'a mut dyn Write,
}

impl Integration<'_> {
    fn event(&self, commit: &str, result: &str) {
        let root = self.caller.root();
        let fields = [
            ("feature".into(), feature_of(root, &self.branch)),
            ("commit".into(), Value::Text(commit.into())),
            ("result".into(), Value::Text(result.into())),
        ];
        events::emit(root, "merge finished", None, Some(&fields), self.listeners);
    }

    fn judge(&mut self, held: &Held, id: &str) -> Result<u8, Failure> {
        let caller = self.caller;
        let candidate = candidate::of(caller.root(), id)?;
        caller.again()?;
        let proof = |out: &mut dyn Write| -> Found<_> {
            let _turn = verify::lock(&held.place, "state.lock", None)?;
            caller.again()?;
            match verify::passed_by(&candidate.judge, id, &held.place, true) {
                Ok(hit) => Ok(hit),
                Err(why) => {
                    proceed()?;
                    writeln!(out, "[WARN] cannot read verified.json: {why}. Running the checks again")?;
                    Ok((false, String::new()))
                }
            }
        };
        let (verified, why) = proof(self.out)?;
        // Old passes can describe a replacement under the original tree ID.
        let reusable = verified
            && verify::replacements(caller.root())?.is_empty()
            && match full(&candidate, id) {
                Ok(yes) => yes,
                Err(why) => {
                    proceed()?;
                    writeln!(self.out, "[WARN] cannot read the full run: {why}. Running the checks again")?;
                    false
                }
            };
        if reusable && proof(self.out)? == (true, why.clone()) {
            if candidate.judge.kind() == Kind::Installation {
                writeln!(self.out, "[INFO] {}", verify::judged(&candidate))?;
            }
            writeln!(self.out, "[INFO] the merge has the tree of a verified commit ({why}); not verified again")?;
            return Ok(0);
        }
        verify::run_held(caller, held, id, verified, self.listeners, self.out).map(|code| code as u8)
    }

    fn integrate(&mut self, branch: &str, message: Option<&str>) -> Result<u8, Failure> {
        let root = self.caller.root();
        self.selected = None;
        self.branch = branch.into();
        let topic = revision(root, branch)?;
        self.selected = Some(topic.clone());
        revision(root, self.into)?;
        let place = home(root)?;
        locks(&place)?;
        let mut held = holding(root, &place)?;
        let place = held.place.clone();
        held.integrating = true;
        locks(&held.place)?;
        self.caller.again()?;
        let owner = Name::new("integrate.owner")?;
        safe_fs::replace(&held.place, &owner, format!("PID {}", std::process::id()).as_bytes())?;
        let _owner = Owner(&place, owner);
        let default = format!("Merge branch '{branch}'");
        let message = message.filter(|s| !s.is_empty()).unwrap_or(&default);
        let mut refused = Some(topic.clone());
        let result = self.attempt(&mut held, branch, &topic, message, &mut refused);
        if let Some(id) = refused {
            self.event(&id, "refused");
        }
        result
    }

    fn attempt(
        &mut self,
        held: &mut Held,
        branch: &str,
        topic: &str,
        message: &str,
        refused: &mut Option<String>,
    ) -> Result<u8, Failure> {
        let root = self.caller.root();
        let into = self.into;
        for _ in 0..ATTEMPTS {
            proceed()?;
            let old = advance::tip(root, into)?;
            if merge_base(root, &["--is-ancestor", topic, &old])? {
                *refused = None;
                writeln!(self.out, "[SKIP] {branch} is already in {into}")?;
                return Ok(0);
            }
            *refused = Some(topic.into());
            let Some(new) = merge(self.caller, &held.place, &old, topic, message)? else {
                writeln!(self.out, "[FAIL] {branch} does not merge cleanly into {into}: rebase it on {into} and queue it again")?;
                return Ok(1);
            };
            *refused = Some(new.clone());
            if advance::tip(root, into)? == old {
                let top = advance::holder(self.caller, into)?;
                self.caller.again()?;
                if let Some(holder) = top.as_deref()
                    && let Some(stops) = advance::blocked(holder, &old, &new)?
                {
                    writeln!(
                        self.out,
                        "[FAIL] nothing was checked: {into} cannot move to the merge of {branch}, which changes what is not saved in {}: {stops}. Commit it or put it away, and integrate again",
                        holder.display()
                    )?;
                    return Ok(1);
                }
                held.zones = kernel::candidate::tree_entry(root, &new, "tests/zones.txt")?.map(|_| old.clone());
                let code = self.judge(held, &new)?;
                if code != 0 {
                    writeln!(
                        self.out,
                        "[FAIL] the merge of {branch} into {into} failed the full verification; {into} stays at {}",
                        &old[..12]
                    )?;
                    return Ok(code);
                }
                if let Some(how) = advance::publish(self, top.as_deref(), &old, &new, refused)? {
                    writeln!(self.out, "[PASS] {into} moved to {} (merge of {branch}, verified; {how})", &new[..12])?;
                    return Ok(0);
                }
            }
            writeln!(self.out, "[RETRY] {into} moved while the merge was verified; merging again")?;
        }
        writeln!(self.out, "[FAIL] {into} kept moving; {branch} was not integrated after {ATTEMPTS} attempts")?;
        Ok(1)
    }
}
