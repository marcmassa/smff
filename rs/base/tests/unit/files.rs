use super::*;
use crate::error::Trouble;

#[cfg(unix)]
#[test]
fn a_link_is_followed_only_inside_the_project() {
    use std::os::unix::fs::symlink;
    let home = std::env::temp_dir().join(format!("panel-files-{}", std::process::id()));
    fs::create_dir_all(home.join("in/deep")).unwrap();
    fs::write(home.join("out"), "x").unwrap();
    fs::write(home.join("in/there"), "{\"a\": 1}").unwrap();
    symlink("../out", home.join("in/leaves")).unwrap();
    symlink("deep/../there", home.join("in/stays")).unwrap();
    symlink("round", home.join("in/round")).unwrap();
    for i in 0..LINKS {
        symlink(format!("link{}", i + 1), home.join(format!("in/link{i}"))).unwrap();
    }
    symlink("..", home.join(format!("in/link{LINKS}"))).unwrap();
    let folder = real(&from_os(home.join("in").as_os_str()));
    let folders = [folder.clone()];
    let read = |name: &str| read_bytes(&join(&folder, name), 100, &folders);
    assert_eq!(read("stays"), Ok(b"{\"a\": 1}".to_vec()));
    assert_eq!(read("leaves"), wrong("it is a link that leaves the project"));
    assert!(read("link0/out").is_err());
    assert!(blocked(&folder, "stays"));
    assert!(!blocked(&folder, "there"));
    assert_eq!(read("deep"), wrong("it is not a file"));
    assert!(matches!(read("gone"), Err(Trouble::Missing(_))));
    assert!(matches!(read("round"), Err(Trouble::Other(_))));
    assert_eq!(read_bytes(&join(&folder, "there"), 7, &folders), wrong("it is larger than 0.000007 MB"));
    assert!(load(&join(&folder, "there"), &folders).unwrap().get("a").is_some());
    fs::remove_dir_all(home).unwrap();
}

#[test]
fn a_word_can_be_a_number() {
    assert_eq!(word(Some(&Value::Int(7)), 200).as_deref(), Some("7"));
    assert_eq!(word(Some(&Value::Int(1_000_000_000_000_000)), 200), None);
    assert_eq!(word(Some(&Value::Bool(true)), 200), None);
    assert_eq!(megabytes(LIST), "8");
    assert_eq!(megabytes(524_288), "0.524288");
}

#[test]
fn minimum_integer_is_not_a_short_word() {
    for number in [i64::MIN, i64::MAX, -1_000_000_000_000_000] {
        assert_eq!(word(Some(&Value::Int(number)), 200), None);
    }
    let short = -999_999_999_999_999;
    assert_eq!(word(Some(&Value::Int(short)), 200), Some(short.to_string()));
}

#[test]
fn only_absolute_folders_can_grant_access() {
    let target = real(&from_os(std::env::temp_dir().as_os_str()));
    for invalid in ["", ".", "relative"] {
        assert!(inside(&target, &[invalid.to_owned()]).is_err());
        assert!(inside(&target, &[target.clone(), invalid.to_owned()]).is_err());
    }
    assert!(inside(&target, std::slice::from_ref(&target)).is_ok());
}

#[test]
fn r4_a_look_that_fails_is_no_answer() {
    use std::os::unix::fs::{PermissionsExt, symlink};
    let home = std::env::temp_dir().join(format!("looks-{}", std::process::id()));
    fs::create_dir_all(home.join("closed")).unwrap();
    fs::write(home.join("file"), "x").unwrap();
    symlink("nothing", home.join("link")).unwrap();
    let place = |name: &str| from_os(home.join(name).as_os_str());
    let answers = |name: &str| {
        let place = place(name);
        [is_file(&place), is_folder(&place), is_link(&place), is_there(&place)]
    };
    assert_eq!(answers("file"), [Ok(true), Ok(false), Ok(false), Ok(true)]);
    assert_eq!(answers("closed"), [Ok(false), Ok(true), Ok(false), Ok(true)]);
    assert_eq!(answers("link"), [Ok(false), Ok(false), Ok(true), Ok(true)]);
    assert_eq!(answers("none/x"), [Ok(false), Ok(false), Ok(false), Ok(false)]);
    assert_eq!((mark(&place("none")).unwrap(), mark(&place("file")).unwrap().is_some()), (None, true));
    fs::set_permissions(home.join("closed"), fs::Permissions::from_mode(0o0)).unwrap();
    for name in ["closed/x", "file/x"] {
        assert!(answers(name).iter().all(Result::is_err) && mark(&place(name)).is_err(), "{name}");
    }
    fs::set_permissions(home.join("closed"), fs::Permissions::from_mode(0o700)).unwrap();
    fs::remove_dir_all(&home).unwrap();
}
