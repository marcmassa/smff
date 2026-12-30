use super::*;
use crate::values::Said;
use std::time::Duration;

#[test]
#[cfg(unix)]
fn a_timed_out_destination_cannot_look_free() {
    let creation = Creation::default();
    let mut sleep = Command::new("/bin/sleep");
    sleep.arg("30");
    let answer = creation.destination(Ok(sleep), Duration::from_millis(50));
    assert_eq!(answer.get("why"), Some(&"silent".said()));
    assert_eq!(answer.get("folder"), Some(&Value::Null));
    assert_eq!(Kind::Creation.limit(), Duration::from_secs(10));
}
#[test]
fn only_a_silent_folder_waits_before_the_next_fleet_read() {
    let creation = Creation::default();
    let roots = vec!["/dead".to_string(), "/alive".to_string()];
    let read = |root: &str, _: &Workers, _: Duration| {
        if root == "/dead" { Err("silent") } else { Ok(dict!("root" => root)) }
    };
    let rows = creation.steps(&roots, false, read);
    assert_eq!(rows[0].get("why"), Some(&"silent".said()));
    assert_eq!(rows[0].get("can").unwrap().list().unwrap().len(), 0);
    let rows = creation.steps(&roots, false, |root, _, _| {
        assert_eq!(root, "/alive");
        Err("stuck")
    });
    assert_eq!(rows[0].get("why"), Some(&"stuck".said()));
    assert_eq!(rows[1].get("why"), Some(&"silent".said()));
    let ok = |root: &str, _: &Workers, _: Duration| Ok(dict!("root" => root));
    creation.steps(&roots[..1], true, ok);
    assert_eq!(creation.steps(&roots, false, ok)[0].get("root"), Some(&"/dead".said()));
}
#[test]
#[cfg(unix)]
fn a_stalled_process_does_not_hold_a_direct_read_or_discard_its_sibling() {
    let creation = Creation::default();
    let roots = vec!["dead".to_string(), "ok".to_string()];
    let (send, receive) = std::sync::mpsc::channel();
    std::thread::scope(|scope| {
        let slow = scope.spawn(|| {
            creation.steps(&roots, false, |root, workers, _| {
                if root == "dead" {
                    send.send(()).unwrap();
                    let mut sleep = Command::new("/bin/sleep");
                    sleep.arg("30");
                    read_step(workers, sleep, Duration::from_millis(500))
                } else {
                    Ok(dict!("root" => root))
                }
            })
        });
        receive.recv_timeout(Duration::from_secs(2)).unwrap();
        let quick = creation.steps(&roots[1..], true, |root, _, _| Ok(dict!("root" => root)));
        assert!(!slow.is_finished());
        let mut rows = slow.join().unwrap();
        assert_eq!(rows.pop().unwrap(), quick[0]);
        assert_eq!(rows[0].get("why"), Some(&"silent".said()));
    });
}

#[test]
fn fleet_runs_eight_at_once() {
    use std::sync::Condvar;
    let gate = (Mutex::new((0usize, 0usize)), Condvar::new());
    let roots: Vec<_> = (0..15).map(|i| i.to_string()).collect();
    let creation = Creation::default();
    let until = Instant::now() + Duration::from_millis(300);
    creation.steps(&roots, false, |root, _, _| {
        let mut active = locked(&gate.0);
        active.0 += 1;
        active.1 = active.1.max(active.0);
        let delay = until.saturating_duration_since(Instant::now());
        let (mut active, _) = gate.1.wait_timeout_while(active, delay, |_| true).unwrap();
        active.0 -= 1;
        Ok(dict!("root"=>root))
    });
    assert_eq!(locked(&gate.0).1, 8);
}

#[cfg(unix)]
fn full_pipe(extra: &str) -> Command {
    // Stream 1024 complete 64 KiB lines without allocating the whole
    // response in either process. A byte past EOF must discard the row.
    let mut command = Command::new("/usr/bin/awk");
    let script = r#"BEGIN { wide = sprintf("%65533s", ""); for (n = 0; n < 1024; n++) print "{}" wide; printf "%s", ARGV[1] }"#;
    command.args([script, extra]);
    command
}

#[test]
#[cfg(unix)]
fn each_project_has_its_own_64_mib() {
    let workers = Workers::default();
    for _ in 0..2 {
        let result = read_step(&workers, full_pipe(""), Kind::Creation.limit());
        assert_eq!(result, Ok(Value::Dict(vec![])));
    }
}

#[test]
#[cfg(unix)]
fn no_partial_step_survives_a_size_failure() {
    let workers = Workers::default();
    assert_eq!(read_step(&workers, full_pipe("x"), Kind::Creation.limit()), Err("incomplete"));
}
