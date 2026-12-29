use super::*;

#[test]
fn a_moment_is_written_in_utc() {
    for (at, said) in [
        (0, "1970-01-01T00:00:00Z"),
        (951_827_696, "2000-02-29T12:34:56Z"),
        (1_798_761_599, "2026-12-31T23:59:59Z"),
        (-1, "1969-12-31T23:59:59Z"),
    ] {
        assert_eq!(moment(at), said);
    }
}

#[test]
fn git_gives_its_code_its_output_and_takes_an_input() {
    let nowhere = Path::new("/");
    let said = git(nowhere, &["hash-object", "--stdin"], Some(b"")).unwrap();
    assert_eq!((said.code, said.text().trim()), (0, "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"));
    assert!(is_object_id(said.text().trim()) && !is_object_id(&said.text()));
    let said = git(nowhere, &["no-such-command"], None).unwrap();
    assert!(!said.well() && !said.errors.is_empty());
    assert!(require_repository(nowhere).is_err());
}

#[test]
fn an_explicit_common_folder_does_not_consult_git() {
    let root = Path::new("/nowhere");
    for (folder, main) in [("/main/.git", "/main"), ("/separate", "/separate"), ("/bare.git", "/bare.git")] {
        assert_eq!(repository(root, Some(Path::new(folder))).unwrap(), Path::new(main));
    }
}

#[test]
fn a_place_without_a_repository_has_neither_history_nor_a_head() {
    let root = Path::new("/");
    assert_eq!(common_folder(root).unwrap(), None);
    assert_eq!(head(root).unwrap_err().said(), "workflow revision checks require a Git repository");
    assert_eq!(historical_versions(root, "file").unwrap_err(), head(root).unwrap_err());
}
