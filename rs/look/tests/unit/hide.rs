use super::{hidden, note, setting};

#[test]
fn a_password_is_hidden_and_what_a_shell_would_run_is_not() {
    for (said, shown) in [
        ("https://me:secret@host/x", "https://[redacted]@host/x"),
        ("https://me:se/cret@host", "https://[redacted]@host"),
        ("https://me:se@cret@host", "https://[redacted]@host"),
        ("a://t0ken@one b://me:x@two", "a://[redacted]@one b://[redacted]@two"),
        ("https://me:se'cret@host", "https://[redacted]'cret@host"),
        ("https://host/?a=1&Token=x&b=2", "https://host/?a=1&Token=[redacted]&b=2"),
        ("https://x;run;@host", "https://x;run;@host"),
        ("https://$(run)@host", "https://$(run)@host"),
        ("'http://host:8080'", "'http://host:8080'"),
        ("https://host/a@b", "https://host/a@b"),
    ] {
        assert_eq!(hidden(said), shown);
    }
    assert_eq!(note("https://me:two words@host"), "https://[redacted]@host");
    assert_eq!(setting("a\u{202e}b"), "a<U+202E>b");
    let long = format!("{}https://me:secret@host", "x".repeat(485));
    assert!(!setting(&long).contains("sec") && setting(&long).ends_with(" [...]"));
}
