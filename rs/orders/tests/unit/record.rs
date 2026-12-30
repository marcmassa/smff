use super::*;
use crate::place::tests::Folder;
use base::json::parse;
use std::process::Command;

fn record(more: &str) -> Record {
    Record::new(parse(&format!(r#"{{"id": "o-1", "result": "running", "pid": 7, "folder": ".", {more}}}"#)).unwrap()).unwrap()
}

#[test]
fn r12_a_record_gives_no_permission_to_write_nor_more_time() {
    let wrote = record(r#""may": "write", "minutes": 1000000000"#);
    assert!(wrote.permission(None).unwrap_err().said().contains("--may=write"));
    assert_eq!(wrote.permission(Some(May::Write)), Ok(May::Write));
    assert_eq!(record(r#""may": "read""#).permission(None), Ok(May::Read));
    assert!(record(r#""may": "all""#).permission(None).is_err());
    for minutes in ["1000000000", "-1", "0", "1440.5", "NaN", "\"x\"", "true", "[]"] {
        assert!(record(&format!(r#""minutes": {minutes}"#)).minutes().is_err(), "{minutes}");
    }
    for (minutes, found) in [("null", 60.0), ("0.5", 0.5), ("1440", 1440.0)] {
        assert_eq!(record(&format!(r#""minutes": {minutes}"#)).minutes(), Ok(found));
    }
}

#[test]
fn r12_a_record_gives_no_folder_of_another_repository() {
    let at = Folder::new("folders");
    for name in ["shop", "other"] {
        assert!(Command::new("git").args(["init", "-q"]).arg(at.0.join(name)).status().unwrap().success());
    }
    std::fs::create_dir(at.0.join("shop/in")).unwrap();
    let common = at.0.join("shop/.git");
    let root = |folder: &str| record("\"new\": false").with([("folder", Value::Text(folder.into()))]).unwrap().root(&common);
    assert_eq!(root("."), Ok(Root::Here(at.0.join("shop"))));
    let other = at.0.join("other");
    assert!(root(other.to_str().unwrap()).unwrap_err().said().ends_with("is not of this repository"));
    assert!(root("../other").is_err() && root("in").is_err() && root("/").is_err());
    assert_eq!(root("../gone"), Ok(Root::Gone(at.0.join("gone"))));
}

#[test]
fn r12_a_record_that_could_end_another_process_is_not_whole_and_a_number_counts_with_its_start() {
    for broken in [
        r#"{"result": "pass", "pid": 7}"#,
        r#"{"result": "pass", "pid": true, "folder": "."}"#,
        r#"{"result": "pass", "pid": 7, "folder": ".", "child": {"pid": 1}}"#,
        r#"{"result": "pass", "pid": 7, "folder": ".", "child": {"pid": -7}}"#,
    ] {
        assert!(Record::new(parse(broken).unwrap()).is_err(), "{broken}");
    }
    let here = i64::from(std::process::id());
    let since = git_state::process_start(here).unwrap().unwrap();
    let said = |since: &str| record(&format!(r#""since": "{since}""#)).with([("pid", Value::Int(here))]).unwrap();
    assert!(said(&since).runs().unwrap());
    assert!(!said("2020-02-29T10:00:00Z").runs().unwrap());
    assert!(!said(&since).with([("result", Value::Text("pass".into()))]).unwrap().runs().unwrap());
    for at in ["1970-01-01T00:00:00Z", "2000-02-29T23:59:59Z", "2026-12-30T04:15:00Z"] {
        assert_eq!(git_state::moment(seconds(at).unwrap()), at);
    }
    assert_eq!(seconds("2026-02-30T00:00:00Z"), None);
}
