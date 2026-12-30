//! Project hooks have their own sessions and the caller's working directory.
use std::collections::HashSet;
use std::env;
use std::io::{self, IsTerminal, Read, Write};
use std::os::unix::process::ExitStatusExt;
use std::path::{Path, PathBuf};
use std::process::{ExitStatus, Stdio};
use std::thread;
use std::time::{Duration, Instant};

use base::error::{Found, Trouble, wrong};
use base::files::MANIFEST;
use base::json::Value;
use base::text::{path, visible};
use checks::{Launch, run::Environment, turns};
use kernel::safe_fs::{self, Name};
use kernel::workflow_store::parse_json;
use rustix::fs::{Access, access};
use rustix::io::Errno;
use rustix::process::{Pid, Signal, kill_process_group};

const EVENTS: &[&str] = &[
    "on_spec_created",
    "on_spec_approved",
    "on_implementation_start",
    "on_implementation_complete",
    "on_review_start",
    "on_review_complete",
    "on_feature_done",
    "on_check_pass",
    "on_code_edit",
    "on_phase_complete",
    "on_run_end",
];

/// The launcher supplies its own root before the user arguments. Never use ROOT_DIR.
pub(super) fn arguments<'a>(args: &'a [String], running: Option<&str>) -> Found<(PathBuf, &'a [String])> {
    let (root, rest) = match args {
        [flag, folder, rest @ ..] if flag == "--root" && !folder.is_empty() => (path(folder), rest),
        [flag, ..] if flag == "--root" => return wrong("--root needs a folder"),
        _ => (PathBuf::from("."), args),
    };
    let Some(source) = running else { return wrong("No source digest. Build the program with ./rs/build.sh") };
    // A standalone Git hook can be used outside an installation. Where SMFF
    // owns the start, refuse a mismatched program or interrupted update first.
    for marker in [".agents/program", ".agents/bootstrap.sh", ".harness/backups"] {
        if kernel::look::entry(&root.join(marker))?.is_some() {
            kernel::judge::of(&root, source)?;
            break;
        }
    }
    Ok((root, rest))
}

pub(super) fn manifest(root: &Path) -> Found<Option<Value>> {
    let Some(text) = safe_fs::read_text(root, &Name::new(MANIFEST)?)? else { return Ok(None) };
    let value = parse_json(&text, MANIFEST)?;
    if value.dict().is_none() {
        return wrong(format!("{MANIFEST} must be an object"));
    }
    Ok(Some(value))
}

fn environment(root: &Path, event: &str, args: &[String]) -> Environment {
    let mut vars: Environment = env::vars_os().collect();
    vars.insert("ROOT_DIR".into(), root.into());
    vars.insert("HOOK_EVENT".into(), event.into());
    let mut args = args.iter();
    while let Some(flag) = args.next() {
        let key = match flag.as_str() {
            "--feature-id" => "FEATURE_ID",
            "--feature-name" => "FEATURE_NAME",
            "--agent-name" => "AGENT_NAME",
            _ => continue,
        };
        vars.insert(key.into(), args.next().map(|s| path(s).into_os_string()).unwrap_or_default());
    }
    vars
}

fn script(root: &Path, name: &str) -> Found<PathBuf> {
    if name.trim().is_empty() {
        return wrong("no script declared");
    }
    if path(name).is_absolute() || name.split(['/', '\\']).any(|s| s == "..") {
        return wrong("script must be a relative path inside the project");
    }
    let file = root.join(path(name)).canonicalize()?;
    if !file.starts_with(root) {
        return wrong("script resolves outside the project");
    }
    if !file.metadata()?.is_file() || access(&file, Access::EXEC_OK | Access::READ_OK).is_err() {
        return wrong("script must be a readable executable file");
    }
    Ok(file)
}

fn timeout(hook: &Value) -> Duration {
    let own = match hook.get("timeout_seconds") {
        Some(Value::Float(n)) => Some(*n),
        Some(Value::Int(n)) => Some(*n as f64),
        Some(Value::Text(s) | Value::Big(s)) => s.trim().parse().ok(),
        _ => None,
    };
    [own, env::var("HOOK_TIMEOUT_SECONDS").ok().and_then(|s| s.trim().parse().ok())]
        .into_iter()
        .flatten()
        .filter_map(|s| Duration::try_from_secs_f64(s).ok())
        .find(|d| !d.is_zero())
        .unwrap_or(Duration::from_secs(300))
}

// A terminal must not leak into a hook. Relay only terminal streams, without collecting output.
fn relay(input: Option<impl Read + Send + 'static>, mut out: impl Write + Send + 'static) -> Option<thread::JoinHandle<()>> {
    input.map(|mut input| {
        thread::spawn(move || {
            let mut bytes = [0; 8192];
            while let Ok(n @ 1..) = input.read(&mut bytes) {
                if out.write_all(&bytes[..n]).and_then(|_| out.flush()).is_err() {
                    let _ = io::copy(&mut input, &mut io::sink());
                    break;
                }
            }
        })
    })
}

// Keep the leader unreaped until after the last group signal. As for checks, when
// ps is unavailable we still own the entire original process group.
fn stop(child: &std::process::Child) -> Found<()> {
    let leader = Pid::from_child(child);
    match kill_process_group(leader, Signal::KILL) {
        Ok(()) | Err(Errno::SRCH) => (),
        // Darwin also returns EPERM for a group with only its unreaped zombie.
        #[cfg(target_os = "macos")]
        Err(Errno::PERM) if base::process::ended(child)? => (),
        Err(e) => return wrong(format!("cannot stop hook group: {e}")),
    }
    let mut rows = match turns::members(leader) {
        Err(Trouble::Missing(_)) => return Ok(()),
        result => result?,
    };
    let until = Instant::now() + Duration::from_secs(5);
    while !rows.is_empty() {
        if Instant::now() >= until {
            return wrong("hook processes could not be stopped");
        }
        rows = turns::signal_members(leader, &rows, Signal::KILL, until, HashSet::new())?;
    }
    Ok(())
}

pub(super) fn session(launch: Launch, limit: Duration) -> Found<ExitStatus> {
    let mut child = turns::spawn_session(launch)?;
    let stdout = relay(child.stdout.take(), io::stdout());
    let stderr = relay(child.stderr.take(), io::stderr());
    let result = turns::monitor(&child, Some(limit), || Ok(false));
    let cleaned = stop(&child);
    if cleaned.is_err() {
        let _ = child.kill();
    }
    let status = child.wait()?;
    cleaned?;
    for stream in [stdout, stderr].into_iter().flatten() {
        stream.join().map_err(|_| Trouble::Other("hook output failed".into()))?;
    }
    result?;
    turns::proceed()?;
    Ok(status)
}

fn execute(file: PathBuf, vars: &Environment, limit: Duration) -> Found<(u8, String)> {
    let output = |terminal| if terminal { Stdio::piped() } else { Stdio::inherit() };
    let launch = Launch {
        argv: vec!["bash".into(), file.into_os_string()],
        cwd: None,
        env: vars.clone(),
        stdin: Stdio::null(),
        stdout: output(io::stdout().is_terminal()),
        stderr: output(io::stderr().is_terminal()),
    };
    match session(launch, limit) {
        Err(Trouble::Late(_)) => Ok((124, format!("timed out after {} s", limit.as_secs_f64()))),
        Err(e) => Err(e),
        Ok(status) => match status.signal() {
            Some(signal) => Ok((1, format!("killed by signal {signal}"))),
            None => {
                let code =
                    status.code().and_then(|n| u8::try_from(n).ok()).ok_or_else(|| Trouble::Other("no hook status".into()))?;
                Ok((code, format!("exit {code}")))
            }
        },
    }
}

fn hooks(root: &Path, args: &[String]) -> Found<u8> {
    let Some((event, args)) = args.split_first() else { return wrong("event required") };
    if event.is_empty()
        || !event.bytes().enumerate().all(|(i, b)| b == b'_' || b.is_ascii_alphabetic() || i > 0 && b.is_ascii_digit())
    {
        return wrong("invalid hook event name");
    }
    if !EVENTS.contains(&event.as_str()) {
        let _ = writeln!(io::stderr(), "Unknown hook event {event}");
    }
    let root = root.canonicalize()?;
    let Some(manifest) = manifest(&root)? else {
        let _ = writeln!(io::stdout(), "No manifest, skipping hooks");
        return Ok(0);
    };
    let hooks = match manifest.get("hooks") {
        None => &[][..],
        Some(Value::List(list)) if list.iter().all(|hook| hook.dict().is_some()) => list,
        _ => return wrong("hooks must be a list of objects"),
    };
    turns::listen()?;
    if event == "on_run_end" && env::var_os("HARNESS_RUN_END_DIGESTED").as_deref() != Some("1".as_ref()) {
        let _ = insight::refresh_digests(&root);
    }
    let vars = environment(&root, event, args);
    let mut found = false;
    let mut overall = 0;
    for hook in hooks.iter().filter(|h| h.get("event").and_then(Value::text) == Some(event)) {
        turns::proceed()?;
        found = true;
        let name = hook.get("script").and_then(Value::text).unwrap_or_default();
        let label = visible(name, false);
        let description = hook.get("description").and_then(Value::text).unwrap_or_default();
        let _ = writeln!(io::stdout(), "{event}: {label} {}", visible(description, false));
        let result = script(&root, name).and_then(|file| execute(file, &vars, timeout(hook)));
        let (code, why) = match result {
            Ok((0, _)) => continue,
            Ok(failure) => failure,
            Err(e @ Trouble::Stopped(_)) => return Err(e),
            Err(e) => (1, format!("cannot run: {}", e.why())),
        };
        let policy = match hook.get("on_failure") {
            None => "warn",
            Some(v) => v.text().unwrap_or("error"),
        };
        let _ = writeln!(io::stderr(), "{event}: {label} FAILED ({}): {why}", visible(policy, false));
        match policy {
            "ignore" => (),
            "warn" => overall = 1,
            _ => return Ok(code),
        }
    }
    if !found {
        let _ = writeln!(io::stdout(), "No hooks for {event}");
    }
    turns::proceed()?;
    Ok(overall)
}

pub(super) fn run(args: &[String], running: Option<&str>) -> Found<u8> {
    let (root, args) = arguments(args, running)?;
    match hooks(&root, args) {
        Err(e) if !matches!(e, Trouble::Stopped(_)) => {
            let _ = writeln!(io::stderr(), "run-hooks: {e}");
            Ok(1)
        }
        other => other,
    }
}
