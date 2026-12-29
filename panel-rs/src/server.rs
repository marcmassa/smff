//! The server of the page: on 127.0.0.1 only. An address of the data needs a secret that is made at each
//! start, and every request has to come from the page of this panel.
use std::collections::VecDeque;
use std::io::{self, BufReader, Read, Write};
use std::net::{Ipv4Addr, Shutdown, TcpListener, TcpStream};
use std::sync::{Arc, Condvar, Mutex, PoisonError};
use std::thread;
use std::time::{Duration, Instant};

use crate::answers::Answers;
use crate::clock::now;
use crate::http::{Asked, Request, SECRET, date, post, read, reason, split, value};
use crate::json::{Json, Object, Value};
use crate::look::Looks;
use crate::projects::Projects;
use crate::sync::{guarded, locked};
use crate::trouble::{Found, words, wrong};

const PORT: u16 = 4747;
const TRIES: u16 = 50;
/// For a request to arrive whole.
const ARRIVES: Duration = Duration::from_secs(10);
/// Give a newly admitted reader time to receive and parse a normal request.
const GRACE: Duration = Duration::from_millis(100);
/// For an answer to be taken.
const LEAVES: Duration = Duration::from_secs(30);
/// Accept before reserving a worker, so idle peers cannot monopolize all of them.
const WORKERS: usize = 128;
static CONNECTIONS: Connections<TcpStream> = Connections::new(WORKERS);
const HEADERS: [(&str, &str); 7] = [
    (
        "Content-Security-Policy",
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; \
         form-action 'none'; frame-ancestors 'none'",
    ),
    ("X-Content-Type-Options", "nosniff"),
    ("X-DNS-Prefetch-Control", "off"),
    ("Referrer-Policy", "no-referrer"),
    ("Cache-Control", "no-store"),
    ("Cross-Origin-Resource-Policy", "same-origin"),
    ("Cross-Origin-Opener-Policy", "same-origin"),
];
const TEXT: &str = "text/plain";
const JSON: &str = "application/json";

struct Queue<T> {
    free: usize,
    pending: VecDeque<(Instant, Arc<T>)>,
}

struct Connections<T> {
    queue: Mutex<Queue<T>>,
    released: Condvar,
}

struct Connection<'a, T> {
    owner: &'a Connections<T>,
    socket: Arc<T>,
}

impl<T> Connections<T> {
    const fn new(free: usize) -> Self {
        Self { queue: Mutex::new(Queue { free, pending: VecDeque::new() }), released: Condvar::new() }
    }

    // Only the accept loop calls this. Wake the oldest reader and wait for
    // a worker to exit before spawning another, even in a flood of reconnects.
    fn admit(&self, stream: T, close: impl FnOnce(&T)) -> Connection<'_, T> {
        let socket = Arc::new(stream);
        let mut queue = locked(&self.queue);
        while queue.free == 0 {
            if let Some((began, first)) = queue.pending.front() {
                let left = GRACE.saturating_sub(began.elapsed());
                if !left.is_zero() {
                    // Release the lock so the reader can finish. On waking,
                    // the front may be a different, younger connection.
                    (queue, _) = self.released.wait_timeout(queue, left).unwrap_or_else(PoisonError::into_inner);
                    continue;
                }
                close(first);
                queue.pending.pop_front();
            }
            queue = self.released.wait_while(queue, |q| q.free == 0).unwrap_or_else(PoisonError::into_inner);
            break;
        }
        queue.free -= 1;
        queue.pending.push_back((Instant::now(), Arc::clone(&socket)));
        Connection { owner: self, socket }
    }
}

impl<T> Connection<'_, T> {
    // Removing under the same lock decides the race with eviction. Never
    // dispatch an already evicted request, even with its body in a buffer.
    fn complete(&self) -> bool {
        let mut queue = locked(&self.owner.queue);
        let Some(index) = queue.pending.iter().position(|(_, stream)| Arc::ptr_eq(stream, &self.socket)) else { return false };
        queue.pending.remove(index);
        true
    }
}

impl<T> Drop for Connection<'_, T> {
    fn drop(&mut self) {
        let mut queue = locked(&self.owner.queue);
        queue.pending.retain(|(_, stream)| !Arc::ptr_eq(stream, &self.socket));
        queue.free += 1;
        self.owner.released.notify_one();
    }
}

/// An answer: its code, its kind and its bytes.
struct Answer(u16, &'static str, Vec<u8>);

impl Answer {
    fn only(code: u16) -> Self {
        Answer(code, TEXT, Vec::new())
    }

    fn written(&self) -> Vec<u8> {
        let Answer(code, kind, body) = self;
        let mut said = format!("HTTP/1.0 {code} {}\r\nServer: panel \r\nDate: {}\r\n", reason(*code), date(now()));
        for (name, value) in HEADERS {
            said.push_str(&format!("{name}: {value}\r\n"));
        }
        said.push_str(&format!("Content-Type: {kind}; charset=utf-8\r\nContent-Length: {}\r\n\r\n", body.len()));
        said.into_bytes()
    }
}

/// A connection whose reads and writes all have to end before a time.
struct Until<S>(S, Instant);

trait TimedRead: Read {
    fn set_read_timeout(&mut self, timeout: Option<Duration>) -> io::Result<()>;
}

impl TimedRead for &TcpStream {
    fn set_read_timeout(&mut self, timeout: Option<Duration>) -> io::Result<()> {
        TcpStream::set_read_timeout(self, timeout)
    }
}

fn remaining(deadline: Instant) -> io::Result<Duration> {
    let left = deadline.saturating_duration_since(Instant::now());
    if left.is_zero() { Err(io::ErrorKind::TimedOut.into()) } else { Ok(left) }
}

fn read_before(deadline: Instant, read: impl FnOnce(Duration) -> io::Result<usize>) -> io::Result<usize> {
    let count = read(remaining(deadline)?)?;
    remaining(deadline)?; // the socket timeout can round up
    Ok(count)
}

impl<S: TimedRead> Read for Until<S> {
    fn read(&mut self, into: &mut [u8]) -> io::Result<usize> {
        read_before(self.1, |left| {
            self.0.set_read_timeout(Some(left))?;
            self.0.read(into)
        })
    }
}

impl Write for Until<&TcpStream> {
    fn write(&mut self, said: &[u8]) -> io::Result<usize> {
        self.0.set_write_timeout(Some(remaining(self.1)?))?;
        self.0.write(said)
    }

    fn flush(&mut self) -> io::Result<()> {
        self.0.flush()
    }
}

pub struct Server {
    listener: TcpListener,
    /// `127.0.0.1:4747`.
    pub address: String,
    pub secret: String,
    projects: Arc<Projects>,
    answers: Arc<Answers>,
    looks: Looks,
}

/// The listener at `port`, which must be free; without one, at the first free from the usual one.
fn opened(port: Option<u16>, usual: u16) -> Found<TcpListener> {
    let ports = port.map_or(usual..=usual + TRIES - 1, |port| port..=port);
    for tried in ports {
        match TcpListener::bind((Ipv4Addr::LOCALHOST, tried)) {
            Ok(listener) => return Ok(listener),
            Err(error) if error.kind() == io::ErrorKind::AddrInUse => {}
            Err(error) => return wrong(format!("port {tried}: {}", words(&error))),
        }
    }
    wrong(match port {
        Some(port) => format!("port {port} is taken"),
        None => format!("the ports from {usual} to {} are taken", usual + TRIES - 1),
    })
}

impl Server {
    /// `started`: the folder it starts from; `home`: the checkout that holds this program.
    pub fn new(port: Option<u16>, started: &str, home: Option<String>) -> Found<Arc<Self>> {
        crate::list::projects(started)?; // a list that cannot be read is said here, and not by an empty page
        let (listener, secret) = (opened(port, PORT)?, crate::secret::token(32)?);
        let (address, projects) = (listener.local_addr()?.to_string(), Projects::new(started)?);
        let answers = Arc::new(Answers::new(Arc::clone(&projects), home));
        Ok(Arc::new(Server { listener, address, secret, projects, answers, looks: Looks::default() }))
    }

    /// Answers until the process ends.
    pub fn serve(self: &Arc<Self>) {
        loop {
            let Ok((stream, _)) = self.listener.accept() else {
                thread::sleep(Duration::from_millis(50)); // the system lets open no more files: some will be closed
                continue;
            };
            let deadline = Instant::now() + ARRIVES;
            let connection = CONNECTIONS.admit(stream, |old| {
                let _ = old.shutdown(Shutdown::Both);
            });
            let own = Arc::clone(self);
            let answer = move || own.connection(connection, deadline);
            let _ = thread::Builder::new().name("answer".into()).spawn(answer); // without a thread, it is closed
        }
    }

    pub fn stop(&self) {
        let (working, orders) = self.answers.close_actions();
        if orders {
            let _ = writeln!(io::stdout(), "panel: stopping the orders that run.");
        }
        if working {
            let _ =
                writeln!(io::stdout(), "panel: waiting for the command that runs. Interrupt it again to leave it running alone.");
        }
        stop_readers(&self.looks, &self.answers);
        self.projects.stop();
    }

    fn connection(&self, connection: Connection<'_, TcpStream>, deadline: Instant) {
        let stream = &*connection.socket;
        let mut from = BufReader::new(Until(stream, deadline));
        let asked = read(&mut from);
        let (answer, is_bare) = match asked {
            Err(_) | Ok(Asked::Nothing) => return,
            Ok(Asked::Refused(code)) => {
                if !connection.complete() {
                    return;
                }
                (Answer::only(code), false)
            }
            Ok(Asked::Whole(request)) => {
                let answer =
                    guarded(|| self.handle(&request, &mut from, &connection)).unwrap_or_else(|_| Some(Answer::only(500)));
                let Some(answer) = answer else { return };
                (answer, request.is_bare)
            }
        };
        let mut to = Until(stream, Instant::now() + LEAVES);
        let head = if is_bare { Vec::new() } else { answer.written() };
        // A browser that goes away is no error.
        if to.write_all(&head).and_then(|()| to.write_all(&answer.2)).is_ok() {
            let _ = stream.shutdown(Shutdown::Write);
        }
    }

    fn handle(
        &self,
        request: &Request,
        from: &mut BufReader<Until<&TcpStream>>,
        connection: &Connection<'_, TcpStream>,
    ) -> Option<Answer> {
        if request.method != "POST" {
            return connection.complete().then(|| self.answer(request));
        }
        from.get_mut().1 = Instant::now() + ARRIVES;
        let asked = post(request, &self.address, &self.secret, from);
        // An expired connection closes silently. An early EOF gets 400.
        remaining(from.get_ref().1).ok()?;
        if !connection.complete() {
            return None;
        }
        Some(dispatch(&self.answers, &self.looks, request, asked))
    }

    fn answer(&self, request: &Request) -> Answer {
        get(&self.answers, &self.address, &self.secret, request)
    }
}

fn stop_readers(looks: &Looks, answers: &Answers) {
    looks.stop();
    answers.stop();
}

#[cfg(feature = "probe")]
pub fn stop_for_probe(answers: &Answers) {
    stop_readers(&Looks::default(), answers);
}

fn dispatch(answers: &Arc<Answers>, looks: &Looks, request: &Request, asked: Result<Value, u16>) -> Answer {
    let (code, said) = match asked {
        Err(code) => return Answer::only(code),
        Ok(body) if request.address == "/look" => {
            let (code, said) = looks.answer(&body);
            if code == 200 {
                answers.looked(&said);
            }
            (code, said)
        }
        Ok(body) => answers.act(body),
    };
    Answer(code, JSON, said.to_json().into_bytes())
}

#[cfg(feature = "probe")]
pub fn wire_for_probe(answers: &Arc<Answers>, raw: &str) -> Value {
    let mut from = raw.as_bytes();
    let Ok(Asked::Whole(request)) = read(&mut from) else { return Value::Null };
    let address = "127.0.0.1:99";
    let answer = if request.method == "POST" {
        dispatch(answers, &Looks::default(), &request, post(&request, address, "secret", &mut from))
    } else {
        get(answers, address, "secret", &request)
    };
    Value::List(vec![(answer.0 as i64).into(), crate::json::parse_bytes(&answer.2).unwrap_or(Value::Null)])
}

fn get(answers: &Answers, address: &str, secret: &str, request: &Request) -> Answer {
    if !request.is_ours(address) {
        return Answer::only(403);
    }
    if request.method != "GET" {
        return Answer::only(405);
    }
    let Some((path, query)) = split(&request.address) else { return Answer::only(404) };
    if let Some((kind, text)) = answers.pages.get(path) {
        return Answer(200, kind, text.into());
    }
    let Some(names) = answers.names(path) else { return Answer::only(404) };
    let given = request.all(SECRET).first().copied().unwrap_or_default();
    if !crate::secret::is_same(given.as_bytes(), secret.as_bytes()) {
        return Answer::only(403);
    }
    let values: Vec<Option<String>> = names.iter().map(|name| value(query, name)).collect();
    data(answers, path, &values)
}

fn data(answers: &Answers, path: &str, values: &[Option<String>]) -> Answer {
    match answers.answer(path, values) {
        Ok(Some(said)) => Answer(200, JSON, said.into_bytes()),
        Ok(None) => Answer::only(404),
        Err(trouble) => {
            let mut said = String::new();
            let mut object = Object::new(&mut said);
            object.put("why", trouble.said());
            object.end();
            Answer(400, JSON, said.into_bytes())
        }
    }
}

#[cfg(feature = "probe")]
pub fn request_for_probe(answers: &Answers, raw: &str) -> (u16, Vec<u8>) {
    let Ok(Asked::Whole(request)) = read(&mut raw.as_bytes()) else { return (400, vec![]) };
    let Answer(code, _, bytes) = get(answers, "127.0.0.1:99", "secret", &request);
    (code, bytes)
}

#[cfg(feature = "probe")]
pub fn get_for_probe(answers: &Answers, path: &str) -> (u16, Vec<u8>) {
    let Answer(code, _, bytes) = data(answers, path, &[]);
    (code, bytes)
}

#[cfg(feature = "probe")]
pub fn limits() -> [u64; 3] {
    [ARRIVES.as_secs(), LEAVES.as_secs(), crate::http::MAX_BODY as u64]
}

/// One line per arrival from parity/reconnect.py. A channel stands in for
/// the socket so the real admission and completion code can race offline.
#[cfg(feature = "probe")]
pub fn admission_for_probe(answers: &Answers) {
    use std::sync::mpsc::{Sender, channel};
    let gate = Connections::new(WORKERS);
    thread::scope(|scope| {
        for line in io::stdin().lines() {
            let idle = line.unwrap() == "idle";
            let (close, wake) = channel();
            let connection = gate.admit(close, |old: &Sender<()>| {
                let _ = old.send(());
            });
            scope.spawn(move || {
                let result = if idle {
                    let _ = wake.recv_timeout(ARRIVES);
                    "idle"
                } else {
                    let _ = wake.recv_timeout(Duration::from_millis(25));
                    let mut raw = b"GET / HTTP/1.1\r\nHost: 127.0.0.1:99\r\n\r\n".as_slice();
                    let Asked::Whole(request) = read(&mut raw).unwrap() else { unreachable!() };
                    if connection.complete() && get(answers, "127.0.0.1:99", "", &request).0 == 200 { "ok" } else { "lost" }
                };
                drop(connection);
                println!("{result}");
            });
        }
        for (_, close) in &locked(&gate.queue).pending {
            let _ = close.send(());
        }
    });
}

#[cfg(test)]
mod tests {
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
}
