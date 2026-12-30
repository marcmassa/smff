use super::*;

/// A worker that is a script: it says some lines and does not end well.
fn cut(does: &str) -> Looks {
    Looks::new(Program { exe: "/bin/sh".into(), words: vec!["-c".into(), does.into()], smff: "/".into() })
}

#[test]
fn a_search_that_is_cut_keeps_what_it_found_and_says_that_it_is_not_all() {
    let looks = cut(
        r#"printf '%s\n' '{"last": "/a", "seen": 7}' '{"to": "found", "one": {"shown": "/a/b"}}'; printf '{"to'; kill -9 $$"#,
    );
    let (status, said) = looks.answer(&dict([("search", text("/a"))]));
    assert_eq!(status, 200);
    assert_eq!(
        said.to_json(),
        r#"{"why": null, "found": [{"shown": "/a/b"}], "copies": [], "closed": [], "end": "silent", "last": "/a", "seen": 7}"#
    );
    let (_, said) = cut("exit 1").answer(&dict([("folder", text("/a"))]));
    assert_eq!((said.get("why").and_then(Value::text), said.get("can")), (Some("system"), Some(&Value::Null)));
    let (mut out, mut beyond) = (Vec::new(), Vec::new());
    looks.workers.closing().store(2, std::sync::atomic::Ordering::Release);
    assert_eq!(looks.command("/a", true, true, &mut out, &mut beyond), Ok(130));
}
