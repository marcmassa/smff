use super::*;
use std::sync::atomic::{AtomicBool, Ordering};
#[cfg(unix)]
#[test]
fn closing_stdout_does_not_cancel_the_deadline() {
    let mut command = Command::new("sh");
    command.args(["-c", "exec 1>&- 2>&-; sleep 2"]);
    let found = Commands::new(1).execute(command, "silent", 1);
    assert!(matches!(found, Err(Trouble::Late(_))));
}

#[test]
fn stops_are_independent() {
    let first = Commands::new(1);
    let second = Commands::new(1);
    first.stop();
    assert!(first.execute(Command::new("git"), "git", 2).is_err());
    let mut cmd = Command::new("git");
    cmd.arg("--version");
    assert!(second.execute(cmd, "git", 2).unwrap().0);
}
#[cfg(unix)]
#[test]
fn a_command_that_lasts_too_long_is_ended_with_all_that_it_started() {
    let mut command = Command::new("sh");
    command.args(["-c", "sleep 30 & sleep 30"]);
    let began = std::time::Instant::now();
    let found = Commands::new(1).execute(command, "a sleep", 1);
    assert_eq!(found, Err(Trouble::Late("a sleep took more than 1 seconds".into())));
    assert!(began.elapsed() < Duration::from_secs(5));
}

#[test]
fn r5_ended_sees_the_end_and_leaves_it_to_who_collects() {
    let mut child = Command::new("sh").args(["-c", "read x; exit 7"]).stdin(Stdio::piped()).spawn().unwrap();
    assert!(!ended(&child).unwrap());
    drop(child.stdin.take());
    let began = std::time::Instant::now();
    while !ended(&child).unwrap() {
        assert!(began.elapsed() < Duration::from_secs(10));
        std::thread::sleep(Duration::from_millis(5));
    }
    // Its number is still its own: a group can be ended by it.
    assert!(ended(&child).unwrap());
    assert_eq!(child.wait().unwrap().code(), Some(7));
    assert!(ended(&child).is_err());
}

#[test]
fn r4_a_killed_command_did_not_answer() {
    let mut command = Command::new("sh");
    command.args(["-c", "echo part; kill -9 $$"]);
    let Err(Trouble::Other(why)) = Commands::new(1).execute(command, "a tool", 5) else { panic!("it gave an answer") };
    assert!(why.starts_with("a tool was killed"), "{why}");
}

#[test]
fn r5_one_that_is_only_stopped_has_not_ended() {
    use rustix::process::{Pid, Signal, WaitId, WaitIdOptions, kill_process, waitid};
    let mut child = Command::new("sleep").arg("30").spawn().unwrap();
    let id = Pid::from_child(&child);
    kill_process(id, Signal::STOP).unwrap();
    // Until the system has stopped it.
    waitid(WaitId::Pid(id), WaitIdOptions::STOPPED | WaitIdOptions::NOWAIT).unwrap();
    let stopped = ended(&child).unwrap();
    kill_process(id, Signal::CONT).unwrap();
    let going = ended(&child).unwrap();
    child.kill().unwrap();
    child.wait().unwrap();
    assert_eq!((stopped, going), (false, false));
}

#[test]
fn r12_a_process_that_starts_at_once_does_not_hold_the_pipe_of_another() {
    let long = AtomicBool::new(true);
    std::thread::scope(|scope| {
        for _ in 0..3 {
            scope.spawn(|| {
                while long.load(Ordering::Relaxed) {
                    let mut sleeps = start(Command::new("/bin/sleep").arg("0.4")).unwrap();
                    std::thread::sleep(Duration::from_millis(1));
                    scope.spawn(move || sleeps.wait());
                }
            });
        }
        let mut held = 0;
        for _ in 0..300 {
            let mut reads = start(Command::new("/bin/cat").stdin(Stdio::piped()).stdout(Stdio::null())).unwrap();
            drop(reads.stdin.take());
            let from = Instant::now();
            reads.wait().unwrap();
            held += usize::from(from.elapsed() > Duration::from_millis(250));
        }
        long.store(false, Ordering::Relaxed);
        assert_eq!(held, 0);
    });
}
