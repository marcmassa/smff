use super::*;

#[test]
fn a_process_that_runs_is_told_from_one_that_does_not() {
    let me = i64::from(std::process::id());
    let since = process_start(me);
    assert!(since.is_none_or(|since| (crate::clock::now() - since).abs() < 3600));
    let one = |pid, since| Opened { run: "a".into(), commit: None, from: 0, pid, since, alive: None, branch: None };
    assert_eq!(alive(&one(Some(me), since)), since.map(|_| true));
    assert_eq!(alive(&one(Some(me), Some(5))), since.map(|_| false));
    assert_eq!(alive(&one(None, since)), None);
}

#[test]
fn the_place_of_a_repository_has_its_name() {
    let found = place("/a/shop", Some("/a/shop/.git"));
    assert!(found.contains("/harness-verify/shop-"), "{found}");
    assert_eq!(found, place("/a/shop", None));
    assert!(place("/b", Some("/b.git")).contains("/b.git-"));
}
