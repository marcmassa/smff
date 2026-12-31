use std::fs;

use base::json::parse;
use base::text::from_os;

use super::*;
use crate::activity::tests::{with_folder, with_turn};

fn line(days: i64, title: &str) -> String {
    format!("{{\"at\": \"{}\", \"session\": \"s\", \"id\": \"{title}\", \"title\": \"{title}\"}}\n", before(days * 86_400))
}

#[test]
fn r7_a_title_of_15_days_ago_is_not_given_and_the_next_write_takes_it_away() {
    with_folder(|folder| {
        let (place, name) = (folder.join(FILE), from_os(folder.as_os_str()));
        fs::write(&place, line(15, "old") + "{\"at\": \"20\n" + &line(13, "new")).unwrap();
        let all = parse("{}").unwrap();
        let given = |manifest: Option<&Value>| read(&name, manifest).into_values().collect::<Vec<_>>();
        assert_eq!(given(Some(&all)), ["new"]);
        let its = place.clone();
        with_turn(move |turn| append(&its, line(0, "last"), turn, Some(&before(KEPT)))).unwrap();
        assert_eq!(fs::read_to_string(&place).unwrap().lines().count(), 2);
        assert_eq!(given(Some(&all)), ["last", "new"]);
        for off in [
            r#"{"activity": {"titles": false}}"#,
            r#"{"activity": {"enabled": false, "titles": true}}"#,
            r#"{"activity": false}"#,
        ] {
            assert_eq!(given(parse(off).as_ref()), [""; 0], "{off}");
        }
        assert_eq!(given(None), [""; 0]);
    });
}

#[test]
fn r7_a_title_from_a_clock_that_was_ahead_keeps_no_old_ones() {
    with_folder(|folder| {
        let place = folder.join(FILE);
        fs::write(&place, line(-400, "ahead") + &line(15, "old") + &line(1, "new")).unwrap();
        let its = place.clone();
        with_turn(move |turn| append(&its, line(0, "last"), turn, Some(&before(KEPT)))).unwrap();
        let left = fs::read_to_string(&place).unwrap();
        assert!(left.lines().count() == 2 && left.contains("new") && left.contains("last"), "{left}");
        // The activity log says no limit of days, and keeps each line.
        fs::write(&place, line(-400, "ahead") + &line(15, "old")).unwrap();
        let its = place.clone();
        with_turn(move |turn| append(&its, line(0, "last"), turn, None)).unwrap();
        assert_eq!(fs::read_to_string(&place).unwrap().lines().count(), 3);
    });
}

#[test]
fn r7_the_titles_never_pass_their_size_and_the_newest_stay() {
    with_folder(|folder| {
        let place = folder.join(FILE);
        fs::write(&place, line(1, &"a".repeat(100)).repeat(LIMIT as usize / 250)).unwrap();
        while fs::metadata(&place).unwrap().len() + 300 < LIMIT {
            fs::write(&place, fs::read_to_string(&place).unwrap() + &line(1, &"b".repeat(100))).unwrap();
        }
        for _ in 0..3 {
            let its = place.clone();
            with_turn(move |turn| append(&its, line(0, &"c".repeat(100)), turn, Some(&before(KEPT)))).unwrap();
            assert!(fs::metadata(&place).unwrap().len() < LIMIT);
        }
        let left = fs::read_to_string(&place).unwrap();
        assert!(left.len() as u64 > LIMIT / 3 && left.lines().all(|line| parse(line).is_some()));
        assert_eq!(left.matches("\"c").count(), 6);
    });
}
