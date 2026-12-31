use super::*;
use std::cell::Cell;
use std::os::unix::fs::PermissionsExt;

#[test]
fn m4_linux_clock_drift_crosses_midnight_but_not_pid_reuse() {
    let at = "Thu Dec 31 23:59:59 2026";
    assert_eq!(busy::same(at, "Fri Jan  1 00:00:01 2027", true), Some(true));
    assert_eq!(busy::same(at, "Fri Jan  1 00:00:02 2027", true), Some(false));
    assert_eq!(busy::same(at, "Fri Jan  1 00:00:00 2027", false), Some(false));
    assert_eq!(busy::same(at, "bad record", true), None);
}

#[test]
fn m1_real_cargo_rebuild_keeps_the_marker_and_finds_the_next_binary() {
    let r = Repo::new();
    r.put("Cargo.toml", "[package]\nname='app'\nversion='0.1.0'\nedition='2024'\n");
    r.put("src/main.rs", "fn main() {}\n");
    r.put("build.rs", "fn main() {}\n");
    let build = || {
        let out = Command::new(env!("CARGO"))
            .current_dir(&r.work)
            .args(["build", "--offline", "--target-dir", "target"])
            .output()
            .unwrap();
        assert!(out.status.success(), "{}", String::from_utf8_lossy(&out.stderr));
    };
    build();
    r.put("target/input", "save");
    for _ in 0..2 {
        let data = r.check();
        assert_eq!(data.tree.ignored, ["target/input"]);
        assert!(data.tree.builds.contains(Path::new("target/debug/app")));
        assert!(r.apply(&r.ask(true)).unwrap() > 0);
        assert!(r.work.join("target/CACHEDIR.TAG").is_file());
        assert_eq!(fs::read_to_string(r.work.join("target/input")).unwrap(), "save");
        build();
    }
    fs::remove_file(r.work.join("target/debug/app")).unwrap();
    fs::write(r.work.join("target/debug/app"), "my replacement").unwrap();
    r.apply(&r.ask(true)).unwrap();
    assert_eq!(fs::read_to_string(r.work.join("target/debug/app")).unwrap(), "my replacement");
}

#[test]
fn m1_cargo_marker_survives_interrupted_cleanup() {
    let r = Repo::new();
    r.builds();
    r.put("target/.rustc_info.json", "old");
    let mut freed = 0;
    let result = r.ask(true).apply(
        &Project::at(&r.main).unwrap(),
        &mut freed,
        |_| Ok(r.ctx.clone()),
        |_| r.put("target/.rustc_info.json", "changed"),
    );
    assert!(result.is_err());
    assert_eq!(freed, 5);
    assert!(r.work.join("target/CACHEDIR.TAG").is_file());
    assert!(r.apply(&r.ask(true)).unwrap() > 0);
    assert!(!r.work.join("target").exists());
}

#[test]
fn m1_cross_target_and_unrelated_names() {
    let r = Repo::new();
    r.builds();
    let dir = r.work.join("target/aarch64-unknown-linux-musl/release");
    write(dir.join("deps/app-0123456789abcdef"), "program");
    fs::hard_link(dir.join("deps/app-0123456789abcdef"), dir.join("app")).unwrap();
    write(dir.join("my.d"), "manual");
    r.apply(&r.ask(true)).unwrap();
    assert!(!dir.join("app").exists());
    assert!(dir.join("my.d").is_file());
}

#[test]
fn m2_non_cargo_links_and_inaccessible_files_are_unlinked_without_following() {
    let r = Repo::new();
    r.put(".gitignore", "node_modules/\n.venv/\n");
    r.put("package.json", "{}");
    r.put("node_modules/a/target/data", "part of package");
    r.put(".venv/pyvenv.cfg", "info");
    let outside = r.base.join("saved");
    write(&outside, "safe");
    for link in ["node_modules/.bin/a", ".venv/bin/tool"] {
        let path = r.work.join(link);
        fs::create_dir_all(path.parent().unwrap()).unwrap();
        symlink(&outside, path).unwrap();
    }
    fs::set_permissions(r.work.join("node_modules/a/target/data"), fs::Permissions::from_mode(0o000)).unwrap();
    assert!(r.check().tree.ignored.is_empty());
    r.apply(&r.ask(true)).unwrap();
    assert_eq!(fs::read_to_string(&outside).unwrap(), "safe");
    for dir in [".venv", "node_modules"] {
        assert!(!r.work.join(dir).exists());
    }
}

#[test]
fn m2_failed_cleanup_can_still_recognise_the_environment() {
    let r = Repo::new();
    r.put(".gitignore", ".venv/\n");
    r.put(".venv/pyvenv.cfg", "info");
    r.put(".venv/a", "a");
    r.put(".venv/b", "b");
    let mut freed = 0;
    let result =
        r.ask(true).apply(&Project::at(&r.main).unwrap(), &mut freed, |_| Ok(r.ctx.clone()), |_| r.put(".venv/a", "new"));
    assert!(result.is_err());
    assert_eq!(freed, 1);
    assert!(r.work.join(".venv/pyvenv.cfg").exists());
    assert!(r.check().tree.bytes > 1);
}

#[test]
fn m1_last_process_check_and_m7_last_inventory_check() {
    for late_file in [true, false] {
        let r = Repo::new();
        let times = Cell::new(0);
        let mut freed = 0;
        let result = r.ask(false).apply(
            &Project::at(&r.main).unwrap(),
            &mut freed,
            |_| {
                let mut ctx = r.ctx.clone();
                times.set(times.get() + 1);
                if times.get() == 3 {
                    if late_file { r.put("local/late", "saved") } else { ctx.cwd = Some(vec![r.work.clone()]) }
                }
                Ok(ctx)
            },
            |_| {},
        );
        assert!(result.is_err());
        assert!(r.work.exists());
        if late_file {
            assert!(r.work.join("local/late").exists())
        }
    }
}

#[test]
fn m2_submodule_admin_prevents_partial_cleanup() {
    let r = Repo::new();
    r.builds();
    let admin = PathBuf::from(git(&r.work, &["rev-parse", "--absolute-git-dir"]));
    write(admin.join("modules/kept/config"), "");
    r.stays("submodule");
    assert!(r.apply(&r.ask(false)).is_err());
    assert!(r.work.join("target/CACHEDIR.TAG").exists());
}

#[test]
fn m3_unreadable_logs_name_the_problem() {
    let r = Repo::new();
    let project = Project::at(&r.main).unwrap();
    for (name, row) in [
        ("processes.jsonl", "{"),
        ("activity.jsonl", "{"),
        ("activity.jsonl", r#"{"event":"session started","session":"abc","at":"today"}"#),
    ] {
        r.log(name, row);
        let busy = project.busy(&r.ctx).ok();
        let copy = project.measure(&project.entries[1], &r.ctx, busy.as_ref(), &mut HashSet::new(), false);
        assert_eq!(copy.keeps, Some(name));
        assert_eq!(copy.stays, Some(name));
    }
}

#[test]
fn m5_a_nested_copy_only_excludes_its_own_builds() {
    let r = Repo::new();
    git(&r.main, &["worktree", "add", "--detach", r.work.join("local/inside").to_str().unwrap()]);
    r.builds();
    r.put("local/inside/target/CACHEDIR.TAG", "keep");
    r.stays("nested");
    r.apply(&r.ask(true)).unwrap();
    assert!(!r.work.join("target").exists());
    assert!(r.work.join("local/inside/target/CACHEDIR.TAG").exists());
}

#[test]
fn m6_fetch_head_and_m7_worktree_refs_preserve_unmerged_commits() {
    let r = Repo::new();
    let id = git(&r.work, &["commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", "unique"]);
    let admin = PathBuf::from(git(&r.work, &["rev-parse", "--absolute-git-dir"]));
    git(&r.work, &["update-ref", "refs/worktree/private", &id]);
    assert_eq!(r.check().state.only, std::slice::from_ref(&id));
    git(&r.work, &["update-ref", "-d", "refs/worktree/private"]);
    assert_eq!(r.check().stays, None);
    write(admin.join("FETCH_HEAD"), &format!("{id}\t\tbranch 'main' of remote\n"));
    r.stays("only-here");
}

#[test]
fn m7_recheck_session_commit_branch_inventory_and_admin() {
    for event in ["session", "build session", "commit", "branch", "file", "admin"] {
        let r = Repo::new();
        r.builds();
        let admin = PathBuf::from(git(&r.work, &["rev-parse", "--absolute-git-dir"]));
        let since = SystemTime::now();
        let mut freed = 0;
        let result = r.ask(event == "build session").apply(
            &Project::at(&r.main).unwrap(),
            &mut freed,
            |_| {
                let mut ctx = r.ctx.clone();
                if event == "admin" {
                    ctx.since = since
                }
                Ok(ctx)
            },
            |path| {
                if path == Path::new("target") {
                    match event {
                        "session" | "build session" => r.log(
                            "activity.jsonl",
                            r#"{"event":"session started","session":"s","at":"now","worktree":"my copy"}"#,
                        ),
                        "commit" => {
                            git(&r.work, &["commit", "--allow-empty", "-m", "new"]);
                        }
                        "branch" => {
                            git(&r.work, &["branch", "-m", "renamed"]);
                        }
                        "file" => r.put("target/CACHEDIR.TAG", "new"),
                        _ => write(admin.join("another"), "new"),
                    }
                }
            },
        );
        assert!(result.is_err(), "{event}");
        assert_eq!(freed, 10, "{event}");
        assert!(r.work.exists());
    }
}
