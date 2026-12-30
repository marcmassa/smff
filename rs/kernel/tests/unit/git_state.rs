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

#[test]
fn r4_ancestry_uses_the_original_parents() {
    let dir = std::env::temp_dir().join(format!("ancestry-{}", std::process::id()));
    std::fs::create_dir(&dir).unwrap();
    let run = |args: &[&str], input| {
        let reply = git(&dir, args, input).unwrap();
        assert!(reply.well(), "{args:?} {reply:?}");
        reply.text().trim().to_owned()
    };
    run(&["init", "--template=", "-q", "-b", "main"], None);
    let history = b"commit refs/heads/main\ncommitter A <a@b> 1700000000 +0000\ndata 1\na\n\n\
                    commit refs/heads/main\ncommitter A <a@b> 1700000001 +0000\ndata 1\nb\n\ndone\n";
    run(&["fast-import", "--quiet"], Some(history));
    let first = run(&["rev-parse", "HEAD^"], None);
    run(&["replace", "HEAD", &first], None);
    run(&["config", "core.useReplaceRefs", "true"], None);
    let answer = is_ancestor(&dir, &first, "HEAD");
    std::fs::remove_dir_all(dir).unwrap();
    assert!(answer.unwrap());
}

#[test]
fn r5_the_places_of_a_worktree_with_a_line_break_in_its_name() {
    let dir = resolve(&std::env::temp_dir()).join(format!("places-{}", std::process::id()));
    for (main, side) in [("main", "side"), ("ma\nin", "side\n"), ("main\n/.git", "\nside")] {
        let (main, side) = (dir.join(main), dir.join(side));
        std::fs::create_dir_all(&main).unwrap();
        let run = |args: &[&str]| assert!(git(&main, args, None).unwrap().well(), "{args:?}");
        run(&["init", "--template=", "-q", "-b", "main"]);
        run(&["-c", "user.name=a", "-c", "user.email=a@b", "commit", "-q", "--allow-empty", "-m", "a"]);
        run(&["worktree", "add", "-q", "--detach", side.to_str().unwrap()]);
        let (own, other) = (places(&main).unwrap(), places(&side).unwrap());
        assert_eq!(own, [main.clone(), main.join(".git"), main.join(".git")]);
        assert_eq!((&other[0], &other[1], other[2].parent()), (&side, &own[1], Some(own[1].join("worktrees").as_path())));
        assert_eq!((kept(&side, &own[1], &other[2]).unwrap(), kept(&main, &own[1], &other[2]).unwrap()), (true, false));
        std::fs::remove_dir_all(&dir).unwrap();
    }
    assert!(places(Path::new("/")).is_err());
}

#[test]
fn r4_a_clone_with_a_part_of_the_history_is_an_error_and_not_a_no() {
    let dir = resolve(&std::env::temp_dir()).join(format!("shallow-{}", std::process::id()));
    let (root, part) = (dir.join("whole"), dir.join("part"));
    std::fs::create_dir_all(&root).unwrap();
    let run = |place: &Path, args: &[&str]| {
        let said = git(place, args, None).unwrap();
        assert!(said.well(), "{args:?} {said:?}");
        said.text()
    };
    run(&root, &["init", "--template=", "-q", "-b", "main"]);
    for text in ["a", "b", "c", "d", "e"] {
        std::fs::write(root.join("check.sh"), text).unwrap();
        run(&root, &["add", "check.sh"]);
        run(&root, &["-c", "user.name=a", "-c", "user.email=a@b", "-c", "commit.gpgsign=false", "commit", "-qm", text]);
    }
    let all = path_history(&root, "check.sh").unwrap();
    assert_eq!(all.len(), 5);
    let from = format!("file://{}", root.display());
    run(&dir, &["clone", "-q", "--depth=2", &from, part.to_str().unwrap()]);
    assert!(is_ancestor(&part, &all[1], &all[0]).unwrap());
    run(&part, &["fetch", "-q", "--depth=1", "origin", &all[3]]);
    for (what, error) in [
        ("is_ancestor", is_ancestor(&part, &all[3], &all[0]).err()),
        ("path_history", path_history(&part, "check.sh").err()),
        ("historical_versions", historical_versions(&part, "check.sh").err()),
        ("paths_in_history", crate::candidate::paths_in_history(&part, "docs").err()),
    ] {
        let said = error.unwrap_or_else(|| panic!("{what} answers"));
        assert!(said.said().contains("only a part of its history: git fetch --unshallow"), "{what}: {said}");
    }
    run(&part, &["fetch", "-q", "--unshallow"]);
    assert!(is_ancestor(&part, &all[3], &all[0]).unwrap() && !is_ancestor(&part, &all[0], &all[3]).unwrap());
    assert_eq!(path_history(&part, "check.sh").unwrap(), all);
    std::fs::remove_dir_all(dir).unwrap();
}
