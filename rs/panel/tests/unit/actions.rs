use super::*;
use std::time::Instant;

#[test]
fn only_overlapping_scans_share_the_read() {
    let actions = Actions::default();
    let active = actions.scan();
    let waiting = crate::sync::each(&[(); 12], |_| actions.scan());
    assert!(waiting.iter().all(|other| Arc::ptr_eq(&active, other)));
    active.get_or_init(Snapshot::default);
    // Old replies might still be copying a large snapshot when a new
    // request arrives. They cannot keep it alive as a stale cache.
    assert!(!Arc::ptr_eq(&active, &actions.scan()));
}

#[test]
fn peers_have_two_seconds() {
    let actions = Actions::default();
    let mut sleep = std::process::Command::new("/bin/sleep");
    sleep.arg("8");
    let started = Instant::now();
    let snapshot = actions.read_turns(Ok(sleep));
    assert_eq!(snapshot.why, Some("silent"));
    assert_eq!(LIMIT, Duration::from_secs(2));
    assert!((LIMIT..Duration::from_secs(4)).contains(&started.elapsed()));
}
