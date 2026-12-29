// Appended to the panel's shared.rs in a disposable copy of the workspace.
#[test]
fn compare_panel() {
    use base::json::Json as _;
    use json::Json as _;
    use std::path::Path;
    use std::process::Command;

    for c in char::MIN..=char::MAX {
        assert_eq!(chars::is_mark(c), base::chars::is_mark(c), "{c:?}");
        assert_eq!(
            chars::is_printable(c),
            base::chars::is_printable(c),
            "{c:?}"
        );
        assert_eq!(chars::is_word(c), base::chars::is_word(c), "{c:?}");
        assert_eq!(chars::digit(c), base::chars::digit(c), "{c:?}");
        assert_eq!(chars::is_space(c), base::chars::is_space(c), "{c:?}");
    }
    for bytes in [
        &b""[..],
        b"\xff\0\r\n",
        br#"{"x":1,"x":[-0,1e2,NaN,"\udcfe"]}"#,
        r#"{"é": [true, null, {}, -17.5, "a\nb", 98765432109876543210]}"#.as_bytes(),
        b"[1,]",
        b"\xff\xfe[\0]\0",
        "👩‍💻\u{202e}\u{3164}\n".as_bytes(),
        &[42; 130],
    ] {
        let name = text::from_system(bytes);
        assert_eq!(name, base::text::from_system(bytes));
        assert_eq!(
            text::visible(&name, false),
            base::text::visible(&name, false)
        );
        assert_eq!(text::readable(&name), base::text::readable(&name));
        assert_eq!(text::shown(&name), base::text::shown(&name));
        assert_eq!(text::unseen(&name), base::text::unseen(&name));
        assert_eq!(digest::sha256(bytes), base::digest::sha256(bytes));
        assert_eq!(digest::crc32(bytes), base::digest::crc32(bytes));
        let panel = json::parse_bytes(bytes);
        let shared = base::json::parse_bytes(bytes);
        assert_eq!(
            panel.as_ref().map(|v| v.to_json()),
            shared.as_ref().map(|v| v.to_json())
        );
        if let (Some(panel), Some(shared)) = (panel, shared) {
            let (mut expected, mut actual) = (String::new(), String::new());
            json::pretty(&panel, 0, &mut expected);
            base::json::pretty(&shared, 0, &mut actual).unwrap();
            assert_eq!(expected, actual);
        }
    }

    let root = files::real("../../shop");
    let folders = [root.clone()];
    for name in ["file", "missing", "../outside", "./file", "a//b"] {
        assert_eq!(files::plain_path(name), base::files::plain_path(name));
        assert_eq!(
            files::blocked(&root, name),
            base::files::blocked(&root, name)
        );
        let p = files::join(&root, name);
        for limit in [2, 20] {
            assert_eq!(
                files::read_bytes(&p, limit, &folders).map_err(|e| e.why()),
                base::files::read_bytes(&p, limit, &folders).map_err(|e| e.why())
            );
        }
    }

    let panel = process::Commands::new(1);
    let common = base::process::Commands::new(1);
    let cmd = || {
        let mut c = Command::new("sh");
        c.args(["-c", "echo hello; echo warning >&2; exit 1"]);
        c
    };
    assert_eq!(
        panel.execute(cmd(), "sh", 5).unwrap(),
        common.execute(cmd(), "sh", 5).unwrap()
    );
    let notes = Path::new("../../notes");
    let records = git::runs(&panel, &[&root, &root]).unwrap();
    assert!(records.iter().any(|s| s == "filter.a=b.clean\ncat"));
    assert_eq!(records, base::git::runs(&common, &[&root, &root]).unwrap());
    for args in [
        &["status", "--porcelain", "-z"][..],
        &["ls-files", "-s", "-z"],
        &["diff"],
        &["rev-parse", "--show-toplevel"],
    ] {
        let expected = git::run(&panel, notes, &root, args).unwrap();
        assert!(!expected.is_empty());
        assert_eq!(
            expected,
            base::git::run(&common, notes, &root, args).unwrap()
        );
    }
    std::fs::create_dir(notes).unwrap();
    std::fs::write(
        notes.join("o-a"),
        format!(
            r#"{{"folders":[{}],"runs":[]}}"#,
            json::Json::to_json(&root)
        ),
    )
    .unwrap();
    assert_eq!(
        order_guard::pending(notes).unwrap(),
        base::order_guard::pending(notes).unwrap()
    );
    for reason in [
        order_guard::check(notes, &root, &records)
            .unwrap_err()
            .why(),
        base::order_guard::check(notes, &root, &records)
            .unwrap_err()
            .why(),
    ] {
        assert!(reason.contains("filter.a=b.clean") && reason.contains("o-a"));
    }
}
