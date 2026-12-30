use super::*;

#[test]
fn the_branch_of_a_merge_is_the_one_that_its_text_names() {
    for (said, found) in [
        ("Merge branch 'feat/x' into y", Some("feat/x")),
        ("Merge remote-tracking branch 'origin/feat/x'", Some("feat/x")),
        ("Merge branches 'a' and 'b'", Some("a")),
        ("Merge branch 'origin/'", Some("origin/")),
        ("Merge branch ''", None),
        ("Merge branch 'x", None),
        ("Merge pull request #12 from me/feat/x\n\nmore", Some("feat/x")),
        ("Merge pull request # from me/x", None),
        ("Merge pull request #1 from a b/x", None),
        ("Merged in fix/a (pull request #3)", Some("fix/a")),
        ("Merged in fix/a (pull request #)", None),
        ("merge branch 'x'", None),
    ] {
        assert_eq!(merged_branch(said), found, "{said}");
    }
}

#[test]
fn kinds_and_words_are_known_in_any_case() {
    assert!(is_fix(Some("HotFix/x")) && is_fix(Some("fix/")) && !is_fix(Some("feat/fix/x")) && !is_fix(None));
    assert!(is_spec(Some("SPEC/x")) && !is_spec(Some("specs/x")));
    for (said, found) in [("a Review", true), ("la revisión", true), ("REVISIÓN", true), ("preview", false), ("revise", false)]
    {
        assert_eq!(names_a_review(said), found, "{said}");
    }
}

#[test]
fn dates_are_found_from_the_last() {
    assert_eq!(dates("on 2025-12-21 and 2026-01-02, not 12025-12-21 nor 2025-12-211"), [(2026, 1, 2), (2025, 12, 21)]);
    assert!(dates("1999-01-01 2025-1-1").is_empty());
}
