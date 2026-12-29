use super::*;
use std::fs;

#[test]
fn r3_versions_order_numbers_of_any_length() {
    let key = |s: &str| version_key(&Value::Text(s.into())).unwrap();
    assert_eq!(key("०.０９.3\n"), key("0.9.03"));
    assert!(key("18446744073709551616.0.0") > key("18446744073709551615.9.9"));
    assert!(key("9.0.0") < key("10.0.0"));
    assert!(version_key(&Value::Bool(true)).is_err());
}

#[test]
fn r3_paths_must_round_trip() {
    for s in ["a//b", "a/../b", "/a", "./a", ".", "a/", "a\\b"] {
        assert!(plain_path(&Value::Text(s.into())).is_err());
    }
    for s in [".env", "...", "a\u{200b}/b", "a\nb"] {
        assert_eq!(plain_path(&Value::Text(s.into())).unwrap(), s);
    }
}

#[test]
fn r3_a_file_disappears_between_listing_and_stat() {
    let root = std::env::temp_dir().join(format!("payload-{}", std::process::id()));
    fs::create_dir(&root).unwrap();
    for name in ["temp", "keep"] {
        fs::write(root.join(name), "x").unwrap();
    }
    let parent = folder(&root, "").unwrap();
    let listing: Vec<_> = Dir::read_from(&parent).unwrap().map(Result::unwrap).collect();
    fs::remove_file(root.join("temp")).unwrap();
    let kept: Vec<_> = listing.iter().filter_map(|item| payload_entry(&parent, item.file_name()).unwrap()).collect();
    fs::remove_dir_all(&root).unwrap();
    assert!(listing.iter().any(|item| item.file_name().to_bytes() == b"temp"));
    assert_eq!(kept, [("keep".to_owned(), FileType::RegularFile)]);
}
