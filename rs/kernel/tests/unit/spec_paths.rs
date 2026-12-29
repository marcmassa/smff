use super::*;
use base::error::wrong;
use base::json::parse;

fn feature() -> Value {
    parse(r#"{"id": "F-1", "name": "sample"}"#).unwrap()
}

#[test]
fn the_form_of_today_wins_and_the_one_of_before_only_counts_alone() {
    let (new, old) = ("specs/F-1-sample".to_string(), "specs/sample".to_string());
    for (there, accepted, judged) in [
        (vec![], vec![&new, &old], &new),
        (vec![&old], vec![&new, &old], &old),
        (vec![&new], vec![&new], &new),
        (vec![&new, &old], vec![&new], &new),
    ] {
        let exists = |relative: &str| Ok(there.iter().any(|one| *one == relative));
        assert_eq!(accepted_spec_dirs(&feature(), PRIMARY_BASE, &exists).unwrap().iter().collect::<Vec<_>>(), accepted);
        assert_eq!(&gate_spec_dir(&feature(), PRIMARY_BASE, &exists).unwrap(), judged);
    }
}

#[test]
fn what_cannot_be_looked_at_is_not_taken_as_missing() {
    let fails = |_: &str| wrong("Git does not answer");
    assert!(accepted_spec_dirs(&feature(), PRIMARY_BASE, &fails).is_err());
    assert!(gate_spec_dir(&feature(), PRIMARY_BASE, &fails).is_err());
    let only_the_second = |relative: &str| if relative == "specs/sample" { wrong("no") } else { Ok(false) };
    assert!(gate_spec_dir(&feature(), PRIMARY_BASE, &only_the_second).is_err());
}

/// Python gives a path with half a character, and fails when it is used. No path here can have it, so it is said at once, and a
/// folder with the name by which `base` keeps that half is not taken for it.
#[test]
fn a_name_that_no_folder_can_have_is_an_error() {
    let feature = parse(r#"{"id": "F-1", "name": "a\ud800"}"#).unwrap();
    let root = std::env::temp_dir().join(format!("kernel-places-{}", std::process::id()));
    std::fs::create_dir_all(root.join("specs/F-1-a\u{10f7ff}\u{10f800}")).unwrap();
    let there = in_tree(&root)("specs/F-1-a\u{10f7ff}\u{10f800}");
    let found = find_spec_dir(&root, &feature, &SPEC_BASES, None);
    let new = resolve_spec_dir(&root, &feature, &SPEC_BASES, None);
    std::fs::remove_dir_all(&root).unwrap();
    assert_eq!((there, found), (Ok(false), Ok(None)));
    assert_eq!(new.unwrap_err().said(), r"no folder can have the name 'F-1-a\ud800'");
}

/// A list that is too deep or too large here can be one that Python reads, so it is not an empty one.
#[test]
fn a_list_that_is_too_large_is_an_error() {
    let root = std::env::temp_dir().join(format!("kernel-large-{}", std::process::id()));
    std::fs::create_dir_all(&root).unwrap();
    let list = r#"{"features": [{"id": "F-1", "name": "a"}]}"#.to_owned() + &" ".repeat(8_000_000);
    std::fs::write(root.join("feature_list.json"), list).unwrap();
    let (said, printed) = (load_features(&root), printed(&root, "F-1"));
    std::fs::remove_dir_all(&root).unwrap();
    assert!(said.unwrap_err().said().ends_with("feature_list.json' is larger than 8000000 bytes"));
    assert!(printed.unwrap_err().said().contains("larger than 8000000 bytes"));
}

#[test]
fn a_list_that_is_too_deep_is_an_error() {
    let root = std::env::temp_dir().join(format!("kernel-list-{}", std::process::id()));
    std::fs::create_dir_all(&root).unwrap();
    std::fs::write(root.join("feature_list.json"), "[".repeat(1001) + &"]".repeat(1001)).unwrap();
    let (said, printed) = (load_features(&root), printed(&root, "F-1"));
    std::fs::remove_dir_all(&root).unwrap();
    assert_eq!(said.unwrap_err().said(), "feature_list.json is nested too deep");
    assert!(printed.is_err());
}
