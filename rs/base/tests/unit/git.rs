use super::*;

#[test]
fn program_settings_match_whole_names_and_initial_values() {
    for yes in [
        "include.path",
        "protocol.allow",
        "protocol.ext.allow",
        "trailer.x.cmd",
        "custom.helper",
        "difftool.a.path",
        "includeif.gitdir:/a.path",
        "pager.log",
        "url.ext::a.insteadof",
    ] {
        assert!(runs_program(yes, ""), "{yes}");
    }
    for no in [
        "helper",
        ".helper",
        "x.helper.more",
        "pager.",
        "includeif.path",
        "protocol..allow",
        "alias.x",
        "submodule.a.update",
        "core.autocrlf",
    ] {
        assert!(!runs_program(no, " !x\next::not-at-start"), "{no}");
        assert!(runs_program(no, "ext::one\ntwo"));
    }
    assert!(runs_program("alias.x", "!one\ntwo"));
    assert!(runs_program("submodule.a.update", "!"));
    assert!(!runs_program("submodule..update", "!"));
}

#[test]
fn a_missing_config_root_is_an_error() {
    let absent = std::env::temp_dir().join("no such config root");
    assert!(runs(&Commands::new(1), &[&crate::text::from_os(absent.as_os_str())]).is_err());
}

#[test]
fn a_command_that_fails_says_why_in_one_line() {
    let nowhere = std::env::temp_dir().join("a folder that is not there");
    let found = run(&Commands::new(1), Path::new("."), &crate::text::from_os(nowhere.as_os_str()), &["rev-parse"]);
    assert!(matches!(&found, Err(Trouble::Other(why)) if why.starts_with("cannot change to")), "{found:?}");
    assert!(run(&Commands::new(1), Path::new("."), ".", &["version"]).unwrap().starts_with(b"git version"));
}

#[test]
fn callers_know_that_git_administration_links_are_refused() {
    let guide = include_str!("../../README.md");
    for name in [".git", "config", "HEAD"] {
        assert!(guide.lines().any(|line| line.contains(name) && line.contains("link")), "missing link rule for {name}");
    }
}
