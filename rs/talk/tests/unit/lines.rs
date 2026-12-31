use super::*;
use std::fs;
use std::os::unix::fs::PermissionsExt;
use std::path::PathBuf;

struct Folder(PathBuf);

impl Drop for Folder {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn numbers(bytes: &str) -> Vec<i64> {
    bytes.lines().map(|line| number(line.as_bytes())).collect()
}

#[test]
fn r9_a_talk_has_at_most_five_megabytes_and_only_its_owner_reads_it() {
    let at = Folder(std::env::temp_dir().canonicalize().unwrap().join(format!("talk-lines-{}", std::process::id())));
    fs::create_dir(&at.0).unwrap();
    let talks = Talks::make(&at.0).unwrap();
    let id = talks.begin().unwrap();
    let place = talks.at(&id).join(FILE);
    let mut lines = Lines::open(&talks, &id).unwrap();
    lines.add("agent", vec![("text", word("half")), ("part", Value::Bool(true))]).unwrap();
    lines.add("agent", vec![("text", word("half and half"))]).unwrap();
    lines.over().unwrap();
    assert_eq!(numbers(&fs::read_to_string(&place).unwrap()), [2], "a piece goes with its turn");

    for _ in 0..60 {
        lines.add("result", vec![("text", word("x".repeat(LONG + 1)))]).unwrap();
        assert!(place.metadata().unwrap().len() <= MOST as u64);
    }
    let said = fs::read_to_string(&place).unwrap();
    let left = numbers(&said);
    assert_eq!(left.last(), Some(&62));
    assert!(left[0] > 2 && left.windows(2).all(|two| two[0] + 1 == two[1]), "the oldest go");
    assert!(said.lines().all(|line| parse_bytes(line.as_bytes()).unwrap().get("cut").is_some()), "one that was cut says so");
    let mode = |place: &std::path::Path| place.metadata().unwrap().permissions().mode() & 0o777;
    assert_eq!((mode(&place), mode(&talks.at(&id)), mode(&talks.folder())), (0o600, 0o700, 0o700));

    // One that was cut in the middle, and one that was deleted while the talk is open.
    fs::write(&place, "{\"n\": 70, \"kind\": \"note\"}\n{\"n\": 7").unwrap();
    let mut lines = Lines::open(&talks, &id).unwrap();
    lines.add("note", Vec::new()).unwrap();
    assert_eq!(numbers(&fs::read_to_string(&place).unwrap()), [70, 71]);
    fs::remove_dir_all(talks.at(&id)).unwrap();
    lines.look().unwrap();
    assert_eq!(numbers(&fs::read_to_string(&place).unwrap()), [72]);
    assert_eq!(mode(&place), 0o600);
}
