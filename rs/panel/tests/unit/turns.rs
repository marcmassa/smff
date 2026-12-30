use super::*;

fn ended(said: &str) -> Option<(Option<String>, Vec<String>)> {
    history(said.as_bytes()).map(|(running, _, ended)| (running, ended.into_iter().map(|(what, _)| what).collect()))
}

#[test]
fn a_half_written_turn_forgets_nothing() {
    let now = moment();
    assert_eq!(ended(""), Some((None, vec![])));
    let whole = format!(
        r#"{{"running": {{"what": "one"}}, "ended": {{"old": {}, "new": {now}, "later": {}}}}}"#,
        now - 601.0,
        now + 60.0
    );
    assert_eq!(ended(&whole), Some((Some("one".into()), vec!["new".into()])));
    for torn in [
        &whole[..30],
        "{}",
        "null",
        r#"{"running": {}, "ended": {}}"#,
        r#"{"running": null, "ended": {"a": "b"}}"#,
        r#"{"running": null, "ended": {"a": NaN}}"#,
    ] {
        assert_eq!(ended(torn), None, "{torn}");
    }
}

#[test]
fn a_peer_gives_only_its_summary() {
    let row = |text: &str| parse_bytes(text.as_bytes()).and_then(|row| summary(&row)).map(|row| row.to_json());
    let open = r#""open": [{"what": "session", "who": null, "since": 1, "why": null}]"#;
    let said = row(&format!(r#"{{"id": "a", "command": "private", "what": "digest", {open}}}"#));
    assert_eq!(said, Some(format!(r#"{{"id": "a", {open}}}"#)));
    for bad in
        [r#"{"id": "a", "why": ["private"]}"#, r#"{"id": "a", "open": [{"private": 1}]}"#, r#"{"id": "a", "seconds": NaN}"#]
    {
        assert_eq!(row(bad), None, "{bad}");
    }
}

#[test]
fn the_log_of_a_verification_is_private_and_new_and_no_link_moves_it() {
    let root = std::env::temp_dir().canonicalize().unwrap().join(format!("panel-log-{}", std::process::id()));
    let place = root.join("logs/repeat.log");
    let words = |place: &Path| from_os(place.as_os_str());
    let (mut before, _) = log(&words(&place)).unwrap();
    before.write_all(b"before").unwrap();
    let (output, mut writer) = log(&words(&place)).unwrap();
    writer.write_all(b"one").unwrap();
    assert_eq!((std::fs::read(&place).unwrap(), output.metadata().unwrap().mode() & 0o777), (b"one".to_vec(), 0o600));
    std::os::unix::fs::symlink(root.join("logs"), root.join("link")).unwrap();
    assert!(log(&words(&root.join("link/repeat.log"))).is_err());
    assert!(log(&words(&root.join("logs/other.log"))).is_err());
    std::fs::remove_dir_all(root).unwrap();
}

#[test]
fn a_late_disk_drops_the_turn_that_it_gets_and_is_asked_again() {
    use crate::sync::within;
    let place = std::env::temp_dir().canonicalize().unwrap().join(format!("panel-late-{}", std::process::id()));
    let open = || File::options().read(true).write(true).create(true).truncate(false).open(&place).unwrap();
    let (file, (answers, wait)) = (open(), std::sync::mpsc::channel::<()>());
    let work = move || {
        let _ = wait.recv();
        file.try_lock().unwrap();
        Turn { file, ended: Vec::new() }
    };
    assert_eq!(within("late", 0, work).err(), Some("slow"));
    assert_eq!(within("late", 5, || 1), Err("slow"));
    assert_eq!((within("other", 5, || 1), within("other", 5, || -> i32 { panic!("it failed") })), (Ok(1), Err("system")));
    drop(answers);
    let is_again = (0..100).any(|_| {
        std::thread::sleep(std::time::Duration::from_millis(20));
        within("late", 5, || 1).is_ok()
    });
    assert!(is_again && (0..100).any(|_| open().try_lock().is_ok()));
    std::fs::remove_file(place).unwrap();
}

#[test]
fn what_was_cut_is_said_once_with_its_time_and_forgets_nothing() {
    let place = std::env::temp_dir().canonicalize().unwrap().join(format!("panel-was-cut-{}", std::process::id()));
    let now = moment();
    std::fs::write(
        &place,
        format!(r#"{{"running": {{"id": "a", "what": "one", "state": "running"}}, "ended": {{"two": {now}}}}}"#),
    )
    .unwrap();
    let file = File::options().read(true).write(true).open(&place).unwrap();
    let said = settled(&file).unwrap();
    assert_eq!((settled(&file).unwrap(), std::fs::read(&place).unwrap()), (said.clone(), said.clone()));
    let (ran, cut, ended) = history(&said).unwrap();
    assert!(ran.as_deref() == Some("one") && cut.is_some_and(|at| at >= now));
    assert_eq!(ended.len(), 1);
    let row = summary(&running(&said).unwrap()).unwrap().to_json();
    assert_eq!(row, r#"{"id": "a", "state": "lost", "why": "cut"}"#);
    std::fs::write(&place, "{").unwrap();
    assert_eq!(settled(&file).unwrap(), b"{");
    std::fs::remove_file(place).unwrap();
}
