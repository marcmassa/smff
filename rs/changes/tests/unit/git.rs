use super::*;

#[test]
fn r12_each_program_of_the_settings_is_off_by_its_whole_name() {
    let runs = ["filter.a=b.clean\nx", "filter.a.b.process\ny", "hook.c.command\nz", "merge.d.driver\nw", "core.fsmonitor\nv"];
    let found = off(&runs.map(String::from));
    let of = |name: &str| found.iter().find(|(key, _)| key == name).map(|(_, value)| value.as_str());
    for name in ["filter.a=b.clean", "filter.a.b.process"] {
        assert_eq!(of(name), Some(""));
    }
    for name in ["filter.a=b.required", "filter.a.b.required", "hook.c.enabled", "core.fsmonitor", "core.useReplaceRefs"] {
        assert_eq!(of(name), Some("false"));
    }
    assert_eq!(of("core.hooksPath"), Some("/dev/null"));
    let git = Git::new(Path::new("/"), found);
    assert_eq!(git.filters().collect::<std::collections::BTreeSet<_>>(), ["a.b", "a=b"].into());
}

#[test]
fn r3_a_warning_is_not_an_answer() {
    let ended = |well, why: &str| Ended { asked: "ls-files".into(), well, out: b"a".to_vec(), why: why.into() };
    assert_eq!(ended(true, "").whole().unwrap(), b"a");
    assert_eq!(ended(true, "warning: x").whole().unwrap_err().said(), "git ls-files: warning: x");
    assert_eq!(ended(false, "").whole().unwrap_err().said(), "git ls-files fails");
}

#[test]
fn r3_only_the_harmless_warnings_pass() {
    let harmless = HARMLESS.join("\n") + "\n";
    assert_eq!(trouble(harmless.as_bytes()), "");
    assert_eq!(trouble((harmless.clone() + "warning: x\x1b\n").as_bytes()), "warning: x\u{241b}");
    assert!(!trouble(harmless.repeat(50).as_bytes()).is_empty());
}

#[test]
fn r12_an_index_is_written_only_when_it_is_a_new_one() {
    let tree = "a".repeat(40);
    for args in [&["read-tree", &tree][..], &["write-tree", "--missing-ok"], &["update-index", "--add", "-z", "--stdin"]] {
        assert!(allowed(args, true) && !allowed(args, false));
    }
    assert!(!allowed(&["read-tree", "HEAD"], true) && !allowed(&["ls-tree", "-r", "-z", "-x"], true));
}

#[test]
fn r3_each_name_has_its_answer_or_it_is_said() {
    let said = b".gitignore\x001\0*\0./a\0\0\0\0./b/\0";
    let whole = [[".gitignore", "1", "*", "./a"], ["", "", "", "./b/"]].map(|one| one.map(String::from));
    assert_eq!(answers(said, 2).unwrap(), whole);
    assert!(answers::<4>(said, 3).is_err() && answers::<4>(&said[..12], 2).is_err());
}

#[test]
fn r12_the_lists_are_asked_only_as_they_are_written() {
    let id = "a".repeat(40);
    for args in [&TIPS[..], &ABOUT[..], &["merge-base", &id, &id, &id], &["cat-file", "blob", &id], &["cat-file", "commit", &id]]
    {
        assert!(allowed(args, false));
    }
    let format = ["rev-list", "--no-walk", "--no-commit-header", "--format=%G?", "--stdin"]; // it would run gpg
    let more = [&TIPS[..], &["refs/tags"]].concat();
    for args in [
        &format[..],
        &more,
        &TIPS[..3],
        &["merge-base", &id],
        &["merge-base", &id, "HEAD"],
        &["cat-file", "blob", "HEAD:a"],
        &["cat-file", "commit", "HEAD"],
    ] {
        assert!(!allowed(args, false), "{args:?}");
    }
}
