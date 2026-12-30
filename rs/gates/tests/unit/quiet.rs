use super::shown;
use crate::check::run::RULE;

#[test]
fn r3_a_failure_shows_its_sections_and_the_warnings_of_the_others() {
    let section = |title: &str, said: &str| format!("\n{RULE}\n  {title}\n{RULE}\n{said}\n");
    let log = section("One", "  [PASS] a\n  [WARN] b") + &section("Two", "  about\n  [FAIL] c") + &section("Three", "  [PASS] d");
    let said = shown(&log, 1, None).join("\n");
    assert_eq!(
        said,
        format!("  [WARN] b\n{RULE}\n  Two\n{RULE}\n  about\n  [FAIL] c\n\ncheck.sh: FAIL (run ./check.sh for the full output)")
    );
    assert!(shown(&log, 1, Some("g")).last().unwrap().contains("./check.sh --group g for"));
    // A failure that no line tells prints all.
    assert_eq!(shown("one\ntwo\n", 2, None), ["one", "two"]);
    assert_eq!(shown("  [PASS] a\n  [WARN] b\n", 0, None), ["  [WARN] b", "check.sh: PASS (1 checks passed)"]);
    assert_eq!(shown("[PASS] a\n", 0, Some("g")), ["check.sh: PARTIAL, only group g (1 checks passed)"]);
}
