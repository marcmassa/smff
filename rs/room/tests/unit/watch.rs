use super::*;
use std::fs;

const START: &str = "Thu Jan  1 10:00:00 2026";

#[test]
fn r8_resuming_one_project_leaves_the_other_cleanup_paused() {
    pause("first");
    pause("second");
    resume("first");
    {
        let all = locked(&ACTIVE);
        assert!(!all.contains_key("first"));
        assert!(matches!(all.get("second"), Some(None)));
    }
    resume("second");
}

#[test]
fn r2_totals_include_descendants_and_identify_shared_processes() {
    let dir = env::temp_dir().join(format!("room-session-{}", std::process::id()));
    fs::create_dir(&dir).unwrap();
    let mut activity = String::new();
    let mut processes = String::new();
    for id in ["one", "two", "old", "ended", "resumed", "missing"] {
        activity += &format!("{{\"session\":\"{id}\",\"event\":\"session started\",\"at\":\"now\",\"worktree\":\"test\"}}\n");
        if id == "missing" {
            continue;
        }
        let pid = if id == "old" { 81 } else { 77 };
        processes += &format!("{{\"session\":\"{id}\",\"at\":\"now\",\"pid\":{pid},\"started\":\"{START}\"}}\n");
    }
    activity += r#"{"event":"session finished","session":"ended"}
{"session":"resumed","event":"session started","at":"later","worktree":"test"}"#;
    fs::write(dir.join("activity.jsonl"), activity).unwrap();
    fs::write(dir.join("processes.jsonl"), processes).unwrap();
    let data =
        format!(" 79 78 8.5 2 {START}  \n 77 1 1.0 4 {START}\n78 77 101.5 8 {START}\n81 1 2.0 32 Fri Jan  2 10:00:00 2026");
    let table = Table::read(&data).unwrap();
    let totals = table.totals(&dir).unwrap();
    fs::remove_dir_all(&dir).unwrap();
    assert_eq!(totals.len(), 2);
    for (row, name) in totals.iter().zip(["one", "two"]) {
        assert_eq!(row.get("session").unwrap().text(), Some(name));
        assert_eq!(row.get("cpu"), Some(&Value::Float(111.)));
        assert_eq!(row.get("memory"), Some(&Value::Int(14 * 1024)));
        assert_eq!(row.get("processes"), Some(&Value::Int(3)));
        assert_eq!(row.get("shared"), Some(&Value::Bool(true)));
    }
    assert!(Table::read(&format!("{data}\n77 1 1.0 4 {START}")).is_none());
    assert!(Table::read("77 1 3").is_none());
}

#[test]
fn r3_partial_progress_never_keeps_stale_r2_samples() {
    let mut view = View::default();
    let render = |v: &View| parse(&v.json(None, false)).unwrap();
    assert_eq!(render(&view).get("age"), Some(&Value::Null));
    view.add(parse(r#"{"copy":{"path":"/one"},"total":12}"#).unwrap());
    view.add(parse(r#"{"sessions":[{"session":"test"}],"age":8100}"#).unwrap());
    let first = render(&view);
    assert_eq!(first.get("done"), Some(&Value::Bool(false)));
    assert!(matches!(first.get("age"), Some(Value::Int(8100..=9999))));
    assert_eq!(first.get("sessions").unwrap().list().unwrap().len(), 1);
    view.add(parse(r#"{"copy":{"path":"/two"},"total":20}"#).unwrap());
    view.add(parse(r#"{"sessions":[{"session":"old"}],"age":10000}"#).unwrap());
    view.add(parse(r#"{"version":"finished"}"#).unwrap());
    let last = render(&view);
    assert_eq!(last.get("sessions"), Some(&Value::List(vec![])));
    assert_eq!(last.get("total"), Some(&Value::Int(20)));
    assert_eq!(last.get("copies").unwrap().list().unwrap().len(), 2);
    assert_eq!(last.get("done"), Some(&Value::Bool(true)));
    assert!(parse(&view.json(Some("finished"), false)).unwrap().get("copies").is_none());
    assert_eq!(parse(&view.json(Some("old"), false)).unwrap().get("copies"), last.get("copies"));
}

#[test]
fn r4_only_explicit_removal_can_confirm_ignored_files() {
    let digest = "ab".repeat(32);
    let args = |action, copy, shown, ignored| command(action, "/repo", copy, shown, ignored);
    assert!(args("room-builds", "/copy", &digest, "yes").is_err());
    assert!(args("room-free", "/copy", "invalid", "no").is_err());
    assert!(args("room-free", "relative", &digest, "no").is_err());
    assert!(args("room-free", "/copy", &digest, "true").is_err());
    assert!(args("room-force", "/copy", &digest, "no").is_err());
    let result = args("room-free", "/with spaces", &digest, "yes");
    if ordered() {
        assert_eq!(result, Err("order"));
    } else {
        assert_eq!(
            result.unwrap(),
            ["room", "--root", "/repo", "--json", "--free", "/with spaces", "--shown", &digest, "--with-ignored"]
        );
    }
}

#[test]
fn r2_same_session_in_two_clis_keeps_processes_and_worktrees_separate() {
    let dir = env::temp_dir().join(format!("room-clis-{}", std::process::id()));
    fs::create_dir(&dir).unwrap();
    let mut activity = String::new();
    let mut pids = String::new();
    for (cli, pid) in [("codex", 10), ("claude-code", 20)] {
        activity += &format!(
            "{{\"session\":\"s\",\"agent\":\"{cli}\",\"event\":\"session started\",\"at\":\"now\",\"worktree\":\"{cli}\"}}\n"
        );
        pids += &format!("{{\"session\":\"s\",\"agent\":\"{cli}\",\"at\":\"now\",\"pid\":{pid},\"started\":\"{START}\"}}\n");
    }
    let events = dir.join("activity.jsonl");
    let processes = dir.join("processes.jsonl");
    fs::write(&events, &activity).unwrap();
    let table = Table::read(&format!("10 1 4 100 {START}\n20 1 9 200 {START}")).unwrap();
    fs::write(&processes, format!("{{\"session\":\"s\",\"at\":\"now\",\"pid\":10,\"started\":\"{START}\"}}")).unwrap();
    assert!(table.totals(&dir).unwrap().is_empty());
    fs::write(&processes, pids).unwrap();
    let active = sessions(&dir, Some(&table.starts)).unwrap();
    for ((_, cli), session) in &active {
        assert_eq!(session.names, HashSet::from([cli.clone()]));
    }
    let all = table.totals(&dir).unwrap();
    assert_eq!(all.len(), 2);
    for (name, memory) in [("codex", 102400), ("claude-code", 204800)] {
        let row = all.iter().find(|r| text(r, "cli") == Some(name)).unwrap();
        assert_eq!(text(row, "session"), Some("s"));
        assert_eq!(row.get("memory"), Some(&Value::Int(memory)));
    }
    activity += r#"{"event":"session finished","agent":"claude-code","session":"s"}"#;
    fs::write(&events, activity).unwrap();
    let rows = table.totals(&dir).unwrap();
    assert_eq!(rows.len(), 1);
    assert_eq!(text(&rows[0], "cli"), Some("codex"));
    fs::remove_dir_all(dir).unwrap();
}

#[test]
fn r2_same_second_restart_never_reuses_the_finished_process() {
    let dir = env::temp_dir().join(format!("room-restart-{}", std::process::id()));
    fs::create_dir(&dir).unwrap();
    let start = r#"{"event":"session started","session":"s","agent":"codex","at":"now","worktree":"active"}"#;
    let end = r#"{"event":"session finished","session":"s","agent":"codex"}"#;
    fs::write(dir.join("activity.jsonl"), format!("{start}\n{end}\n{start}")).unwrap();
    fs::write(
        dir.join("processes.jsonl"),
        format!(r#"{{"session":"s","agent":"codex","at":"now","pid":77,"started":"{START}"}}"#),
    )
    .unwrap();
    let live = sessions(&dir, Some(&Starts::new())).unwrap();
    let table = Table::read(&format!("77 1 4 100 {START}")).unwrap();
    let totals = table.totals(&dir).unwrap();
    fs::remove_dir_all(dir).unwrap();
    assert!(live[&("s".into(), "codex".into())].names.contains("active"));
    assert!(totals.is_empty());
}
