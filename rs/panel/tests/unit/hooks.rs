use super::*;
use std::fs;
use std::os::unix::fs::PermissionsExt;

fn write(root: &str, name: &str, text: &str) {
    let place = path(&join(root, name));
    fs::create_dir_all(place.parent().unwrap()).unwrap();
    fs::write(place, text).unwrap();
}

fn catalogue(insight: &str, program: &str) -> String {
    format!(
        r#"{{"modules": {{"insight": {{"paths": ["{insight}"], "listeners": ["{LISTENER}"]}}, "program": {{"paths": [{program}]}}}}}}"#
    )
}

#[test]
fn r25_mixed_clis_keep_their_own_sessions_and_subagents() {
    let mut raw = crate::raw::Raw::new("shop".into(), "shop".into(), 20);
    let events = Arc::make_mut(&mut raw.events);
    let mut add = |agent: &str, event, session: &str| {
        let mut fields = vec![("session", Value::Text(session.into()))];
        if matches!(event, "agent started" | "agent finished") {
            fields.push(("id", Value::Text("child".into())));
        }
        events.push(Arc::new(Event {
            event,
            at: events.len() as i64,
            feature: None,
            agent: agent.into(),
            worktree: None,
            fields,
        }));
    };
    for cli in [CLAUDE, CODEX, "third-cli"] {
        for event in ["session started", "turn started", "agent started"] {
            add(cli, event, "same");
        }
    }
    add(CODEX, "turn started", "child");
    add("fourth-cli", "turn started", "child");
    add(CLAUDE, "session finished", "same");
    add(CODEX, "agent finished", "same");
    let rows = crate::swarm::worked(&raw, 20);
    let state = |cli: &str, agent| {
        rows.iter().filter(|one| one.cli == cli && one.is_agent() == agent).map(|one| one.working).collect::<Vec<_>>()
    };
    for (cli, session, child) in [(CLAUDE, false, false), (CODEX, true, false), ("third-cli", true, true)] {
        assert_eq!(state(cli, false), [Some(session)], "{cli} session");
        assert_eq!(state(cli, true), [Some(child)], "{cli} child");
    }
    assert_eq!(state("fourth-cli", false), [Some(true)]);
}

#[test]
fn r25_a_cli_with_recorded_turns_needs_no_builtin_adapter() {
    let place = std::env::temp_dir().join(format!("smff-cli-log-{}", std::process::id()));
    fs::create_dir(&place).unwrap();
    let root = from_os(place.canonicalize().unwrap().as_os_str());
    write(&root, WRITER, "");
    let manifest = base::json::parse_bytes(br#"{"target_clis":["cursor","opencode"]}"#).unwrap();
    let event = |agent: &str, event| {
        Arc::new(Event {
            event,
            at: 1,
            feature: None,
            agent: agent.into(),
            worktree: None,
            fields: vec![("session", Value::Text("one".into()))],
        })
    };
    let told = [
        event("third-cli", "turn started"),
        event("cursor", "turn finished"),
        event("builder", "checks finished"),
        event("third-cli", "session finished"),
        event("unknown", "session started"),
        event("partial", "session started"),
    ];
    let got = clis(&root, Some(&manifest), &told);
    fs::remove_dir_all(place).unwrap();
    let result: Vec<_> = got.iter().map(|one| (one.cli.as_str(), one.declared, one.recorded, one.reason.as_deref())).collect();
    assert_eq!(
        result,
        [
            ("cursor", true, Some(true), None),
            ("opencode", true, Some(false), Some("no-hooks")),
            ("partial", false, Some(false), Some("turns")),
            ("third-cli", false, Some(true), None),
        ]
    );
}

#[test]
fn r10_who_writes_the_log_is_the_python_or_a_program_that_can_run() {
    let place = std::env::temp_dir().join(format!("smff-hooks-{}", std::process::id()));
    fs::create_dir_all(place.join("project")).unwrap();
    let above = from_os(place.canonicalize().unwrap().as_os_str());
    let (root, store) = (join(&above, "project"), join(&above, "store"));
    let home = [root.clone()];
    let rights = |place: &str, mode| fs::set_permissions(path(place), fs::Permissions::from_mode(mode)).unwrap();
    let why = || uninstalled(&root, &home).map(|lost| lost.0);
    assert_eq!(why(), Some("version"));
    write(&root, CATALOGUE, &catalogue(WRITER, r#"".agents/program/""#));
    assert_eq!(why(), Some("insight"));
    fs::create_dir_all(path(&join(&root, WRITER))).unwrap();
    assert_eq!(why(), Some("insight"), "a folder is not the file");
    fs::remove_dir(path(&join(&root, WRITER))).unwrap();
    write(&root, WRITER, "");
    write(&root, BOOTSTRAP, "");
    assert_eq!(uninstalled(&root, &home).unwrap().1.unwrap(), BOOTSTRAP, "it cannot be run");
    rights(&join(&root, BOOTSTRAP), 0o755);
    assert_eq!(why(), None);
    write(&root, MANIFEST, "{");
    assert_eq!(uninstalled(&root, &home).unwrap().1.unwrap(), MANIFEST);
    write(&root, MANIFEST, "{}");
    write(&root, ".harness/activity.jsonl/x", "");
    assert_eq!(why(), Some("unreadable"), "the log is a folder");
    fs::remove_dir_all(path(&join(&root, ".harness"))).unwrap();
    write(&root, CATALOGUE, &catalogue(LISTENER, r#"".agents/program/""#));
    assert_eq!(why(), Some("version"));
    write(&root, CATALOGUE, &catalogue(LISTENER, ""));
    assert_eq!(why(), Some("version"), "the bootstrap.sh of before");
    write(&root, BOOTSTRAP, "run_program on-agent"); // the Python was kept, and nobody calls it
    assert_eq!(why(), Some("insight"));
    write(&root, LISTENER, "");
    assert_eq!(why(), Some("program"));
    write(&root, CATALOGUE, &catalogue(LISTENER, "").replace("listeners", "others"));
    assert_ne!(why(), Some("program"), "nobody tells activity.py");
    fs::remove_file(path(&join(&root, LISTENER))).unwrap();
    write(&root, "docs/telemetry.md", "");
    let of_now = format!(
        r#"{{"modules": {{"insight": {{"paths": ["docs/telemetry.md"], "listeners": ["{HEARS}"]}}, "program": {{"paths": []}}}}}}"#
    );
    write(&root, CATALOGUE, &of_now);
    assert_eq!(why(), Some("program"), "a project without the Python");

    let source = "a".repeat(64);
    let system = if cfg!(target_os = "macos") { "darwin" } else { std::env::consts::OS };
    let target = format!("{}-{system}", std::env::consts::ARCH);
    let program = sha256(b"a program");
    let (binary, receipt) = (join(&store, &program), join(&store, &format!("{source}.{target}")));
    write(&root, SOURCE, &format!("{source}\nuncommitted\n"));
    write(&store, &program, "a program");
    write(&above, &format!("store/{source}.{target}"), &format!("{source}\n{target}\n{program}\n"));
    let yes = |store: &str| served(&root, &home, store) == Some(true);
    rights(&store, 0o700);
    rights(&binary, 0o700);
    assert!(!yes(&store), "there is no record");
    write(&root, "rs/build.sh", "");
    assert!(!yes(&store), "a project with code in rs/ is no checkout");
    write(&root, "rs/smff/Cargo.toml", "");
    assert!(yes(&store), "a checkout of SMFF needs none");
    fs::remove_dir_all(path(&join(&root, "rs"))).unwrap();
    write(&root, LAUNCHER, "a launcher");
    let kept = |text: &str| {
        let files = [(LAUNCHER, sha256(text.as_bytes())), (SOURCE, sha256(format!("{source}\nuncommitted\n").as_bytes()))];
        let files = files.map(|(name, digest)| format!(r#""{name}": {{"sha256": "{digest}"}}"#)).join(", ");
        write(&root, INVENTORY, &format!(r#"{{"files": {{{files}}}}}"#));
    };
    kept("another");
    assert!(!yes(&store), "a launcher that is not the one of SMFF is not used");
    kept("a launcher");
    assert!(yes(&store));
    for (changed, mode, before) in
        [(&binary, 0o600, 0o700), (&store, 0o750, 0o700), (&store, 0o1700, 0o700), (&above, 0o777, 0o755)]
    {
        rights(changed, mode);
        assert!(!yes(&store), "{changed} {mode:o}");
        rights(changed, before);
        assert!(yes(&store));
    }
    for file in [&binary, &receipt] {
        let other = join(&store, "other");
        fs::rename(path(file), path(&other)).unwrap();
        std::os::unix::fs::symlink(path(&other), path(file)).unwrap();
        assert!(!yes(&store), "{file} is a link");
        fs::rename(path(&other), path(file)).unwrap();
    }
    #[cfg(target_os = "macos")]
    for file in [&above, &store, &receipt, &binary] {
        let acl = |args: &[&str]| {
            assert!(std::process::Command::new("/bin/chmod").args(args).arg(path(file)).status().unwrap().success())
        };
        acl(&["+a", "everyone allow write"]);
        assert!(!yes(&store), "{file} has an ACL");
        acl(&["-N"]);
    }
    let inside = join(&root, "store");
    fs::rename(path(&store), path(&inside)).unwrap();
    assert!(!yes(&inside), "the store is in the project");
    fs::rename(path(&inside), path(&store)).unwrap();
    assert!(yes(&store));
    write(&store, &program, "another program");
    assert!(!yes(&store), "a program that was changed is not run");
    fs::remove_dir_all(place).unwrap();
}

#[test]
fn r10_a_file_that_cannot_be_read_is_named_and_a_pipe_is_not_waited_for() {
    let place = std::env::temp_dir().join(format!("smff-pipes-{}", std::process::id()));
    fs::create_dir_all(place.join("project")).unwrap();
    let above = from_os(place.canonicalize().unwrap().as_os_str());
    let root = join(&above, "project");
    write(&above, "outside", "");
    for name in [BOOTSTRAP, CATALOGUE, MANIFEST, INVENTORY] {
        let file = join(&root, name);
        write(&root, name, "");
        let why = |said: &str| {
            assert_eq!(
                uninstalled(&root, std::slice::from_ref(&root)),
                Some(("unreadable", Some(name.into()), Some(said.into())))
            );
            fs::remove_file(path(&file)).unwrap();
        };
        fs::remove_file(path(&file)).unwrap();
        assert!(std::process::Command::new("mkfifo").arg(path(&file)).status().unwrap().success());
        why("it is not a file");
        std::os::unix::fs::symlink(path(&join(&above, "outside")), path(&file)).unwrap();
        why("it is a link that leaves the project");
    }
    fs::remove_dir_all(place).unwrap();
}

#[test]
fn r10_what_changes_in_a_file_of_the_store_is_seen() {
    let place = std::env::temp_dir().join(format!("smff-marks-{}", std::process::id()));
    let store = from_os(place.as_os_str());
    write(&store, "a program", "one");
    let marks = || kept(&store).iter().map(|place| mark(place)).collect::<Vec<_>>();
    let seen = marks();
    assert!(seen.len() == 2 && seen == marks());
    fs::set_permissions(place.join("a program"), fs::Permissions::from_mode(0o600)).unwrap();
    assert_ne!(marks(), seen);
    fs::remove_dir_all(place).unwrap();
    assert_eq!(kept(&store), std::slice::from_ref(&store), "one that is not there has its mark too");
}

#[test]
fn r10_a_tool_of_the_launcher_that_is_missing_or_fails_is_no_yes() {
    let folder = std::env::temp_dir().join(format!("smff-tools-{}", std::process::id()));
    let name = from_os(folder.as_os_str());
    let all = std::env::var_os("PATH").unwrap();
    let with = || std::env::join_paths([folder.clone()].into_iter().chain(std::env::split_paths(&all))).unwrap();
    assert!(tools(&all));
    assert!(!tools("".as_ref()));
    for (tool, text) in [("find", "exit 1"), ("sha256sum", "exit 1"), ("sha256sum", "echo wrong")] {
        write(&name, tool, &format!("#!/bin/sh\n{text}\n"));
        fs::set_permissions(folder.join(tool), fs::Permissions::from_mode(0o755)).unwrap();
        assert!(!tools(&with()), "{tool}: {text}");
        fs::remove_file(folder.join(tool)).unwrap();
    }
    assert!(tools(&with()));
    fs::remove_dir_all(folder).unwrap();
}

#[test]
fn no_program_is_taken_from_a_project_nor_from_its_copies() {
    let root = std::env::temp_dir().canonicalize().unwrap().join(format!("panel-outside-{}", std::process::id()));
    let (project, copy, other) = (root.join("shop"), root.join("apart/copy"), root.join("bin"));
    let record = project.join(".git/worktrees/copy");
    for folder in [&record, &copy, &other] {
        std::fs::create_dir_all(folder).unwrap();
    }
    std::fs::write(record.join("gitdir"), format!("{}\n", copy.join(".git").display())).unwrap();
    std::os::unix::fs::symlink(&project, root.join("link")).unwrap();
    let listed = [root.join("link"), root.join("gone")].map(|one| one.to_str().unwrap().to_string());
    let excluded = crate::bridge::for_roots(&listed, |_| Vec::new(), &[]);
    let is_out = [&project, &copy, &root.join("gone"), &other].map(|folder| excluded.contains(&folder.join("git")));
    std::fs::remove_dir_all(root).unwrap();
    assert_eq!(is_out, [true, true, true, false]);
}
