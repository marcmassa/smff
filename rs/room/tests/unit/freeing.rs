use super::*;
use free::Request;
use std::os::unix::fs::symlink;
#[path = "review.rs"]
mod review;

impl Repo {
    fn ask(&self, builds: bool) -> Request {
        Request { path: self.work.clone(), shown: self.check().digest, builds, ignored: false }
    }
    fn apply(&self, request: &Request) -> Found<u64> {
        let mut bytes = 0;
        request.apply(&Project::at(&self.main)?, &mut bytes, |_| Ok(self.ctx.clone()), |_| {})?;
        Ok(bytes)
    }
}

#[test]
fn r4_only_builds_keep_private_inputs_manual_builds_and_changes() {
    let r = Repo::new();
    r.builds();
    r.put("target/input", "secret");
    r.put("target/debug/private", "secret");
    r.put("build/input", "mine");
    r.put("file", "edits");
    let request = r.ask(true);
    assert_eq!(r.apply(&request).unwrap(), 5);
    for path in ["target/input", "target/debug/private", "build/input", "file"] {
        assert!(r.work.join(path).exists())
    }
    assert!(r.work.join("target/CACHEDIR.TAG").exists());
    assert!(r.apply(&request).is_err());
    assert_eq!(r.check().tree.bytes, 0);
}

#[test]
fn r4_main_may_free_builds_but_never_the_copy() {
    let r = Repo::new();
    write(r.main.join("target/CACHEDIR.TAG"), "cache");
    let project = Project::at(&r.main).unwrap();
    let data = project.measure(&project.entries[0], &r.ctx, Some(&project.busy(&r.ctx).unwrap()), &mut HashSet::new(), false);
    let mut request = Request { path: r.main.clone(), shown: data.digest, builds: false, ignored: false };
    assert!(r.apply(&request).is_err());
    request.builds = true;
    assert_eq!(r.apply(&request).unwrap(), 5);
    assert!(r.main.join("file").exists());
}
#[test]
fn r4_free_ignored_requires_confirmation_and_keeps_stash_and_branch() {
    let r = Repo::new();
    r.put("file", "my pending work");
    git(&r.work, &["stash", "push"]);
    let stash = git(&r.work, &["rev-parse", "refs/stash"]);
    r.builds();
    r.put("target/input", "my input");
    let mut request = r.ask(false);
    assert!(r.apply(&request).unwrap_err().said().contains("--with-ignored"));
    assert!(r.work.join("target/CACHEDIR.TAG").exists());
    request.ignored = true;
    let size = r.check().tree.size;
    assert_eq!(r.apply(&request).unwrap(), size);
    assert!(!r.work.exists());
    assert_eq!(git(&r.main, &["rev-parse", "refs/stash"]), stash);
    assert_eq!(git(&r.main, &["rev-parse", "topic"]), git(&r.main, &["rev-parse", "main"]));
    assert!(r.apply(&request).is_err());
}

#[test]
fn r5_a_new_ignored_file_requires_a_new_inventory() {
    let r = Repo::new();
    r.builds();
    let mut request = r.ask(false);
    request.ignored = true;
    r.put("local/late", "keep");
    assert!(r.apply(&request).is_err());
    assert!(r.work.join("target/CACHEDIR.TAG").exists());
    assert!(r.work.join("local/late").exists());
}

#[test]
fn r5_a_file_arriving_during_cleanup_survives_even_with_consent() {
    let r = Repo::new();
    r.builds();
    let mut request = r.ask(false);
    request.ignored = true;
    let mut freed = 0;
    let result = request.apply(
        &Project::at(&r.main).unwrap(),
        &mut freed,
        |_| Ok(r.ctx.clone()),
        |path| {
            if path == Path::new("target") {
                r.put("local/just now", "keep")
            }
        },
    );
    assert!(result.is_err());
    assert_eq!(freed, 10);
    assert_eq!(fs::read_to_string(r.work.join("local/just now")).unwrap(), "keep");
}
#[test]
fn r5_links_cannot_replace_the_copy_or_a_build() {
    let r = Repo::new();
    r.builds();
    let request = r.ask(true);
    let target = r.work.join("target");
    let other = r.base.join("saved");
    fs::rename(&target, &other).unwrap();
    symlink(&other, &target).unwrap();
    assert!(r.apply(&request).is_err());
    assert!(other.join("CACHEDIR.TAG").exists());
    fs::remove_file(&target).unwrap();
    fs::rename(&other, &target).unwrap();
    let request = r.ask(false);
    fs::rename(&r.work, &other).unwrap();
    symlink(&other, &r.work).unwrap();
    assert!(r.apply(&request).is_err());
    assert!(other.join("target/CACHEDIR.TAG").exists());
}
#[test]
fn r5_failure_in_the_middle_leaves_the_copy_and_counts_only_unlinked_bytes() {
    let r = Repo::new();
    r.builds();
    let mut freed = 0;
    let mut once = false;
    let result = r.ask(false).apply(
        &Project::at(&r.main).unwrap(),
        &mut freed,
        |_| Ok(r.ctx.clone()),
        |_| {
            if !once {
                r.put("target/CACHEDIR.TAG", "replaced");
                once = true
            }
        },
    );
    assert!(result.is_err());
    assert_eq!(freed, 5);
    assert_eq!(fs::read_to_string(r.work.join("target/CACHEDIR.TAG")).unwrap(), "replaced");
    assert!(r.work.join("file").exists());
}
#[test]
fn r5_never_release_when_in_use_or_when_a_build_is_tracked() {
    let mut r = Repo::new();
    r.builds();
    git(&r.work, &["add", "-f", "target/CACHEDIR.TAG"]);
    assert_eq!(r.check().tree.bytes, 0);
    git(&r.work, &["restore", "--staged", "target/CACHEDIR.TAG"]);
    let request = r.ask(true);
    r.ctx.cwd = Some(vec![r.work.clone()]);
    assert!(r.apply(&request).is_err());
    r.ctx.cwd = Some(vec![]);
    let turn = Orders::make(&r.main.join(".git")).unwrap().lock(&r.work, "other", May::Read, &[]).unwrap();
    assert!(r.apply(&request).is_err());
    turn.free().unwrap();
    assert!(r.work.join("target/CACHEDIR.TAG").exists());
}
#[test]
fn r7_an_order_or_talk_can_only_list_and_there_is_no_force() {
    for verb in ["--builds", "--free"] {
        let mut args = vec![verb.into(), "/copy".into(), "--shown".into(), "a".repeat(64)];
        assert!(options(&args, true).is_err());
        assert!(options(&args, false).is_ok());
        args.push("--force".into());
        assert!(options(&args, false).is_err());
        assert!(options(&args[..2], false).is_err());
    }
    assert!(options(&["--json".into()], true).is_ok());
    assert!(options(&["--shown".into()], false).is_err());
}

#[test]
fn r4_only_cargo_incremental_metadata_counts_as_build_output() {
    let r = Repo::new();
    r.builds();
    let output = "target/debug/incremental/unit-0123/s-1234/metadata.rmeta";
    let keep = "target/debug/incremental/unit-0123/private/metadata.rmeta";
    let personal = "target/debug/incremental/private/s-mine/metadata.rmeta";
    let missing_id = "target/debug/incremental/private-/s-mine/metadata.rmeta";
    r.put(output, "bytes");
    let kept = [missing_id, personal, keep];
    for path in kept {
        r.put(path, "mine");
    }
    let copy = r.check();
    assert_eq!(copy.tree.ignored, kept);
    assert_eq!(copy.tree.bytes, 10);
    assert_eq!(r.apply(&r.ask(true)).unwrap(), 10);
    assert!(!r.work.join(output).exists());
    for path in kept {
        assert_eq!(fs::read(r.work.join(path)).unwrap(), b"mine");
    }
}

#[test]
fn r4_generated_pages_need_the_build_record_path_and_bytes() {
    PAGES.get_or_init(|| sha256(b"generated"));
    let r = Repo::new();
    r.builds();
    let output = "target/debug/build/panel/fe5034cc9b84a865/out/pages.rs";
    let legacy = "target/release/build/panel-fe5034cc9b84a865/out/pages.rs";
    let keep = [
        "target/debug/build/other/fe5034cc9b84a865/out/pages.rs",
        "target/debug/build/panel/fe5034cc9b84a865/out/notes.rs",
        "target/debug/build/panel/mine/out/pages.rs",
        "target/debug/build/panel-0123456789abcdef/out/pages.rs",
    ];
    for path in [output, legacy, keep[0], keep[1], keep[2]] {
        r.put(path, "generated");
    }
    r.put(keep[3], "user edit");
    let mut expected = keep;
    expected.sort();
    assert_eq!(r.check().tree.ignored, expected);
    let shown = r.ask(true);
    r.put(output, "user edit");
    assert!(r.apply(&shown).is_err());
    assert_eq!(fs::read(r.work.join(output)).unwrap(), b"user edit");
    r.put(output, "generated");
    assert_eq!(r.apply(&r.ask(true)).unwrap(), 23);
    for path in [output, legacy] {
        assert!(!r.work.join(path).exists());
    }
    for path in keep {
        assert!(r.work.join(path).is_file());
    }
}

#[test]
fn r4_generated_pages_never_follow_links_or_remove_shared_files() {
    use std::os::unix::fs::PermissionsExt;
    let r = Repo::new();
    r.builds();
    PAGES.get_or_init(|| sha256(b"generated"));
    let normal = "target/debug/build/panel/fe5034cc9b84a865/out/pages.rs";
    let link = "target/debug/build/panel/0123456789abcdef/out/pages.rs";
    let exe = "target/debug/build/panel/123456789abcdef0/out/pages.rs";
    r.put(exe, "generated");
    fs::set_permissions(r.work.join(exe), fs::Permissions::from_mode(0o755)).unwrap();
    r.put(normal, "generated");
    fs::hard_link(r.work.join(normal), r.work.join("target/local")).unwrap();
    fs::create_dir_all(r.work.join(link).parent().unwrap()).unwrap();
    symlink(r.work.join(normal), r.work.join(link)).unwrap();
    assert_eq!(r.apply(&r.ask(true)).unwrap(), 5);
    assert!(r.work.join(link).is_symlink());
    assert!(r.work.join(exe).exists());
    assert_eq!(fs::read(r.work.join(normal)).unwrap(), b"generated");
}

#[test]
fn r4_build_script_needs_a_cargo_hash_and_out_is_not_a_blanket_rule() {
    let r = Repo::new();
    r.builds();
    let script = "target/debug/build/x/mine/out/build_script_build";
    let generated = "target/debug/build/x/fe5034cc9b84a865/out/pages.rs";
    r.put(script, "mine");
    r.put(generated, "keep");
    assert_eq!(r.check().tree.ignored, [generated, script]);
    assert_eq!(r.apply(&r.ask(true)).unwrap(), 5);
    assert_eq!(fs::read(r.work.join(script)).unwrap(), b"mine");
    assert_eq!(fs::read(r.work.join(generated)).unwrap(), b"keep");
}

#[test]
fn r4_cargo_layout_and_hardlinks_do_not_hide_personal_files() {
    let r = Repo::new();
    r.builds();
    let output = "target/debug/build/room/fe5034cc9b84a865/out/libroom-fe5034cc9b84a865.rmeta";
    r.put(output, "bytes");
    r.put("target/debug/deps/note-1234567890123456.txt", "mine");
    r.put("target/debug/build/room/fe5034cc9b84a865/out/README", "user");
    let other = r.work.join("target/debug/deps/libunit-a123456789abcdef.rlib");
    fs::hard_link(other, r.work.join("target/debug/deps/libunit-0123456789abcdef.rlib")).unwrap();
    let data = r.check();
    assert_eq!(data.tree.ignored.len(), 2);
    assert_eq!(data.tree.bytes, 10);
    assert_eq!(r.apply(&r.ask(true)).unwrap(), 10);
    assert!(r.work.join("target/debug/deps/note-1234567890123456.txt").exists());
    assert!(!r.work.join(output).exists());
}

#[test]
fn r5_a_bare_repository_inside_a_build_is_protected() {
    let r = Repo::new();
    r.builds();
    git(&r.work, &["init", "--bare", "--template=", "target/archive"]);
    r.stays("nested");
    assert!(r.apply(&r.ask(true)).is_err());
}
