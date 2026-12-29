//! The remaining interface checks exercise the live services and signal handling.
//! rs_probe appends a Judge constructor to the private test copy.
use std::path::Path;

use base::json::Value;
use checks::Judge;
use flow::Listener;

#[test]
fn an_empty_catalogue_cannot_serve_gates() {
    assert_eq!(judge().program(), env!("SMFF_SOURCE"));
    assert!(flow::require_listeners(&[]).is_err());
}

#[test]
fn gate_activity_accepts_multiple_events() {
    let root = std::env::temp_dir().join(format!("activity-{}", std::process::id()));
    std::fs::create_dir(&root).unwrap();
    let writer = log::Activity;
    assert_eq!(writer.place(), ("insight", ".agents/lib/activity.py"));
    let events = ["verification started", "verification finished"];
    for event in events {
        writer.receive(&root, event, None, Some(&[])).unwrap();
    }
    let text = std::fs::read_to_string(root.join(".harness/activity.jsonl")).unwrap();
    std::fs::remove_dir_all(root).unwrap();
    let lines: Vec<Value> = text.lines().map(|line| base::json::parse_bytes(line.as_bytes()).unwrap()).collect();
    assert_eq!(lines.len(), events.len());
    for (line, event) in lines.iter().zip(events) {
        assert_eq!(line.get("event").and_then(Value::text), Some(event));
    }
}

#[test]
fn smff_reports_a_stop_as_a_signal_exit() {
    for signal in [1, 2, 15] {
        let status = std::process::Command::new(env!("CARGO_BIN_EXE_smff"))
            .args(["on-edit", "--return-stop", &signal.to_string()])
            .status()
            .unwrap();
        assert_eq!(status.code(), Some(128 + signal));
    }
}

#[test]
fn term_still_ends_on_edit() {
    use std::os::unix::process::ExitStatusExt;
    let status = std::process::Command::new(env!("CARGO_BIN_EXE_smff")).args(["on-edit", "--raise-term"]).status().unwrap();
    assert_eq!(status.signal(), Some(15));
}
