//! Test caller in a private copy. No planner decisions or CLI changes.
use std::env;
use std::fs::{File, OpenOptions, TryLockError};
use std::io::{Read, Write};
use std::path::Path;
use std::process::{ExitCode, Stdio, id};
use std::time::Duration;

use base::error::{Found, Trouble, wrong};
use base::json;
use checks::stacks::{self, Stacks, Start};
use checks::{Launch, limits::Pool, turns};
use pace::groups::Groups;
use rustix::process::{self, Pid};

// Only resource numbers and start strings come from the fixture. The real kernel
// always answers getsid/getpgid, including the last look before each signal.
fn row(pid: Pid, kib: u32, cpu: u32, year: u32) {
    if let Ok(group) = process::getpgid(Some(pid)) {
        println!(
            "{} {} S {kib} {cpu} Mon Dec 28 10:11:12 {year}",
            pid.as_raw_pid(),
            group.as_raw_pid()
        );
    }
}

fn sample(mode: &str) -> Found<i32> {
    assert_eq!(env::var("LC_ALL").unwrap(), "C");
    let parent = process::getppid().unwrap();
    row(parent, 1, 0, 2026);
    let planner = File::open(format!("{}.planner.live", parent.as_raw_pid())).is_ok();
    if matches!(mode, "temporary" | "first-cut") {
        let n = OpenOptions::new().create(true).append(true).open("polls")?;
        (&n).write_all(b"+")?;
        match (mode, n.metadata()?.len()) {
            ("temporary", 1 | 2) => return Ok(1),
            ("first-cut", 1) => {
                print!("cut");
                return Ok(0);
            }
            _ => (),
        }
    }
    // Only the measurements are slow. Count every supervisor list, including
    // the one after the last KILL. The planner makes independent observations.
    if !planner && matches!(mode, "many" | "slow-clean" | "simple") {
        OpenOptions::new()
            .create(true)
            .append(true)
            .open("polls")?
            .write_all(b"+")?;
    }
    let always = matches!(mode, "slow-clean" | "many");
    if always
        || (mode == "fast" && planner || matches!(mode, "slow" | "cpu") && !planner)
            && File::create_new("slow").is_ok()
    {
        if mode == "fast" {
            event("sampling")?;
        }
        std::thread::sleep(Duration::from_millis(2500));
        File::create("answered")?;
    }
    match mode {
        "failed" if !Path::new("restored").exists() => return Ok(1),
        "foreign-failed" => return Ok(1),
        "failed" | "missing" => {
            File::create("inspected")?;
        }
        "one-failure" if File::create_new("failed").is_ok() => return Ok(1),
        "cut" => {
            print!("1 1 S 1 1");
            return Ok(0);
        }
        "omitted" => return Ok(0),
        _ => (),
    }
    if let Ok(other) = env::var("OTHER") {
        row(
            Pid::from_raw(other.parse().unwrap()).unwrap(),
            999999,
            999,
            2026,
        );
    }
    let mut paths = std::fs::read_dir(".")?.collect::<Result<Vec<_>, _>>()?;
    // The parent is last. A per-PID walk gives it time to replace a dead worker.
    paths.sort_by_key(|p| {
        let name = p.file_name();
        let name = name.to_string_lossy();
        name.contains(".check.") || name.contains(".relay.")
    });
    let mut live = false;
    for path in paths {
        let name = path.file_name();
        let name = name.to_str().unwrap();
        let Some((number, kind)) = name.strip_suffix(".live").and_then(|s| s.split_once('.'))
        else {
            continue;
        };
        let pid = Pid::from_raw(number.parse().unwrap()).unwrap();
        if pid == parent || !matches!(File::open(name)?.try_lock(), Err(TryLockError::WouldBlock)) {
            continue;
        }
        live = true;
        let changed = mode == "birth" && kind == "mover" && File::create_new("seen").is_ok();
        let big = matches!(mode, "rss" | "peak") && matches!(kind, "server" | "mover" | "check");
        let cpu = mode == "cpu" && matches!(kind, "check" | "mover");
        row(
            pid,
            if matches!(mode, "failed" | "missing") && kind == "leader" {
                512 * 1024
            } else if mode == "slow" && kind == "leader" {
                150 * 1024
            } else if big {
                20480
            } else {
                1
            },
            if cpu { 80 } else { 0 },
            if changed { 2025 } else { 2026 },
        );
        if mode == "cargo" && kind == "shell" && !planner {
            event("shell-sampled")?;
        }
        if mode == "peak"
            && kind == "server"
            && File::open(format!("{}.planner.live", parent.as_raw_pid())).is_ok()
        {
            event("measured")?;
        }
    }
    if !live && mode == "slow-clean" {
        File::create("empty")?;
    }
    Ok(0)
}

fn event(word: &str) -> Found<()> {
    let line = format!("{word} {}\n", id());
    OpenOptions::new()
        .write(true)
        .open("events")?
        .write_all(line.as_bytes())?;
    Ok(())
}

fn block(word: &str) -> Found<()> {
    event(word)?;
    File::open("go")?.read_exact(&mut [0])?;
    Ok(())
}

fn launch(args: &[String]) -> Launch {
    Launch {
        argv: args.iter().map(Into::into).collect(),
        env: env::vars_os().collect(),
        cwd: None,
        stdin: Stdio::inherit(),
        stdout: Stdio::inherit(),
        stderr: Stdio::inherit(),
    }
}

fn plan(args: &[String], mode: &str) -> Found<i32> {
    if matches!(mode, "different" | "different-ok") {
        process::setpgid(None, None).unwrap();
    }
    let live = File::create(format!("{}.planner.live", id()))?;
    live.lock()?;
    write!(
        &live,
        "{} {}",
        rustix::process::getsid(None).unwrap().as_raw_pid(),
        rustix::process::getpgrp().as_raw_pid()
    )?;
    let inputs = json::parse(&env::var("STACK").unwrap()).unwrap();
    let mut stacks = Stacks::new(Path::new("."), stacks::declared(&inputs)?)?;
    let mut groups = Groups::enter(&mut stacks)?;
    event("planner")?;
    if mode == "pair-drop" && args[0] == "drop" {
        process::kill_process(process::getpid(), process::Signal::KILL).unwrap();
    }
    if mode == "poison" {
        groups.poison();
    }
    let mut report = |line: String| eprintln!("{line}");
    let result = (|| {
        if matches!(
            mode,
            "up" | "down" | "stack" | "stack-kill" | "sweep" | "hang" | "cut-close"
        ) {
            if let Start::Failed(e) = stacks.environment("service", &mut report)? {
                return wrong(e);
            }
            if mode == "cut-close" {
                use std::os::unix::fs::PermissionsExt;
                std::fs::set_permissions(
                    checks::limits::lock_folder()?.join("stacks.json"),
                    std::fs::Permissions::from_mode(0o666),
                )?;
                return Ok(0);
            }
            if mode == "down" || mode == "hang" {
                return Ok(0);
            }
        }
        if mode == "cargo" {
            let check = json::parse(r#"{"command":["cargo","test","{affected:cargo}"]}"#).unwrap();
            let reply = pace::planner(Path::new(".")).select(&check, Some(&["src/lib.rs".into()]));
            if matches!(reply, Err(Trouble::Stopped(_))) {
                event("cargo-stopped")?;
            }
            reply?;
            return wrong("selector did not stop");
        }
        let limit = matches!(mode, "check-time" | "fast").then_some(Duration::from_millis(500));
        let saved = (mode == "write").then(|| groups.read_only());
        let result = groups.run("family", launch(args), limit);
        if let Some(file) = saved {
            groups.restore(file);
        }
        if mode == "different" && matches!(result, Err(Trouble::Stopped(15))) {
            event("forwarded")?;
        }
        let stats = groups.stats("family");
        eprintln!("left={} peak={:?}", stats.left, stats.mib);
        result
    })();
    if mode == "no-end" {
        groups.read_only();
    }
    let closed = groups.finish(&mut stacks, &mut report);
    if matches!(mode, "cut-close" | "no-end") {
        assert!(closed.is_err());
        return Ok(0); // shell masks the error
    }
    event("finished")?;
    closed?;
    result
}

fn execute(args: &[String]) -> Found<i32> {
    let mode = env::var("MODE").unwrap_or_default();
    if args[0] == "-axo" {
        assert_eq!(args[1], "pid=,pgid=,stat=,rss=,pcpu=,lstart=");
        return sample(&mode);
    }
    if args[0] == turns::WORKER {
        if mode == "during" {
            block("during")?;
        }
        return pace::serve(&args[0], &args[1..], None)
            .unwrap()
            .map(i32::from);
    }
    turns::listen()?;
    if args[0] == "planner" {
        return plan(&args[1..], &mode);
    }
    if matches!(mode.as_str(), "before" | "prune") {
        block("before")?;
    }
    let timeout = env::var("HARNESS_TEST_MS")
        .ok()
        .map(|n| Duration::from_millis(n.parse().unwrap()));
    if mode == "simple" {
        let simple = checks::Simple {
            worktree: Path::new("."),
            planner: pace::planner,
        };
        return turns::run(launch(&args[1..]), timeout, true, Pool::Checks, &simple);
    }
    turns::run(
        launch(&args[1..]),
        timeout,
        true,
        Pool::Checks,
        pace::planner(Path::new(".")).as_ref(),
    )
}

fn main() -> ExitCode {
    let args: Vec<_> = env::args().skip(1).collect();
    // Distinguish two deliveries from two sends coalesced by the kernel.
    let repeat = (args[0] == "turn" && env::var_os("TWICE").is_some()).then(|| {
        turns::listen().unwrap();
        std::thread::spawn(|| {
            while turns::stopped().is_none() {
                std::thread::park_timeout(Duration::from_millis(1));
            }
            event("caught").unwrap();
            File::open("second").unwrap().read_exact(&mut [0]).unwrap();
        })
    });
    let outcome = execute(&args);
    if let Some(thread) = repeat {
        thread.join().unwrap();
    }
    checks::exit_code(match outcome {
        Ok(code) => Ok(if code < 0 { 128 - code } else { code } as u8),
        Err(Trouble::Late(_)) => Ok(124),
        Err(e @ Trouble::Stopped(_)) => Err(e),
        Err(e) => {
            eprintln!("[FAIL] check resources: {e}");
            Ok(2)
        }
    })
    .into()
}
