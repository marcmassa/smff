//! Branch names stay live until their turn. Enqueuers in either language
//! take state.lock. The Rust drain has a separate lock from verify.
use std::collections::BTreeSet;
use std::io::Write;
use std::os::unix::fs::MetadataExt;
use std::path::Path;
use std::time::Duration;

use base::error::{Found, Trouble, wrong};
use base::files::LIST;
use base::json::{Value, parse_bytes};
use base::text::path;
use kernel::events::Listener;
use kernel::git_state::require_repository;
use kernel::safe_fs::{self, Name};

use super::{Caller, Failure, Integration, code, git, home, locks, proceed, revision, tree, verify};

const QUEUE: &str = "integrate-queue.json";
pub(super) const DRAIN: &str = "integrate-drain.lock";

fn branch(item: &Value) -> Option<&str> {
    item.get("branch")?.text()
}

fn read(place: &Path) -> Found<Vec<Value>> {
    let Some(bytes) = safe_fs::read(place, &Name::new(QUEUE)?, Some(LIST))? else { return Ok(vec![]) };
    if let Some(Value::List(rows)) = parse_bytes(&bytes) {
        return Ok(rows);
    }
    wrong(format!("{} is not a queue. Move it away and queue the branches again", place.join(QUEUE).display()))
}

fn change(caller: &Caller, place: &Path, edit: impl FnOnce(&mut Vec<Value>) -> Found<()>) -> Found<()> {
    let _turn = verify::lock(place, "state.lock", None)?;
    let mut items = read(place)?;
    edit(&mut items)?;
    let mut text = String::new();
    verify::render(&Value::List(items), 1, &mut text);
    text.push('\n');
    if text.len() as u64 > LIST {
        return wrong(format!("{QUEUE} would be larger than {LIST} bytes"));
    }
    caller.again()?;
    proceed()?;
    safe_fs::replace(place, &Name::new(QUEUE)?, text.as_bytes())
}

fn enqueue(caller: &Caller, name: &str, message: Option<&str>) -> Found<()> {
    let root = caller.root();
    if name.starts_with('-') || tree::commit_of(root, name)?.is_none() {
        return wrong(format!("not a branch: {name}"));
    }
    let place = home(root)?;
    locks(&place)?;
    change(caller, &place, |items| {
        items.retain(|item| branch(item) != Some(name));
        items.push(Value::Dict(vec![
            ("branch".into(), Value::Text(name.into())),
            ("message".into(), message.map_or(Value::Null, |s| Value::Text(s.into()))),
        ]));
        Ok(())
    })
}

fn drain(gate: &mut Integration) -> Found<u8> {
    let caller = gate.caller;
    let place = &home(caller.root())?;
    locks(place)?;
    let stamp = || kernel::look::entry(&place.join(QUEUE)).map(|m| m.map(|m| (m.dev(), m.ino(), m.mtime(), m.mtime_nsec())));
    let mut aside = BTreeSet::new();
    let mut worst = 0;
    let next = |skip: &BTreeSet<String>| -> Found<Option<Value>> {
        let _turn = verify::lock(place, "state.lock", None)?;
        Ok(read(place)?.into_iter().find(|item| !skip.contains(branch(item).unwrap_or_default())))
    };
    loop {
        let Some(turn) = verify::lock(place, DRAIN, Some(Duration::ZERO))? else {
            writeln!(gate.out, "[SKIP] a drain of this repository is already running")?;
            break;
        };
        while let Some(item) = next(&aside)? {
            let Some(name) = branch(&item).filter(|s| !s.is_empty()) else {
                writeln!(gate.out, "[FAIL] {QUEUE}: entry without a branch")?;
                aside.insert(String::new());
                worst = 2;
                continue;
            };
            let message = match item.get("message") {
                None | Some(Value::Null) => None,
                Some(Value::Text(s)) => Some(s.as_str()),
                _ => {
                    writeln!(gate.out, "[FAIL] {name}: invalid message in {QUEUE}")?;
                    aside.insert(name.into());
                    worst = 2;
                    continue;
                }
            };
            proceed()?;
            let before = stamp()?;
            let result = gate.integrate(name, message);
            proceed()?;
            let code = match result {
                Ok(code) => code,
                Err(failure) => {
                    let keep = matches!(failure, Failure::Shared(_));
                    let why = Trouble::from(failure);
                    if matches!(why, Trouble::Stopped(_)) {
                        return Err(why);
                    }
                    caller.again()?;
                    writeln!(gate.out, "[FAIL] {name}: {why}")?;
                    if keep {
                        aside.insert(name.into());
                        worst = 2;
                        continue;
                    }
                    if matches!(why, Trouble::Missing(_)) {
                        1
                    } else {
                        worst = 2;
                        2
                    }
                }
            };
            if worst == 0 {
                worst = code;
            }
            // Re-read under state.lock. A replacement with a new message is
            // another request, and a branch put aside must survive this write.
            change(caller, place, |items| {
                // Even an identical message can refer to a new tip by now.
                if before != stamp()? && gate.selected != tree::commit_of(caller.root(), name)? {
                    return Ok(());
                }
                if let Some(i) = items.iter().position(|v| branch(v) == Some(name) && v.get("message") == item.get("message")) {
                    items.remove(i);
                }
                Ok(())
            })?;
        }
        drop(turn);
        if next(&aside)?.is_none() {
            break;
        }
    }
    if !aside.is_empty() {
        writeln!(
            gate.out,
            "[INFO] Kept work in {}. Fix the problem and run integrate --drain again. To drop a branch, remove its entry while the queue is idle.",
            place.join(QUEUE).display()
        )?;
    }
    Ok(worst)
}

fn status(gate: &mut Integration) -> Found<u8> {
    let root = gate.caller.root();
    let into = gate.into;
    let tip = revision(root, into)?;
    let names = git(root, &["for-each-ref", "--format=%(refname:lstrip=2)", "refs/heads/"])?;
    if base::text::decoded(&names.errors).contains("ignoring broken ref") || !names.out.ends_with(b"\n") && !names.out.is_empty()
    {
        return wrong(format!("git for-each-ref: incomplete answer: {}", base::text::decoded(&names.errors)));
    }
    let count = |a: &str, b: &str| {
        git(root, &["rev-list", "--count", &format!("{a}..{b}"), "--"])?
            .text()
            .trim_end()
            .parse::<usize>()
            .map_err(|_| Trouble::Other("git rev-list: incomplete answer".into()))
    };
    let mut found = false;
    for name in names.text().lines().collect::<BTreeSet<_>>() {
        proceed()?;
        if name == into {
            continue;
        }
        let id = revision(root, name)?;
        let ahead = count(&tip, &id)?;
        if ahead > 0 {
            found = true;
            let behind = count(&id, &tip)?;
            let note = if behind == 0 { String::new() } else { format!("; {behind} behind {into}: rebase before integrating") };
            writeln!(gate.out, "{name}: {ahead} commit(s) not in {into}{note}")?;
        }
    }
    if !found {
        writeln!(gate.out, "every branch is in {into}")?;
    }
    Ok(0)
}

const USAGE: &str = "usage: integrate.py [-h] [--root ROOT] [--into INTO] [--message MESSAGE]
                    [--queue | --drain | --status]
                    [branch]";
const HELP: &str = r#"A local merge queue: the main line only moves to merge commits that passed the full verification.

    integrate BRANCH [--into MAIN] [--message TEXT]   merge BRANCH on the tip of the main line in the
                                                      verification tree, verify that merge commit, and
                                                      move the main line to it
    integrate --queue BRANCH [--message TEXT]         add BRANCH to the queue
    integrate --drain                                 integrate the queued branches in order
    integrate --status                                branches with work the main line lacks, and how
                                                      far behind it each one is

The merge is built where the full verification runs (`verify.py`), so the working tree is never
touched until the result is known; the queue lives in that verification place too, so every
worktree of the repository feeds the same queue. When the main line moved while the merge was verified, the
merge is built and verified again on the new tip. A merge whose tree already passed (the branch
was verified and the main line had not moved) is not verified a second time. A branch that does not merge cleanly, or whose
merge fails, leaves the main line where it was. So does one that changes what is not saved in the worktree of the main line, and
that is said before anything is checked. The main line moves by fast-forward: in the
worktree that has it checked out (so that worktree's files follow), or as a plain ref update
when none has. It is the one that a feature is asked to be in (`proof_code.main_line`), unless --into
names another. Standard library only.

positional arguments:
  branch

options:
  -h, --help         show this help message and exit
  --root ROOT
  --into INTO        another main line than that of the project
  --message MESSAGE
  --queue
  --drain
  --status
"#;
const OPTIONS: [&str; 7] = ["--help", "--root", "--into", "--message", "--queue", "--drain", "--status"];

fn usage(why: &str) -> Found<u8> {
    writeln!(std::io::stderr(), "{USAGE}\nintegrate.py: error: {why}")?;
    Ok(2)
}

pub(super) fn answer(args: &[String], running: &str, listeners: &[&dyn Listener], out: &mut dyn Write) -> Found<u8> {
    let (mut root, mut into, mut message, mut action, mut name) = (".", "", None, "", None);
    let mut words = args.iter().map(String::as_str);
    let mut positional = false;
    while let Some(arg) = words.next() {
        if positional || !arg.starts_with('-') || arg == "-" {
            if name.replace(arg).is_some() {
                return usage(&format!("unrecognized arguments: {arg}"));
            }
            continue;
        }
        if arg == "--" {
            positional = true;
            continue;
        }
        let (key, value) = arg.split_once('=').map_or((arg, None), |(key, value)| (key, Some(value)));
        let key = if key == "-h" { "--help" } else { key };
        let mut matches = OPTIONS.into_iter().filter(|opt| opt.starts_with(key));
        let Some(option) = matches.next() else { return usage(&format!("unrecognized arguments: {arg}")) };
        if matches.next().is_some() {
            return usage(&format!("ambiguous option: {key}"));
        }
        match option {
            "--root" | "--into" | "--message" => {
                let Some(s) = value.or_else(|| words.next().filter(|s| !s.starts_with('-') || *s == "-")) else {
                    return usage(&format!("argument {option}: expected one argument"));
                };
                match option {
                    "--root" => root = s,
                    "--into" => into = s,
                    _ => message = Some(s),
                }
            }
            _ if value.is_some() => return usage(&format!("argument {option}: ignored explicit argument '{}'", value.unwrap())),
            "--help" => {
                write!(out, "{USAGE}\n\n{HELP}")?;
                return Ok(0);
            }
            _ if action.is_empty() || action == option => action = option,
            _ => return usage(&format!("argument {option}: not allowed with argument {action}")),
        }
    }
    let name = name.unwrap_or_default();
    if name.is_empty() && matches!(action, "" | "--queue") {
        return usage("a branch is required");
    }
    let root = &tree::spelled(&path(root));
    let caller = Caller::new(root, running, root)?;
    require_repository(root)?;
    if action == "--queue" {
        enqueue(&caller, name, message)?;
        writeln!(out, "[QUEUED] {name}")?;
        return Ok(0);
    }
    let into = if into.is_empty() { code::main_line(root)? } else { into.into() };
    let mut gate = Integration { caller: &caller, into: &into, selected: None, listeners, out };
    match action {
        "--status" => status(&mut gate),
        "--drain" => drain(&mut gate),
        _ => gate.integrate(name, message).map_err(Trouble::from),
    }
}
