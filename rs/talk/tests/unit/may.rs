use std::fs::{create_dir_all, hard_link, write};
use std::os::unix::fs::symlink;
use std::path::PathBuf;

use held::record::{dict, word};

use super::*;

struct Shop(PathBuf);

impl Drop for Shop {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

fn shop(name: &str) -> Shop {
    let at = std::env::temp_dir().join(format!("talk-may-{name}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&at);
    for one in ["src", ".agents", ".claude", "progress/proofs", "specs/F-1-one", "specs/F-2-two"] {
        create_dir_all(at.join("shop").join(one)).unwrap();
    }
    create_dir_all(at.join("other")).unwrap();
    git(&at.join("shop"), &["init", "-q"]);
    let list = r#"{"features": [{"id": "F-1", "name": "one", "status": "pending"}, {"id": "F-2", "name": "two", "status": "in_progress"},
        {"id": "F-3", "name": "three", "status": "spec_ready", "spec_approval": {"by": "me"}}]}"#;
    write(at.join("shop/feature_list.json"), list).unwrap();
    Shop(at)
}

fn git(root: &Path, args: &[&str]) {
    assert!(kernel::git_state::git(root, args, None).unwrap().well(), "{args:?}");
}

fn file(tool: &str, place: impl AsRef<Path>) -> Value {
    let name = if tool == "NotebookEdit" { "notebook_path" } else { "file_path" };
    dict([(name, word(place.as_ref().to_str().unwrap()))])
}

#[test]
fn r5_r6_it_changes_its_folder_and_asks_for_what_decides_proves_or_approves() {
    let shop = shop("files");
    let root = shop.0.join("shop");
    let at = |name: &str| root.join(name);
    symlink("../.agents", at("src/link")).unwrap();
    symlink("../../other", at("src/out")).unwrap();
    symlink("../feature_list.json", at("src/list")).unwrap();
    symlink("nothing/.claude/new", at("src/lost")).unwrap();
    write(at("src/a.rs"), "a").unwrap();
    hard_link(at("feature_list.json"), at("src/twin")).unwrap();
    for tool in ["Write", "Edit", "NotebookEdit"] {
        for pass in ["src/a.rs", "src/new/b.rs", "a ñ.txt", "specs/F-1-one/design.md", "progress/current.md"] {
            assert_eq!(may(May::Write, &root, tool, &file(tool, at(pass))), Verdict::Pass, "{tool} {pass}");
        }
        for ask in [
            "feature_list.json",
            "FEATURE_LIST.json",
            "progress/proofs/x.json",
            "Progress/Proofs/x",
            "progress/proof\u{17f}/x",
            "progress/work/one.json",
            ".agents/agentic.json",
            ".harness/check-cache.json",
            "check.sh",
            "hooks/on-feature-done.sh",
            "copy/hooks/run-hooks.sh",
            ".AGENTS/x",
            ".claude/settings.json",
            ".codex/config.toml",
            ".git/hooks/pre-commit",
            ".git/config",
            ".gitattributes",
            ".gitmodules",
            "copy/.agents/x",
            "copy/progress/proofs/x",
            "src/link/x",
            "src/list",
            "src/twin",
            "src/lost",
            "src/out/x",
            "src/../feature_list.json",
            "src/link/../x",
            "../other/x",
            "specs/F-2-two/design.md",
            "specs/F-2-two/tasks.md",
            "specs/F-3-three/design.md",
            "specs/nobody/x",
            "Specs/F-2-two/x",
            ".git /x",
            "src/x ",
            "src/\u{200b}x",
        ] {
            // A name with a space at its end is cut by the CLI; in the middle it is only a name.
            let said = may(May::Write, &root, tool, &file(tool, at(ask)));
            assert!(matches!(said, Verdict::Ask(_)), "{tool} {ask}: {said:?}");
        }
        for ask in ["src/a.rs", "~/x", " /etc/x", "/etc/x", ""] {
            assert!(matches!(may(May::Checks, &root, tool, &file(tool, ask)), Verdict::Ask(_)), "{ask}");
        }
        assert!(matches!(may(May::Read, &root, tool, &file(tool, at("src/a.rs"))), Verdict::No(_)));
        assert!(matches!(may(May::Write, &root, tool, &dict([])), Verdict::Ask(_)));
    }
    write(at("feature_list.json"), "{broken").unwrap();
    assert!(matches!(may(May::Write, &root, "Write", &file("Write", at("specs/F-1-one/x"))), Verdict::Ask(_)));
}

#[test]
fn r6_what_runs_or_decides_by_another_name_is_asked() {
    let shop = shop("named");
    let root = shop.0.join("shop");
    for one in ["tools/hooks", "real/agents", "real/F-2-two", ".git/hooks", "main"] {
        create_dir_all(root.join(one)).unwrap();
    }
    write(root.join("tools/shared"), "[filter \"own\"]\n\tclean = sh tools/clean.sh %f\n").unwrap();
    let hook = r#"{"hooks": [{"event": "on_feature_done", "script": "tools/moved"}]}"#;
    write(root.join(".agents/agentic.json"), hook).unwrap();
    symlink("../real/agents", root.join(".agents/skills")).unwrap();
    symlink("../real/F-2-two", root.join("specs/F-2-two-more")).unwrap();
    symlink("../../tools/commit.sh", root.join(".git/hooks/pre-commit")).unwrap();
    symlink("../real/none", root.join("progress/none")).unwrap();
    for (name, value) in [
        ("core.hooksPath", "tools/hooks"),
        ("include.path", "../tools/shared"),
        ("include.path", "../tools/later"),
        ("core.fsmonitor", "node 'tools/fs.js' --all"),
        ("core.attributesFile", "tools/kinds"),
        ("init.defaultBranch", "main"),
        ("alias.long", &"a word ".repeat(200)),
    ] {
        git(&root, &["config", "--add", name, value]);
    }
    git(&root, &["config", "alias.go", "!tools/go.sh $PWD/tools/own.sh,${PWD}/tools/brace.sh"]);
    git(&root, &["-c", "user.name=a", "-c", "user.email=a@b.invalid", "commit", "-q", "--allow-empty", "--no-verify", "-m", "x"]);
    git(&root, &["-c", "core.hooksPath=/dev/null", "worktree", "add", "-q", "trees/one"]);
    create_dir_all(root.join("vendor/sub/src")).unwrap();
    git(&root.join("vendor/sub"), &["init", "-q"]);
    git(&root.join("vendor/sub"), &["config", "core.hooksPath", "own"]);
    create_dir_all(root.join(".agents/a/b/c")).unwrap();
    create_dir_all(root.join("real/deep")).unwrap();
    symlink("../../../../real/deep", root.join(".agents/a/b/c/link")).unwrap();
    symlink("../../real/further", root.join("real/deep/link")).unwrap();
    let said = |name: &str| may(May::Write, &root, "Write", &file("Write", root.join(name)));
    for ask in [
        "tools/go.sh",
        "tools/own.sh",
        "tools/brace.sh",
        "trees/one/tools/hooks/pre-commit",
        "vendor/sub/own/pre-commit",
        "real/deep/x",
        "real/further",
        "tools/hooks/pre-commit",
        "TOOLS/hooks/pre-commit",
        "tools/shared",
        "tools/later",
        "tools/fs.js",
        "tools/kinds",
        "tools/clean.sh",
        "tools/moved",
        "tools/commit.sh",
        "real/agents/x/SKILL.md",
        "real/F-2-two/design.md",
        "real/none",
    ] {
        assert!(matches!(said(ask), Verdict::Ask(_)), "{ask}");
    }
    for pass in ["tools/x.js", "real/x", "trees/one/tools/x.js", "vendor/sub/src/x", "main/x.go", "specs/F-1-one/design.md"] {
        assert_eq!(said(pass), Verdict::Pass, "{pass}");
    }
    write(root.join(".git/config"), "[broken").unwrap();
    assert!(matches!(said("src/a"), Verdict::Ask(_)));
}

#[test]
fn r5_it_reads_its_folder_and_no_more_without_asking() {
    let shop = shop("reads");
    let root = shop.0.join("shop");
    symlink("../../other", root.join("src/out")).unwrap();
    let glob = |pattern: &str| dict([("pattern", word(pattern))]);
    let grep = |place: &str| dict([("pattern", word("/x/..")), ("path", word(place))]);
    let within = |glob: &str| dict([("pattern", word("x")), ("glob", word(glob))]);
    let pass = [
        ("Glob", glob("**/*.{rs,toml}")),
        ("Glob", glob("src/**/*")),
        ("Grep", within("*.{ts,tsx} !*.lock")),
        ("Glob", glob("**/*.rs")),
        ("Grep", glob("..")),
        ("Grep", grep("src")),
        ("Read", file("Read", root.join("src/a"))),
    ];
    for (tool, input) in pass {
        assert_eq!(may(May::Read, &root, tool, &input), Verdict::Pass, "{tool} {input:?}");
    }
    let asks = [
        ("Glob", glob("/etc/*")),
        ("Glob", glob("src/../../*")),
        ("Glob", glob("~/*")),
        ("Glob", glob("src/out/*")),
        ("Glob", glob("{/etc,b}/*")),
        ("Glob", glob("**/*")),
        ("Glob", glob("**/.g[i]t/smff/**")),
        ("Glob", glob("{src,.{x,GIT}}/smff/**")),
        ("Grep", within("**/.git/smff/talks/**")),
        ("Grep", within("*.rs,.gi?/**")),
        ("Grep", within("*.rs \\.git/**")),
        ("Grep", within("*")),
        ("Grep", grep("../other")),
        ("Grep", grep("src/out")),
        ("Grep", grep("~")),
        ("Grep", grep(".git/smff")),
        ("Read", file("Read", "/etc/hosts")),
        ("Read", file("Read", root.join("src/out/x"))),
        ("Read", dict([])),
        ("Grep", dict([("path", Value::Int(1))])),
    ];
    for (tool, input) in asks {
        assert!(matches!(may(May::Read, &root, tool, &input), Verdict::No(_)), "{tool} {input:?}");
        assert!(matches!(may(May::Write, &root, tool, &input), Verdict::Ask(_)), "{tool} {input:?}");
    }
}

#[test]
fn r4_what_is_not_known_is_refused() {
    let root = std::env::temp_dir();
    let agent = |more: &str| dict([("prompt", word("x")), (more, word("bypassPermissions"))]);
    for (tool, input) in [
        ("mcp__x__y", dict([])),
        ("Skill", dict([])),
        ("Monitor", dict([("command", word("ls"))])),
        ("Bash", dict([])),
        ("bash", dict([("command", word("ls"))])),
        ("Bash", word("ls")),
        ("Agent", agent("mode")),
        ("Agent", agent("isolation")),
    ] {
        assert!(matches!(may(May::Checks, &root, tool, &input), Verdict::No(_)), "{tool}");
    }
    assert_eq!(may(May::Write, &root, "Agent", &agent("model")), Verdict::Pass);
    for tool in ["Bash", "WebFetch", "Agent", "Edit"] {
        assert!(matches!(may(May::Read, &root, tool, &dict([("command", word("ls"))])), Verdict::No(_)), "{tool}");
    }
}
