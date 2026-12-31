use std::fs::{create_dir_all, write};
use std::os::unix::fs::symlink;

use base::json::parse;
use held::copies::resolved;

use super::*;
use crate::may::{May, Verdict, may};

#[test]
fn r5_a_command_passes_only_when_it_reads_files_of_the_folder() {
    let at = resolved(&std::env::temp_dir()).join(format!("talk-may-codex-{}", std::process::id()));
    let root = at.join("shop");
    for one in ["src", ".agents"] {
        create_dir_all(root.join(one)).unwrap();
    }
    assert!(kernel::git_state::git(&root, &["init", "-q"], None).unwrap().well());
    create_dir_all(root.join(".git/smff")).unwrap();
    write(root.join("src/a"), "a").unwrap();
    symlink("/etc", root.join("src/out")).unwrap();
    let shell = |may_be, command: &str| may(may_be, &root, "Shell", &dict([("command", Value::Text(command.into()))]));
    for pass in
        ["ls", "ls -la src", "cat src/a", "head -n 5 src/a", "sed -n '1,20p' src/a", "grep -n 'fn a(' src/a", "wc -l src/a"]
    {
        assert_eq!(shell(May::Read, pass), Verdict::Pass, "{pass}");
    }
    for not in [
        "cat /etc/hosts",
        "cat src/out/hosts",
        "cat ../other",
        "cat ~/x",
        "ls .git/smff",
        "grep -r x .",
        "grep x /etc/hosts",
        "grep -f/etc/hosts x src/a",
        "rg --pre=sh x src",
        "rg -uuu x",
        "rg --files /etc",
        "sed -i 1p src/a",
        "sed -n '1w x' src/a",
        "sed -n '1w xp' src/a",
        "sed -n 1p -e 1p src/a",
        "cat src/a > src/b",
        "cat src/a; touch b",
        "cat src/a && touch b",
        "cat $(touch b)",
        "cat -- src/a",
        "/bin/cat src/a",
        "git status",
        "touch b",
        "",
    ] {
        assert!(matches!(shell(May::Read, not), Verdict::No(_)), "{not}");
        assert!(matches!(shell(May::Write, not), Verdict::Ask(_)), "{not}");
    }
    let patch = |may_be, changes: &str| {
        let changes = changes.replace("ROOT", root.to_str().unwrap());
        may(may_be, &root, "Patch", &parse(&format!(r#"{{"changes": [{changes}]}}"#)).unwrap())
    };
    let good = r#"{"path": "ROOT/src/b", "kind": {"type": "add"}, "diff": "x"}"#;
    assert_eq!(patch(May::Write, good), Verdict::Pass);
    assert!(matches!(patch(May::Read, good), Verdict::No(_)));
    for ask in [
        r#"{"path": "ROOT/.agents/x", "kind": {"type": "add"}, "diff": "x"}"#,
        r#"{"path": "/etc/x", "kind": {"type": "update", "move_path": null}, "diff": "x"}"#,
        r#"{"path": "ROOT/src/a", "kind": {"type": "update", "move_path": "ROOT/.agents/x"}, "diff": "x"}"#,
        r#"{"path": "ROOT/src/a", "kind": {"type": "delete"}, "diff": "x"}"#,
    ] {
        for all in [ask.to_owned(), format!("{good}, {ask}")] {
            assert!(matches!(patch(May::Checks, &all), Verdict::Ask(_)), "{all}");
        }
    }
    for not in [
        "",
        r#"{"path": "ROOT/src/b", "kind": {"type": "link"}, "diff": "x"}"#,
        r#"{"path": "ROOT/src/b", "kind": {"type": "add"}}"#,
    ] {
        assert!(matches!(patch(May::Write, not), Verdict::No(_)), "{not}");
    }
    std::fs::remove_dir_all(&at).unwrap();
}

#[test]
fn r4_the_command_is_read_from_its_shell_or_shown_as_it_came() {
    for (whole, is) in [
        ("/bin/zsh -lc 'ls -a'", Some("ls -a")),
        ("/bin/zsh -c ls", Some("ls")),
        ("/bin/bash -lc 'a' 'b'", None),
        (r#"/bin/zsh -lc 'a'"'"'b'"#, None),
        ("/bin/zsh -lc 'ls' extra", None),
        ("/bin/zsh -lc 'ls'; rm", None),
        ("/bin/zsh -lc \"$(rm)\"", None),
        ("/bin/zsh -lc 'ls", None),
        ("/tmp/zsh -lc ls", None),
        ("touch a -c ls", None),
        ("ls -a", None),
    ] {
        assert_eq!(inner(whole).map(|(_, inner)| inner), is, "{whole}");
    }
}
