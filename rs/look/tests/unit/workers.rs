use super::*;

fn shell(does: &str) -> Command {
    let mut command = Command::new("/bin/sh");
    command.args(["-c", does]);
    command
}

fn is_gone(pid: &str) -> bool {
    let pid = Pid::from_raw(pid.trim().parse().unwrap()).unwrap();
    (0..200).any(|_| {
        thread::sleep(TICK);
        rustix::process::test_kill_process(pid).is_err()
    })
}

#[test]
fn some_looks_at_once_none_with_stuck_disks_and_the_end_kills_them() {
    let workers = Workers::default();
    let folders: Vec<_> = (0..4).map(|_| workers.enter(Kind::Folder).unwrap()).collect();
    let search = workers.enter(Kind::Search).unwrap();
    assert_eq!(workers.enter(Kind::Search).err(), Some("busy"));
    assert_eq!(workers.enter(Kind::Folder).err(), Some("busy"));
    drop((folders, search));
    let creations = [workers.enter(Kind::Creation).unwrap(), workers.enter(Kind::Creation).unwrap()];
    workers.stuck.store(1, Ordering::Release);
    assert_eq!(workers.enter(Kind::Creation).err(), Some("stuck"));
    workers.stuck.store(3, Ordering::Release);
    assert_eq!(workers.enter(Kind::Folder).err(), Some("stuck"));
    drop(creations);
    workers.stuck.store(0, Ordering::Release);
    thread::scope(|scope| {
        let (tell, hear) = std::sync::mpsc::channel();
        let workers = &workers;
        let running = scope.spawn(move || {
            workers.run(Kind::Folder, shell("/bin/sleep 60 & echo $!; wait"), Duration::from_secs(20), |line| {
                tell.send(String::from_utf8(line.to_vec()).unwrap()).map_err(io::Error::other)
            })
        });
        let pid = hear.recv_timeout(Duration::from_secs(5)).unwrap();
        workers.stop();
        assert_eq!(running.join().unwrap(), Ok(false));
        assert!(is_gone(&pid));
    });
    assert_eq!(workers.enter(Kind::Folder).err(), Some("closing"));
}

#[test]
fn the_group_is_killed_at_the_limit_and_after_a_good_end() {
    for (does, limit, ended) in [
        ("trap '' HUP; /bin/sleep 60 >/dev/null & echo $!", 5000, true),
        ("/bin/sleep 60 & echo $!; printf cut; wait", 500, false),
    ] {
        let mut lines = Vec::new();
        let said = Workers::default().run(Kind::Search, shell(does), Duration::from_millis(limit), |line| {
            lines.push(String::from_utf8(line.to_vec()).unwrap());
            Ok(())
        });
        assert_eq!((said, lines.len()), (Ok(ended), 1));
        assert!(is_gone(&lines[0]));
    }
}
