use super::*;
#[test]
fn failed_exports_wait_one_minute_only_for_the_same_commit() {
    let commit: Id = "a".repeat(40).into();
    let mut failed = Made {
        commit: commit.clone(),
        folder: String::new(),
        paths: Err("broken".into()),
        at: Instant::now(),
        seal: Seal::default(),
    };
    assert!(failed.stands(&commit));
    assert!(!failed.stands(&"b".repeat(40).into()));
    failed.at -= RETRY;
    assert!(!failed.stands(&commit));
}
