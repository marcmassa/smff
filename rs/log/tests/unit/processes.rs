use std::fs;
use std::io::Write;
use std::os::unix::fs::{PermissionsExt, symlink};
use std::path::Path;
use std::process::Stdio;
use std::time::{Duration, Instant};

use base::digest::sha256;
use base::json::parse;

use super::*;
use crate::activity::tests::with_folder;

const HOOK: &str = "processes::tests::r2_hook_child";
const WHEN: &str = "Tue Dec  1 01:02:03 2026";
const LATER: &str = "Wed Dec 30 17:00:00 2026";
const MANIFEST: &str = ".agents/agentic.json";
const LOG: &str = ".git/smff/activity.jsonl";
const SIDE: &str = ".git/smff/processes.jsonl";

/// Only run in a subprocess, so that each hook has its own environment, input and panic handler.
#[test]
#[ignore]
fn r2_hook_child() {
    let args = [
        "--root".into(),
        env::current_dir().unwrap().to_string_lossy().into(),
        "--hook-input".into(),
        "--agent".into(),
        env::var("CLI").unwrap(),
    ];
    assert_eq!(crate::serve("on-agent", &args), Some(0));
}

fn project(work: impl FnOnce(&Path)) {
    with_folder(|root| {
        let run = Command::new("git")
            .env_clear()
            .env("PATH", "/usr/bin:/bin")
            .env("HOME", root)
            .current_dir(root)
            .args(["init", "-q"])
            .output()
            .unwrap();
        assert!(run.status.success(), "{run:?}");
        fs::create_dir_all(root.join(".agents/schemas")).unwrap();
        fs::write(
            root.join(".agents/schemas/modules.json"),
            r#"{"format_version":1,"modules":{"insight":{
          "purpose":"insight","paths":["installed"],"settings":[],"commands":[],"listeners":["activity"]
        }}}"#,
        )
        .unwrap();
        fs::write(root.join("installed"), "").unwrap();
        fs::write(root.join(MANIFEST), r#"{"version":1,"activity":{"titles":false}}"#).unwrap();
        let ps = root.join("ps");
        fs::write(
            &ps,
            r#"#!/bin/sh
echo "$LC_ALL $TZ $*" >> calls
printf '%s\n' "$TABLE"
if [ "$STATUS" = hang ]; then exec /bin/sleep 30; fi
exit "$STATUS"
"#,
        )
        .unwrap();
        fs::set_permissions(ps, fs::Permissions::from_mode(0o700)).unwrap();
        work(root);
    });
}

fn hook(root: &Path, id: &str, source: &str, agent: &str, table: &str, status: &str) {
    let mut child = Command::new(env::current_exe().unwrap())
        .current_dir(root)
        .env_clear()
        .env("HOME", root)
        .env("PATH", format!("{}:/usr/bin:/bin", root.display()))
        .env("SMFF_HOOK_PARENT", "42")
        .env("CLI", agent)
        .env("TABLE", table)
        .env("STATUS", status)
        .args(["--exact", HOOK, "--ignored"])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    let input = format!(
        r#"{{"hook_event_name":"SessionStart","session_id":"{id}","source":"{source}",
        "cwd":"/private","prompt":"private","pid":77,"started":"private"}}"#
    );
    child.stdin.take().unwrap().write_all(input.as_bytes()).unwrap();
    let out = child.wait_with_output().unwrap();
    assert!(out.status.success() && String::from_utf8_lossy(&out.stdout).contains("1 passed"), "{out:?}");
}

fn lines(root: &Path, name: &str) -> Vec<Value> {
    fs::read_to_string(root.join(name)).unwrap().lines().map(|one| parse(one).unwrap()).collect()
}

#[test]
fn r2_two_sessions_in_a_folder_and_a_resume_with_a_reused_pid() {
    project(|root| {
        let table = |pid, at, name| format!(" 42 {pid} {LATER} /bin/sh\n{pid} 1 {at} /private/tools/{name}\n77 1 {WHEN} codex");
        hook(root, "private1", "startup", "codex", &table(15, WHEN, "codex"), "0");
        hook(root, "private2", "startup", "claude-code", &table(18, WHEN, "claude"), "0");
        hook(root, "private1", "resume", "codex", &table(15, LATER, "codex"), "0");
        hook(root, "private1", "compact", "codex", &table(19, LATER, "codex"), "0");
        assert_eq!(fs::read_to_string(root.join("calls")).unwrap(), "C UTC -axww -o pid=,ppid=,lstart=,comm=\n".repeat(3));
        let (log, found) = (lines(root, LOG), lines(root, SIDE));
        assert_eq!((log.len(), found.len()), (3, 3));
        for (i, (id, pid, started)) in
            [("private1", 15, WHEN), ("private2", 18, WHEN), ("private1", 15, LATER)].into_iter().enumerate()
        {
            let line = &found[i];
            assert_eq!(line.dict().unwrap().len(), 5);
            assert_eq!(line.get("agent"), log[i].get("agent"));
            assert_eq!(line.get("pid"), Some(&Value::Int(pid)));
            assert_eq!(line.get("started").and_then(Value::text), Some(started));
            assert_eq!(line.get("at"), log[i].get("at"));
            assert_eq!(line.get("session"), log[i].get("session"));
            assert_eq!(line.get("session").and_then(Value::text), Some(&sha256(id.as_bytes())[..12]));
            assert!(log[i].get("pid").is_none() && log[i].get("started").is_none());
        }
        for path in [LOG, SIDE] {
            assert!(!fs::read_to_string(root.join(path)).unwrap().contains("private"));
            assert_eq!(fs::metadata(root.join(path)).unwrap().permissions().mode() & 0o777, 0o600);
        }
    });
}

#[test]
fn r2_another_cli_must_match_its_own_executable() {
    project(|root| {
        let table = format!("42 12 {LATER} sh\n12 1 {WHEN} /tools/third-cli");
        for cli in ["sh", "third", "third-cli"] {
            hook(root, "s", "startup", cli, &table, "0");
        }
        let found = lines(root, SIDE);
        assert_eq!(found.len(), 1);
        assert_eq!(found[0].get("agent").and_then(Value::text), Some("third-cli"));
        assert_eq!(found[0].get("pid"), Some(&Value::Int(12)));
    });
}

#[test]
fn r2_log_off_or_no_insight_never_asks_ps() {
    project(|root| {
        for activity in ["false", r#"{"enabled":false,"titles":true}"#, "true"] {
            if activity == "true" {
                fs::remove_file(root.join("installed")).unwrap();
            }
            fs::write(root.join(MANIFEST), format!(r#"{{"activity":{activity}}}"#)).unwrap();
            hook(root, "x", "startup", "codex", &format!("42 1 {WHEN} codex"), "0");
            for name in [LOG, SIDE, "calls"] {
                assert!(!root.join(name).exists(), "{activity} {name}");
            }
        }
    });
}

#[test]
fn r2_a_failed_or_uncertain_snapshot_keeps_only_the_event() {
    project(|root| {
        for (table, status) in [
            (format!("42 1 {WHEN} codex"), "1"),
            (format!("42 4 {WHEN} sh\n5 1 {WHEN} codex"), "0"),
            (format!("42 5 {WHEN} claude\n5 1 {WHEN} codex"), "0"),
            (format!("42 5 {WHEN} sh\n5 42 {WHEN} sh"), "0"),
            (format!("42 1 {WHEN} codex-helper"), "0"),
            (format!("42 1 {WHEN} codex\n42 1 {LATER} codex"), "0"),
            (format!("42 1 {} codex", WHEN.replace("01:02", "30:02")), "0"),
            ("42 1 private private private! codex".into(), "0"),
        ] {
            hook(root, "x", "resume", "codex", &table, status);
            assert!(!root.join(SIDE).exists(), "{table}");
        }
        assert_eq!(lines(root, LOG).len(), 8);
    });
}

#[test]
fn r2_a_hanging_ps_cannot_hold_the_hook_or_lose_the_event() {
    project(|root| {
        let began = Instant::now();
        hook(root, "x", "startup", "codex", &format!("42 1 {WHEN} codex"), "hang");
        assert!(began.elapsed() < Duration::from_secs(8));
        assert_eq!(lines(root, LOG).len(), 1);
        assert!(root.join("calls").is_file() && !root.join(SIDE).exists());
    });
}

#[test]
fn r2_processes_age_out_after_fourteen_days_and_writes_never_follow_links() {
    project(|root| {
        let path = root.join(SIDE);
        fs::create_dir_all(path.parent().unwrap()).unwrap();
        let old = |days: i64| format!("{{\"at\":\"{}\",\"session\":\"s{days}\"}}\n", before(days * 86_400));
        fs::write(&path, old(15) + &old(13)).unwrap();
        fs::set_permissions(&path, fs::Permissions::from_mode(0o644)).unwrap();
        let start = || hook(root, "x", "startup", "codex", &format!("42 1 {WHEN} codex"), "0");
        start();
        let found = lines(root, SIDE);
        assert_eq!(found.len(), 2);
        assert_eq!(fs::metadata(&path).unwrap().permissions().mode() & 0o777, 0o600);
        assert_eq!(found[0].get("session").and_then(Value::text), Some("s13"));
        let other = root.join("other");
        fs::rename(&path, &other).unwrap();
        symlink(&other, &path).unwrap();
        start();
        fs::remove_file(&path).unwrap();
        fs::hard_link(&other, &path).unwrap();
        start();
        assert_eq!(lines(root, "other"), found);
        assert_eq!(lines(root, LOG).len(), 3);
    });
}
