use std::sync::atomic::AtomicU8;
use std::time::Duration;

use super::*;

const LONG: Duration = Duration::from_millis(200);

/// How far the work was when `run` came back, and how long that took.
fn far(work: impl FnOnce(&Turn, &AtomicU8) + Send + 'static) -> (u8, Duration) {
    let (step, began) = (Arc::new(AtomicU8::new(0)), Instant::now());
    let its = Arc::clone(&step);
    run(began + LONG, move |turn| work(turn, &its));
    (step.load(Ordering::SeqCst), began.elapsed())
}

#[test]
fn r8_a_change_that_began_is_finished_and_what_follows_is_not_waited_for() {
    let (step, took) = far(|turn, step| {
        let writing = turn.may_write();
        assert!(writing.is_some());
        thread::sleep(LONG * 2);
        step.store(1, Ordering::SeqCst);
        drop(writing);
        thread::sleep(LONG * 5);
        step.store(2, Ordering::SeqCst);
    });
    assert!(step == 1 && (LONG * 2..LONG * 4).contains(&took), "{step} {took:?}");
    let (_, took) = far(|turn, _| {
        drop(turn.may_write());
        thread::sleep(LONG * 5);
    });
    assert!(took < LONG, "{took:?}");
}

#[test]
fn r8_none_begins_late_and_there_is_one() {
    let answer = Arc::new(AtomicU8::new(0));
    let its = Arc::clone(&answer);
    let (_, took) = far(move |turn, _| {
        thread::sleep(LONG * 2);
        its.store(if turn.may_write().is_some() { 1 } else { 2 }, Ordering::SeqCst);
    });
    assert!((LONG..LONG * 2).contains(&took), "{took:?}");
    while answer.load(Ordering::SeqCst) == 0 {
        thread::sleep(Duration::from_millis(5));
    }
    assert_eq!(answer.load(Ordering::SeqCst), 2);
}

#[test]
fn r8_the_end_and_a_panic_are_not_waited_for() {
    assert!(far(|_, _| ()).1 < LONG);
    assert!(far(|_, _| panic!("of the test")).1 < LONG);
}

#[test]
fn r8_no_program_that_was_asked_is_left_without_being_waited_for() {
    use rustix::process::{Pid, WaitOptions, waitpid};
    // One that ended, two in a turn, one that closes its output and goes on, and one that is killed when the time is over.
    for script in [&["echo $$"][..], &["echo $$", "echo $$"], &["echo $$; exec sleep 30 >&-"], &["echo $$; exec sleep 30"]] {
        let (give, take) = channel();
        let far = far(move |turn, _| {
            for text in script {
                let place = std::env::temp_dir().join(format!("smff-turn-{}-{:?}", std::process::id(), thread::current().id()));
                let said = turn.ask(Command::new("/bin/sh").arg("-c").arg(format!("exec 3>{place:?}; echo $$ >&3; {text}")));
                let _ = give.send((std::fs::read_to_string(&place).unwrap(), said.is_ok()));
                std::fs::remove_file(place).unwrap();
            }
        });
        assert!(far.1 < LONG * 3, "{script:?} {far:?}");
        for _ in script {
            let (pid, _) = take.recv().unwrap();
            let pid = Pid::from_raw(pid.trim().parse().unwrap());
            assert_eq!(waitpid(pid, WaitOptions::NOHANG).err(), Some(rustix::io::Errno::CHILD), "{script:?}");
        }
    }
}

#[test]
fn r8_what_was_killed_at_the_end_is_not_an_empty_answer() {
    let answer = Arc::new(AtomicU8::new(0));
    let its = Arc::clone(&answer);
    far(move |turn, _| {
        let said = turn.ask(Command::new("/bin/sleep").arg("30"));
        its.store(if said.is_err() { 1 } else { 2 }, Ordering::SeqCst);
    });
    while answer.load(Ordering::SeqCst) == 0 {
        thread::sleep(Duration::from_millis(5));
    }
    assert_eq!(answer.load(Ordering::SeqCst), 1);
}
