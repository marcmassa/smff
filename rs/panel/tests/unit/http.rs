use super::*;

fn of(said: &str) -> Asked {
    read(&mut said.as_bytes()).unwrap()
}

#[test]
fn only_a_valid_header_can_start_a_body_read() {
    let header = "POST /look HTTP/1.1\r\nHost: h\r\nOrigin: http://h\r\nX-Panel-Secret: s\r\nContent-Type: application/json\r\n";
    let mut bytes = &b"{}"[..];
    for (size, secret, code) in [("2", "wrong", 403), ("12 ", "s", 411), ("65537", "s", 413)] {
        let Asked::Whole(req) = of(&format!("{header}Content-Length: {size}\r\n\r\n")) else { panic!() };
        assert_eq!(post(&req, "h", secret, &mut bytes), Err(code));
        assert_eq!(bytes, b"{}");
    }
    let Asked::Whole(req) = of(&format!("{header}Content-Length: 2\r\n\r\n")) else { panic!() };
    struct Late;
    impl Read for Late {
        fn read(&mut self, _: &mut [u8]) -> io::Result<usize> {
            Err(io::ErrorKind::TimedOut.into())
        }
    }
    assert_eq!(post(&req, "h", "s", &mut Late), Err(400));
}

#[test]
fn a_broken_request_has_the_code_that_python_gives_it() {
    for (said, code) in [
        ("GET / HTTP/2.0\r\n\r\n", 505),
        ("GET / HTTP/1\r\n\r\n", 400),
        ("GET / HTTP/1.1.1\r\n\r\n", 400),
        ("GET / http/1.1\r\n\r\n", 400),
        ("GET / a HTTP/1.1\r\n\r\n", 400),
        ("GET / a HTTP/3.1\r\n\r\n", 505),
        ("GET\r\n\r\n", 400),
        ("POST /\r\n\r\n", 400),
    ] {
        assert_eq!(of(said), Asked::Refused(code), "{said}");
    }
    assert_eq!(of(&format!("GET /{} HTTP/1.1\r\n\r\n", "a".repeat(LINE))), Asked::Refused(414));
    assert_eq!(of(&format!("GET / HTTP/1.1\r\nA: {}\r\n\r\n", "a".repeat(LINE))), Asked::Refused(431));
    assert_eq!(of(&format!("GET / HTTP/1.1\r\n{}\r\n", "A: b\r\n".repeat(100))), Asked::Refused(431));
    assert!(matches!(of(&format!("GET / HTTP/1.1\r\n{}\r\n", "A: b\r\n".repeat(99))), Asked::Whole(_)));
    assert_eq!((of(""), of("\r\n"), of("GET /\r\n\r\n")), (Asked::Nothing, Asked::Nothing, Asked::Nothing));
}

#[test]
fn the_headers_are_those_that_python_finds() {
    let Asked::Whole(request) = of("GET //a//b HTTP/1.0\r\nHost:  x \r\nhost: y\r\n z\r\nB : c\r\nOrigin: late\r\n\r\n") else {
        panic!()
    };
    assert_eq!((request.all("HOST"), request.all("origin").len(), &*request.address), (vec!["x ", "y\n z"], 0, "/a//b"));
    let Asked::Whole(request) = of("GET / HTTP/1.1\nA: 1\rHost: b\n: c\n\n") else { panic!() };
    assert_eq!((request.all("a"), request.all("host")), (vec!["1"], vec!["b"]));
}

#[test]
fn an_address_has_a_path_and_a_query() {
    for (address, found) in [
        ("/data?a=1#b?c", Some(("/data", "a=1"))),
        ("http://any/data", Some(("/data", ""))),
        ("http://[::1]:80/x?y", Some(("/x", "y"))),
        ("http://[::1/x", None),
        ("http://a[::1]/x", None),
        ("http://[1.2.3.4]/x", None),
        ("a:b", Some(("b", ""))),
        ("*", Some(("*", ""))),
    ] {
        assert_eq!(split(address), found, "{address}");
    }
    assert_eq!(value("b=2&a=%C3%B1+%zz%F&a=3", "a").as_deref(), Some("ñ %zz%F"));
    assert_eq!(
        (value("a", "a").as_deref(), value("&=x", "a"), value("%61=%ff", "a").as_deref()),
        (Some(""), None, Some("\u{fffd}"))
    );
}

#[test]
fn the_date_is_that_of_the_protocol() {
    assert_eq!(date(784_111_777), "Sun, 06 Nov 1994 08:49:37 GMT");
}
