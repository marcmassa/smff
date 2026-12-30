use super::*;
use std::ptr::eq;

#[test]
fn slow_has_its_own_room_but_its_duration_still_depends_on_the_count() {
    let readers = Readers::default();
    for (slow, room, time) in [
        (false, &readers.new, PATIENCE),
        (true, &readers.slow, PATIENCE),
        (false, &readers.new, PATIENCE),
        (true, &readers.slow, AGAIN),
        (false, &readers.known, AGAIN),
    ] {
        let (which, duration) = readers.next("a", slow);
        assert!(eq(which, room));
        assert_eq!(duration, time);
    }
    assert!(eq(readers.next("b", false).0, &readers.new));
}

#[test]
fn waiting_ends_when_the_reader_finishes_or_expires_only_once() {
    let room = Room::new(1);
    let held = room.enter(Duration::from_millis(30));
    let next = room.enter(PATIENCE);
    assert!(Instant::now() >= held.until);
    drop(held);
    assert_eq!(*locked(&room.deadlines), [Some(next.until)]);
    drop(next);
    assert_eq!(*locked(&room.deadlines), [None]);
}
