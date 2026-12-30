use super::*;
use std::fs;
use std::process::Command;

#[test]
fn finishing_after_listing_does_not_veto_other_reads() {
    let home = std::env::temp_dir().join(format!("base-list-{}", std::process::id()));
    fs::create_dir(&home).unwrap();
    let note = home.join("o-finished");
    fs::write(&note, "{}").unwrap();
    let before = listed(&home).unwrap();
    assert_eq!(before, std::slice::from_ref(&note));
    let finish = home.join("finish");
    fs::write(&finish, "rm o-finished && echo ended > marker").unwrap();
    let mut end = Command::new("sh");
    end.arg(&finish).current_dir(&home);
    assert!(crate::process::Commands::new(1).execute(end, "finish", 3).unwrap().0);
    assert!(home.join("marker").is_file() && note.symlink_metadata().is_err());
    let root = from_os(home.as_os_str());
    let answer = check_listed(&home, &root, &[], before, common, Err);
    fs::remove_dir_all(&home).unwrap();
    assert_eq!(answer, Ok(()));
}

#[test]
fn an_incomplete_note_is_a_pending_order_and_requires_a_decision() {
    let dir = std::env::temp_dir().join(format!("base-torn-{}", std::process::id()));
    fs::create_dir(&dir).unwrap();
    fs::write(dir.join("o-writing"), r#"{"folders":["#).unwrap();
    assert!(pending(&dir).unwrap());
    let answer = check(&dir, &from_os(dir.as_os_str()), &[]);
    fs::remove_dir_all(&dir).unwrap();
    assert!(answer.unwrap_err().why().contains("o-writing"));
}
