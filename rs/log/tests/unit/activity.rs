use std::sync::atomic::{AtomicU32, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

use super::*;
use crate::turn;

/// A folder for a test, which it takes away.
pub fn with_folder(work: impl FnOnce(&Path)) {
    let now = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos();
    // Two threads can see the same time: the clock of macOS counts microseconds.
    static MADE: AtomicU32 = AtomicU32::new(0);
    let made = MADE.fetch_add(1, Ordering::Relaxed);
    let folder = env::temp_dir().join(format!("log-{}-{now}-{made}", std::process::id()));
    fs::create_dir(&folder).unwrap();
    work(&folder);
    fs::remove_dir_all(folder).unwrap();
}

#[test]
fn two_tests_at_once_never_get_the_same_folder() {
    let many = || (0..200).for_each(|_| with_folder(|_| ()));
    std::thread::scope(|all| (0..8).for_each(|_| drop(all.spawn(many))));
}

/// What a work gives with a turn of ten seconds.
pub fn with_turn(work: impl FnOnce(&Turn) -> Found<()> + Send + 'static) -> Found<()> {
    let (give, take) = std::sync::mpsc::channel();
    turn::run(Instant::now() + Duration::from_secs(10), move |turn| give.send(work(turn)).unwrap());
    take.recv().unwrap()
}

#[test]
fn r8_no_line_is_written_when_the_time_is_over() {
    with_folder(|folder| {
        let (place, its) = (folder.join("log"), folder.join("log"));
        let line = || String::from("a\n");
        assert_eq!(with_turn(move |turn| append(&its, line(), turn, None)), Ok(()));
        let its = place.clone();
        let late = with_turn(move |turn| {
            let _taken = turn.may_write();
            append(&its, line(), turn, None)
        });
        assert_eq!(late, Err(Trouble::Late("the time is over".into())));
        assert_eq!(fs::read(place).unwrap(), b"a\n");
    });
}

#[test]
fn r8_a_cut_for_which_there_is_no_time_does_not_begin() {
    with_folder(|folder| {
        let place = folder.join("log");
        fs::write(&place, vec![b'\n'; LIMIT as usize]).unwrap();
        for (left, size) in [(CUT / 2, LIMIT), (CUT * 20, LIMIT / 2 + 1)] {
            let (give, take) = std::sync::mpsc::channel();
            let its = place.clone();
            turn::run(Instant::now() + left, move |turn| give.send(append(&its, "a\n".into(), turn, None).is_ok()).unwrap());
            assert_eq!((take.recv().unwrap(), fs::metadata(&place).unwrap().len()), (size != LIMIT, size));
        }
    });
}

#[test]
fn r8_a_log_that_is_a_device_is_refused() {
    let found = with_turn(|turn| append(Path::new("/dev/null"), "a\n".into(), turn, None));
    assert_eq!(found, wrong("the log is not a file"));
}

#[test]
fn r8_what_another_wrote_after_a_part_stays() {
    with_folder(|folder| {
        let place = folder.join("log");
        for (there, left) in [("one\n{\"v", "one\n"), ("one\n{\"v\ntwo\n", "one\n{\"v\ntwo\n")] {
            fs::write(&place, there).unwrap();
            take_back(&OpenOptions::new().append(true).open(&place).unwrap(), 4, 3).unwrap();
            assert_eq!(fs::read_to_string(&place).unwrap(), left);
        }
    });
}
