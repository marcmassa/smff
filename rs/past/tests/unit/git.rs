use super::*;

#[test]
fn a_missing_config_root_is_an_error() {
    let absent = std::env::temp_dir().join("no such config root");
    assert!(runs(&Commands::new(1), &[&crate::text::from_os(absent.as_os_str())], None).is_err());
}

#[test]
fn a_command_that_fails_says_why_in_one_line() {
    let nowhere = std::env::temp_dir().join("a folder that is not there");
    let found = run(&Commands::new(1), Path::new("."), &crate::text::from_os(nowhere.as_os_str()), &["rev-parse"], None);
    assert!(matches!(&found, Err(Trouble::Other(why)) if why.starts_with("cannot change to")), "{found:?}");
    assert!(run(&Commands::new(1), Path::new("."), ".", &["version"], None).unwrap().starts_with(b"git version"));
}
