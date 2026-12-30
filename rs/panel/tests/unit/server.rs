use super::*;

#[test]
fn the_next_port_is_taken_only_when_none_was_asked_for() {
    let taken = opened(Some(0), PORT).unwrap();
    let address = taken.local_addr().unwrap();
    assert_eq!(address.ip(), Ipv4Addr::LOCALHOST);
    let why = opened(Some(address.port()), PORT).unwrap_err();
    assert_eq!(why.said(), format!("port {} is taken", address.port()));
    if address.port() < u16::MAX - TRIES {
        assert!(opened(None, address.port()).unwrap().local_addr().unwrap().port() > address.port());
    }
}

#[test]
fn each_socket_timeout_uses_the_remaining_time() {
    #[derive(Default)]
    struct Stream(Option<Duration>);

    impl TimedRead for Stream {
        fn set_read_timeout(&mut self, timeout: Option<Duration>) -> io::Result<()> {
            self.0 = timeout;
            Ok(())
        }
    }

    impl Read for Stream {
        fn read(&mut self, into: &mut [u8]) -> io::Result<usize> {
            into[0] = b'a';
            Ok(1)
        }
    }

    let mut reader = Until(Stream::default(), Instant::now() + Duration::from_secs(2));
    for _ in 0..2 {
        let before = reader.1 - Instant::now();
        reader.read_exact(&mut [0]).unwrap();
        let after = reader.1 - Instant::now();
        assert!((after..=before).contains(&reader.0.0.take().unwrap()));
        reader.1 -= Duration::from_millis(500);
    }
}

#[test]
fn a_read_must_start_and_finish_before_its_deadline() {
    let until = Instant::now() + Duration::from_millis(50);
    let late = read_before(until, |left| {
        assert!(left <= Duration::from_millis(50));
        thread::sleep(left + Duration::from_millis(2));
        Ok(1)
    });
    assert_eq!(late.unwrap_err().kind(), io::ErrorKind::TimedOut);
    let expired = read_before(until, |_| panic!("started another read after expiry"));
    assert_eq!(expired.unwrap_err().kind(), io::ErrorKind::TimedOut);
}

#[test]
fn a_new_reader_has_time_to_finish_before_eviction() {
    let gate = Connections::new(1);
    let first = gate.admit(1, |_| unreachable!());
    let (send, receive) = std::sync::mpsc::channel();
    thread::scope(|scope| {
        let next = scope.spawn(|| gate.admit(2, |id| send.send(*id).unwrap()));
        let early = receive.recv_timeout(Duration::from_millis(40));
        let kept = first.complete();
        drop(first);
        assert!(next.join().unwrap().complete());
        assert!(early.is_err() && kept);
    });
}

#[test]
fn only_the_oldest_incomplete_request_makes_room() {
    let gate = Connections::new(3);
    let busy = gate.admit(0, |_| unreachable!());
    assert!(busy.complete());
    let began = Instant::now();
    let oldest = gate.admit(1, |_| unreachable!());
    let newer = gate.admit(2, |_| unreachable!());
    thread::scope(|scope| {
        let (send, receive) = std::sync::mpsc::channel();
        scope.spawn(move || {
            assert_eq!(receive.recv_timeout(Duration::from_secs(2)), Ok(1));
            assert!(!oldest.complete());
        });
        let next = gate.admit(3, |id| send.send(*id).unwrap());
        assert!(began.elapsed() >= Duration::from_millis(100));
        assert!(next.complete());
        assert!(newer.complete());
    });
}

#[test]
fn an_answer_has_the_headers_that_close_the_page() {
    let said = String::from_utf8(Answer(404, TEXT, b"abc".into()).written()).unwrap();
    assert!(
        said.starts_with("HTTP/1.0 404 Not Found\r\nServer: panel \r\nDate: ") && said.ends_with("Content-Length: 3\r\n\r\n")
    );
    assert!(HEADERS.iter().all(|(name, value)| said.contains(&format!("\r\n{name}: {value}\r\n"))));
}
