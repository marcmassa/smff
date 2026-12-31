use super::*;

fn ticket(name: &str) -> Ready {
    Ready {
        request: dict!("action"=>name,"project"=>"/fixture"),
        preview: dict!("code"=>"one","action"=>name,"project"=>"/fixture"),
        ticket: dict!("code"=>"one"),
        made: SystemTime::now(),
    }
}

#[test]
fn only_queued_cleanups_for_the_same_project_keep_its_scan_paused() {
    let mut book = Book::default();
    book.rows.push(Local::waiting(ticket("approve")));
    let mut other = ticket("room-builds");
    set(&mut other.request, "project", "/other".said());
    book.rows.push(Local::waiting(other));
    assert!(book.pending_cleanup("/other"));
    assert!(!book.pending_cleanup("/fixture"));
    book.rows.push(Local::waiting(ticket("room-free")));
    assert!(book.pending_cleanup("/fixture"));
    book.rows.last_mut().unwrap().job.take();
    assert!(!book.pending_cleanup("/fixture"));
}

#[test]
fn submit_checks_expiry_and_closure_even_without_another_preview() {
    let server = Arc::new(Answers::new(crate::projects::Projects::idle("/fixture"), None));
    let queue = &server.actions.queue;
    let mut job = ticket("start");
    job.made -= std::time::Duration::from_secs(601);
    locked(&queue.book).ready.insert("one".into(), job);
    let ask = dict!("codes"=>vec!["one"]);
    assert_eq!(server.act(ask.clone()), refused("code"));
    assert!(locked(&queue.book).rows.is_empty());
    queue.close();
    assert_eq!(server.act(ask), refused("closing"));
}

#[test]
fn a_ticket_that_is_not_whole_runs_nothing_and_invalidates_just_its_project() {
    let server = Arc::new(Answers::new(crate::projects::Projects::idle("/fixture"), None));
    assert_eq!(server.run_action(&ticket("start")), Some(dict!("why" => "system", "state" => "refused")));
    assert_eq!(server.projects.revision("/fixture"), 1);
    assert_eq!(server.projects.revision("/other"), 0);
}

#[test]
fn stop_waits_even_when_only_an_order_is_running() {
    use std::time::{Duration, Instant};
    let queue = Arc::new(Queue::default());
    locked(&queue.book).following = 1;
    let worker = queue.clone();
    let (send, receive) = std::sync::mpsc::channel();
    let thread = std::thread::spawn(move || {
        worker.stop();
        send.send(()).unwrap();
    });
    let until = Instant::now() + Duration::from_secs(3);
    while !locked(&queue.book).closed {
        assert!(Instant::now() < until);
        std::thread::yield_now();
    }
    let premature = receive.recv_timeout(Duration::from_millis(100));
    locked(&queue.book).following = 0;
    queue.finished.notify_all();
    assert_eq!(premature, Err(std::sync::mpsc::RecvTimeoutError::Timeout));
    receive.recv_timeout(Duration::from_secs(3)).unwrap();
    thread.join().unwrap();
}

#[test]
fn retain_live_rows_and_trim_the_oldest_finished_first() {
    let mut book = Book::default();
    for n in 0..=KEPT {
        let state = if n == 0 {
            "running"
        } else if n == 1 {
            "waiting"
        } else {
            "fail"
        };
        book.rows.push(Local { summary: dict!("id"=>&n.to_string(),"state"=>state), command: None, output: None, job: None });
    }
    book.trim();
    assert_eq!(book.rows.len(), KEPT);
    assert!(book.result(&["0", "1", "3", "100"]).is_some());
    assert!(book.result(&["2"]).is_none());
}
