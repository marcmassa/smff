//! Git entry points and the process that lives past the hook.
use std::env;
use std::fs::{File, OpenOptions, create_dir_all};
use std::io::{Write, stdout};
use std::os::unix::fs::{MetadataExt, OpenOptionsExt, PermissionsExt};
use std::path::Path;
use std::process::Stdio;

use base::error::{Found, Trouble, wrong};
use base::text::{from_os, lines, path};
use checks::{Launch, turns};
use kernel::events::Listener;
use kernel::git_state::{GIT_LOCATION, in_verification_tree};
use kernel::look;
use kernel::python::os_error;
use kernel::safe_fs::{self, Name};
use rustix::fs::OFlags;
use rustix::io::Errno;

use super::{Drain, enqueue, status};
use crate::tree::{commit_of, git, home, spelled};
use crate::verify::{Caller, proceed, run};

const FLAGS: i32 = (OFlags::NOFOLLOW.bits() | OFlags::NONBLOCK.bits() | OFlags::NOCTTY.bits()) as i32;
const LINE: &str = "[ -x ./.agents/bootstrap.sh ] && ./.agents/bootstrap.sh verify --queue --start >/dev/null 2>&1 || true";
const OLD: &str = "[ -x ./.agents/bootstrap.sh ] && ./.agents/bootstrap.sh verify --queue >/dev/null 2>&1 || true";

fn hook(file: &Path) -> Found<bool> {
    // A project may share a script through a link. Update its target, keeping the link.
    let target = spelled(file);
    let (Some(folder), Some(last)) = (target.parent(), target.file_name()) else {
        return wrong(format!("{} is no hook file", file.display()));
    };
    let name = Name::new(&from_os(last))?;
    let before = safe_fs::read_text(folder, &name)?;
    let text = before.as_deref().unwrap_or("#!/bin/sh\n").replace("\r\n", "\n").replace('\r', "\n");
    let mut parts: Vec<_> = lines(&text).filter(|line| *line != OLD).collect();
    if !parts.contains(&LINE) {
        parts.push(LINE);
    }
    let updated = parts.join("\n") + "\n";
    let failed = |error| os_error(&error, file);
    let handle = if before.is_none() {
        let mut handle = OpenOptions::new().write(true).create_new(true).custom_flags(FLAGS).open(&target).map_err(failed)?;
        handle.write_all(updated.as_bytes()).map_err(failed)?;
        handle
    } else {
        if updated != text {
            safe_fs::replace_if_unchanged(folder, &name, before.as_deref(), &updated)?;
        }
        OpenOptions::new().read(true).custom_flags(FLAGS).open(&target).map_err(failed)?
    };
    let meta = handle.metadata().map_err(failed)?;
    if !meta.is_file() {
        return wrong(format!("{} is no hook file", file.display()));
    }
    handle.set_permissions(PermissionsExt::from_mode(meta.mode() | 0o111)).map_err(failed)?;
    Ok(updated != text)
}

fn install(root: &Path, out: &mut dyn Write) -> Found<u8> {
    let said = git(root, &["rev-parse", "--git-path", "hooks"])?.text();
    let folder = said.trim();
    if folder.is_empty() {
        return wrong("git rev-parse --git-path hooks gave no folder");
    }
    let folder = root.join(path(folder));
    create_dir_all(&folder).map_err(|error| os_error(&error, &folder))?;
    let mut changed = Vec::new();
    for name in ["post-commit", "post-merge"] {
        if hook(&folder.join(name))? {
            changed.push(name);
        }
    }
    let what = if changed.is_empty() { "already installed".into() } else { changed.join(", ") };
    writeln!(out, "[OK] verify hooks: {what}")?;
    Ok(0)
}

// Rust closes descriptors it creates on exec, but Git or its caller may also have
// passed open pipes or locks. Bash -p ignores startup files and imported functions.
// Only decimal descriptor numbers enter the redirections. All paths stay in argv.
const DETACH: &str = r#"
for file in /dev/fd/*; do
    fd=${file##*/}
    case $fd in 0|1|2) continue ;; *[!0-9]*) exit 2 ;; esac
    eval "exec $fd>&-" || exit 2
done
if [ -n "$1" ]; then
    "$2" verify --root "$3" --queue "$1" || exit 2
fi
exec "$2" verify --root "$3" --drain
"#;

fn open_log(file: &Path, deferred: &str) -> Found<File> {
    let linked = || Trouble::Other(format!("{} must be a regular file with one name. Please delete that file", file.display()));
    let log = OpenOptions::new()
        .append(true)
        .create(true)
        .custom_flags(FLAGS)
        .open(file)
        .map_err(|e| if e.raw_os_error() == Some(Errno::LOOP.raw_os_error()) { linked() } else { os_error(&e, file) })?;
    let meta = log.metadata()?;
    if !meta.is_file() || meta.nlink() != 1 {
        return Err(linked());
    }
    if !deferred.is_empty() {
        // A single append before spawn, even if several hooks hand over at once.
        let line = format!("[INFO] state.lock busy. Handing verify --queue {deferred} to the worker\n");
        (&log).write_all(line.as_bytes())?;
    }
    Ok(log)
}

fn start(root: &Path, place: &Path, deferred: &str, out: &mut dyn Write) -> Found<()> {
    create_dir_all(place).map_err(|error| os_error(&error, place))?;
    let file = place.join("drain.log");
    // A hook may be leaving the worker the only copy of the object id.
    // Keep rejecting unsafe logs, but never let one prevent that handoff.
    let (log, where_to) = match open_log(&file, deferred) {
        Ok(log) => (Some(log), format!("log {}", file.display())),
        Err(why) if !deferred.is_empty() => (None, format!("without a log ({why})")),
        Err(why) => return Err(why),
    };
    let output = || match &log {
        Some(log) => log.try_clone().map(Stdio::from),
        None => Ok(Stdio::null()),
    };
    let mut env: checks::run::Environment = env::vars_os().collect();
    for name in GIT_LOCATION {
        env.remove(std::ffi::OsStr::new(name));
    }
    // A relative override was relative to the caller, which need not be the checkout.
    if env::var_os("HARNESS_VERIFY_DIR").is_some_and(|s| !s.is_empty()) {
        env.insert("HARNESS_VERIFY_DIR".into(), place.into());
    }
    // An order ends all that has exactly its name here, and what a check leaves is not of it. With a space before, it is still inside
    // an order for who asks, and a report, which has no space at the ends of a line, names the order.
    if let Some(order) = env.get_mut(std::ffi::OsStr::new("SMFF_ORDER")).filter(|order| !order.is_empty()) {
        let mut other = std::ffi::OsString::from(" ");
        other.push(&*order);
        *order = other;
    }
    let launch = Launch {
        argv: vec![
            "/bin/bash".into(),
            "-pc".into(),
            DETACH.into(),
            "verify".into(),
            deferred.into(),
            env::current_exe()?.into(),
            root.into(),
        ],
        cwd: Some(root.into()),
        env,
        stdin: Stdio::null(),
        stdout: output()?,
        stderr: output()?,
    };
    // setsid and exec are acknowledged before the hook returns. No wait for the drain.
    if let Err(why) = turns::spawn_session(launch) {
        if let Some(mut log) = log {
            writeln!(log, "[FAIL] Could not start verify --drain: {why}")?;
        }
        return Err(why);
    }
    writeln!(out, "[STARTED] the drain runs in the background; {where_to}")?;
    Ok(())
}

const USAGE: &str = "usage: verify [-h] [--root ROOT] [--queue | --drain | --status |
              --install-hooks] [--start] [--fresh]
              [rev]";
const OPTIONS: [&str; 8] = ["--help", "--root", "--queue", "--drain", "--status", "--install-hooks", "--start", "--fresh"];

fn usage(why: &str) -> Found<u8> {
    writeln!(std::io::stderr(), "{USAGE}\nverify: error: {why}")?;
    Ok(2)
}

fn answer(args: &[String], running: &str, listeners: &[&dyn Listener], out: &mut dyn Write) -> Found<u8> {
    let (mut root, mut rev, mut action) = (".", None, "");
    let (mut launch, mut fresh, mut positional) = (false, false, false);
    let mut words = args.iter().map(String::as_str);
    while let Some(arg) = words.next() {
        if positional || !arg.starts_with('-') || arg == "-" {
            if rev.replace(arg).is_some() {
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
        if option != "--root" && value.is_some() {
            return usage(&format!("argument {option} takes no value"));
        }
        match option {
            "--help" => {
                writeln!(
                    out,
                    "{USAGE}\n\nFull verification of a commit (default HEAD). --start drains in the background.\n\
                               --status returns 0 for pass, 1 for fail, 2 on error and 3 without a result."
                )?;
                return Ok(0);
            }
            "--root" => {
                let Some(folder) = value.or_else(|| words.next().filter(|s| !s.starts_with('-') || *s == "-")) else {
                    return usage("argument --root: expected one argument");
                };
                root = folder;
            }
            "--start" => launch = true,
            "--fresh" => fresh = true,
            _ if action.is_empty() || action == option => action = option,
            _ => return usage(&format!("argument {option}: not allowed with argument {action}")),
        }
    }
    let root = spelled(&path(root));
    let explain = |why| {
        if action != "--drain" || matches!(why, Trouble::Stopped(_)) {
            return why;
        }
        if matches!(look::seen(&root), Ok(None)) {
            Trouble::Other(format!(
                "The drain's worktree {} was removed. Run verify --drain from another worktree",
                root.display()
            ))
        } else {
            Trouble::Other(format!("{why}\nFix the problem, then run verify --drain again."))
        }
    };
    let caller = Caller::new(&root, running, &root).map_err(explain)?;
    let rev = rev.unwrap_or("HEAD");
    if (launch || matches!(action, "--queue" | "--drain" | "--install-hooks")) && in_verification_tree(&root)? {
        let verb = if launch { "queue" } else { action.trim_start_matches("--") }.replace('-', " ");
        writeln!(out, "[SKIP] a verification tree does not {verb}")?;
        return Ok(0);
    }
    if launch && !matches!(action, "" | "--queue") {
        return usage("--start goes alone or with --queue");
    }
    if launch || action == "--queue" {
        let place = home(&root)?;
        if action == "--queue" {
            let Some(id) = commit_of(&root, rev)? else { return wrong(format!("not a commit: {rev}")) };
            let hook = launch && GIT_LOCATION.iter().any(|key| env::var_os(key).is_some());
            if !enqueue(&caller, &place, &id, hook)? {
                start(&root, &place, &id, out)?;
                return Ok(0);
            }
            writeln!(out, "[QUEUED] {}", &id[..12])?;
        }
        if launch {
            start(&root, &place, "", out)?;
        }
        return Ok(0);
    }
    match action {
        "--status" => status(&caller, rev, out),
        "--install-hooks" => install(&root, out),
        "--drain" => Drain {
            caller: &caller,
            place: &home(&root)?,
            running,
            listeners,
            out,
            code: 0,
            warned: Default::default(),
            aside: Default::default(),
        }
        .drain()
        .map_err(explain),
        _ => run(&caller, rev, fresh, listeners, out).map(|code| code as u8),
    }
}

pub(crate) fn main(args: &[String], running: Option<&str>, listeners: &[&dyn Listener]) -> Found<u8> {
    turns::listen()?;
    let answer = answer(args, running.unwrap_or_default(), listeners, &mut stdout());
    proceed()?;
    answer.map_err(|why| match why {
        Trouble::Stopped(_) => why,
        _ => Trouble::Refused(format!("[FAIL] verify: {why}")),
    })
}
