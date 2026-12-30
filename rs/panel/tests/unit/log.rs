use super::*;

#[test]
fn a_log_that_grows_or_is_cut_gives_what_it_has_now() {
    let line =
        |event: &str, second: usize| format!("{{\"v\": 1, \"at\": \"2025-12-21T12:00:0{second}Z\", \"event\": \"{event}\"}}\n");
    let count = |said: &str| {
        let (told, skipped) = events_in("a log of this test", said.as_bytes());
        (told.iter().map(|one| one.at % 60).collect::<Vec<_>>(), skipped)
    };
    let first = line("spec started", 2);
    assert_eq!(count(&first), (vec![2], [0; 3]));
    let half = format!("{first}{}", line("spec started", 1).trim_end());
    assert_eq!(count(&half), (vec![1, 2], [0; 3]));
    assert_eq!(count(&format!("{half}\n \nbroken\n{}", line("other", 3))), (vec![1, 2], [1, 1, 0]));
    assert_eq!(count(&line("spec checked", 5)), (vec![5], [0; 3]));
    assert_eq!(count(""), (vec![], [0; 3]));
}
