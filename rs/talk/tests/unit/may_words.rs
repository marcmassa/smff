use super::*;

#[test]
fn r4_each_way_of_joining_commands_or_of_giving_more_is_not_known() {
    let root = std::env::temp_dir();
    for well in
        ["ls", "ls -la src", "cat 'a file; rm'", "grep -n \"a b\" x", "git status", "git log --oneline -n 5", "rg one src"]
    {
        // `rg` can be missing here.
        assert!(known(well, &root) || well.starts_with("rg"), "{well}");
    }
    for not in [
        "ls; rm x",
        "ls && rm x",
        "ls || rm x",
        "ls | sh",
        "ls & rm x",
        "ls\nrm x",
        "ls\rrm x",
        "ls > x",
        "ls >> x",
        "cat < x",
        "ls $(rm x)",
        "ls `rm x`",
        "ls \"$(rm x)\"",
        "ls \"`rm x`\"",
        "ls <(rm x)",
        "ls ${x}",
        "ls $x",
        "(ls)",
        "{ ls; }",
        "ls *",
        "ls ?",
        "ls [a]",
        "ls {a,b}",
        "ls ~",
        "ls # x",
        "ls \\\n",
        "ls 'x",
        "ls\u{200b}",
        "ls \u{202e}x",
        "l\u{a0}s",
        "=ls",
        "A=b ls",
        "env ls",
        "./ls",
        "/tmp/ls",
        "sh ls",
        "node x",
        "npm test",
        "find . -delete",
        "sed -i x",
        "git",
        "git push",
        "git -c a=b status",
        "git -C / status",
        "git diff --output=x",
        "git diff --outp=x",
        "git diff --ext-diff",
        "git show --textconv",
        "git log --ext",
        "rg --pre=sh x",
        "rg --pre sh x",
        "rg -z x",
        "rg -nz x",
        "rg --hostname-bin=x y",
        "",
        " ",
        "'' ls",
    ] {
        assert!(!known(not, &root), "{not:?}");
    }
}

#[test]
fn r4_what_is_dangerous_is_marked_also_with_quotes_in_the_middle() {
    assert_eq!(danger("env  -u SMFF_ORDER ./x workflow-approve"), ["smff_order", "env -u", "approve", "workflow"]);
    assert_eq!(danger("git pu\"\"sh; r\\m x; curl 127.0.0.1; sudo ls"), ["127.0.0.1", "push", "rm", "curl", "sudo"]);
    assert_eq!(danger("cat format.txt pusher"), [""; 0]);
}
