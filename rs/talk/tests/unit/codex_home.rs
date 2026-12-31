use super::*;
use std::fs::{self, Permissions};
use std::os::unix::fs::PermissionsExt;

/// A place with an invented home of Codex, which has a rule, and the folder of settings.
fn place(name: &str) -> (PathBuf, PathBuf, PathBuf) {
    let at = std::env::temp_dir().canonicalize().unwrap().join(format!("talk-home-{name}-{}", std::process::id()));
    let (theirs, base) = (at.join("codex"), at.join("settings/smff"));
    for folder in ["rules", "sessions", "thread-writer-locks"] {
        fs::create_dir_all(theirs.join(folder)).unwrap();
    }
    fs::write(theirs.join("rules/default.rules"), "prefix_rule(pattern=[\"git\"], decision=\"allow\")\n").unwrap();
    fs::write(theirs.join("auth.json"), "login").unwrap();
    (at, theirs, base)
}

#[test]
fn r4_it_needs_a_folder_only_with_rules_and_says_what_is_missing_for_it() {
    let (at, theirs, _) = place("needs");
    let system = at.join("etc/config.toml");
    assert_eq!(needs(&theirs, &system), Ok(true));
    fs::create_dir_all(at.join("etc/rules")).unwrap();
    fs::write(at.join("etc/rules/all.rules"), "prefix_rule(pattern=[\"git\"], decision=\"allow\")\n").unwrap();
    assert!(needs(&theirs, &system).unwrap_err().to_string().contains("etc/rules/all.rules"));
    fs::remove_dir_all(at.join("etc")).unwrap();
    fs::remove_dir(theirs.join("thread-writer-locks")).unwrap();
    assert!(needs(&theirs, &system).unwrap_err().to_string().contains("in a terminal"));
    fs::remove_file(theirs.join("auth.json")).unwrap();
    assert!(needs(&theirs, &system).unwrap_err().to_string().contains("keyring"));
    fs::write(theirs.join("rules/default.rules"), "# nothing\n").unwrap();
    assert_eq!(needs(&theirs, &system), Ok(false));
    fs::remove_dir_all(&at).unwrap();
}

#[test]
fn r4_its_folder_is_only_of_the_person_and_what_is_not_ours_stays() {
    let (at, theirs, base) = place("made");
    let root = at.join("shop");
    let own = made(&theirs, &base, &root).unwrap();
    assert_eq!(made(&theirs, &base, &root).unwrap(), own);
    assert_eq!(own.metadata().unwrap().mode() & 0o777, 0o700);
    assert!(!own.join("rules").exists() && LINKS.iter().all(|name| own.join(name).read_link().unwrap() == theirs.join(name)));
    for writable in [&at, &base, &own] {
        assert!(made(&theirs, &base, writable).is_err(), "{}", writable.display());
    }

    let (link, other) = (own.join("auth.json"), at.join("other"));
    fs::write(&other, "other").unwrap();
    fs::remove_file(&link).unwrap();
    symlink(&other, &link).unwrap();
    assert!(made(&theirs, &base, &root).is_err());
    assert_eq!(link.read_link().unwrap(), other);
    fs::remove_file(&link).unwrap();
    fs::write(&link, "a file").unwrap();
    assert!(made(&theirs, &base, &root).is_err());
    assert_eq!(fs::read_to_string(&link).unwrap(), "a file");
    fs::remove_file(&link).unwrap();
    fs::set_permissions(&own, Permissions::from_mode(0o755)).unwrap();
    assert!(made(&theirs, &base, &root).is_err() && !link.exists());
    fs::remove_dir_all(&own).unwrap();
    symlink(&theirs, &own).unwrap();
    assert!(made(&theirs, &base, &root).is_err());
    assert_eq!(fs::read_to_string(theirs.join("auth.json")).unwrap(), "login");
    fs::remove_dir_all(&at).unwrap();
}
