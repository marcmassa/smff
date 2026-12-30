//! A Stop event carries no input for either the digest or the project's runner.
use std::io::{self, IsTerminal, Write};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::mpsc;
use std::time::{Duration, Instant};

use base::error::{Found, Trouble, wrong};
use base::files::MANIFEST;
use base::json::Value;
use base::process::Commands;
use base::text::{clean_to, path, squeezed};
use rustix::event::{PollFd, PollFlags, Timespec, poll};

use super::{automatic, config};

const LIMIT: Duration = Duration::from_secs(100);

fn drain() {
    let input = io::stdin();
    if input.is_terminal() {
        return;
    }
    let end = Instant::now() + Duration::from_millis(200);
    let mut buffer = [0u8; 65536];
    while let Some(left) = end.checked_duration_since(Instant::now()) {
        let Ok(wait) = Timespec::try_from(left) else { break };
        let mut fd = [PollFd::new(&input, PollFlags::IN)];
        if !matches!(poll(&mut fd, Some(&wait)), Ok(1)) || !matches!(rustix::io::read(&input, &mut buffer[..]), Ok(1..)) {
            break;
        }
    }
}

fn selected(manifest: &Value) -> Found<bool> {
    let Some(hooks) = manifest.get("hooks") else { return Ok(false) };
    let Some(hooks) = hooks.list().filter(|h| h.iter().all(|v| v.dict().is_some())) else {
        return wrong("hooks must be a list of objects");
    };
    Ok(hooks.iter().any(|hook| hook.get("event").and_then(Value::text) == Some("on_run_end")))
}

fn fire(root: &Path, end: Instant) -> Found<()> {
    let seconds = end.saturating_duration_since(Instant::now()).as_secs();
    if seconds == 0 {
        return wrong("on_run_end hooks: out of time");
    }
    // Merge the two streams at the child so the final diagnostic is the last line in time order.
    // The shell receives only a constant. Commands supplies null stdin and owns the process group.
    let mut command = Command::new("/bin/sh");
    command.current_dir(root).env("HARNESS_RUN_END_DIGESTED", "1").args(["-c", "exec ./hooks/run-hooks.sh on_run_end 2>&1"]);
    let (ok, out, err) = Commands::new(1).execute(command, "on_run_end hooks", seconds)?;
    if !ok {
        let output = String::from_utf8_lossy(if err.is_empty() { &out } else { &err });
        let reason = output.trim().lines().next_back().unwrap_or("runner exited unsuccessfully");
        return wrong(format!("on_run_end hooks failed: {reason}"));
    }
    Ok(())
}

fn prepare(root: &Path, hooks: bool) -> Found<(Vec<String>, bool)> {
    let Some(manifest) = config::manifest(root)? else {
        return wrong(format!("cannot read {MANIFEST}: file missing"));
    };
    let mut notes = Vec::new();
    if let Err(why) = automatic(root, &manifest, &mut notes) {
        notes.insert(0, why.why());
    }
    let run = hooks
        && selected(&manifest).unwrap_or_else(|why| {
            notes.push(why.why());
            false
        });
    Ok((notes, run))
}

fn finish(root: PathBuf, hooks: bool, end: Instant) -> Found<Vec<String>> {
    // Limit discovery and extraction too, even if a filesystem is unresponsive. Only the caller starts hooks.
    let (send, receive) = mpsc::sync_channel(1);
    let project = root.clone();
    std::thread::Builder::new().spawn(move || {
        let _ = send.send(prepare(&project, hooks));
    })?;
    let (mut notes, run) = receive.recv_timeout(end.saturating_duration_since(Instant::now())).map_err(|why| match why {
        mpsc::RecvTimeoutError::Timeout => Trouble::Late("on-run-end exceeded 100 seconds".into()),
        mpsc::RecvTimeoutError::Disconnected => Trouble::Other("on-run-end could not finish the digest".into()),
    })??;
    if run && let Err(why) = fire(&root, end) {
        notes.insert(0, why.why());
    }
    Ok(notes)
}

fn run(args: &[String]) -> Found<Vec<String>> {
    let end = Instant::now() + LIMIT;
    let (mut root, mut hooks, mut input) = (PathBuf::from("."), true, false);
    let mut args = args.iter().map(String::as_str);
    while let Some(arg) = args.next() {
        match arg {
            "--hook-input" => input = true,
            "--no-hooks" => hooks = false,
            "--root" => {
                let Some(value) = args.next().filter(|v| !v.starts_with("--") && !v.is_empty()) else {
                    return wrong("on-run-end: --root needs a directory");
                };
                root = path(value);
            }
            _ if arg.starts_with("--root=") && arg.len() > 7 => root = path(&arg[7..]),
            _ => return wrong("on-run-end [--hook-input] [--no-hooks]"),
        }
    }
    if input {
        drain();
    }
    finish(root, hooks, end)
}

pub(crate) fn on_run_end(args: &[String]) -> u8 {
    let notes = run(args).unwrap_or_else(|error| vec![error.why()]);
    if !notes.is_empty() {
        let line = squeezed(&clean_to(&format!("digest: {}", notes.join("; ")), 241));
        let short = if line.chars().count() > 240 { format!("{}…", clean_to(&line, 239)) } else { line };
        let _ = writeln!(io::stderr(), "{short}");
    }
    0
}
