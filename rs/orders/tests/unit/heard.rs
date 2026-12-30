use super::*;
use crate::place::tests::Folder;

const THREAD: &str = "0199a213-81c0-7800-8aa1-bbab2a035a53";

/// What is known of a CLI that said this, in parts of so many bytes.
fn heard(cli: Cli, said: &str, size: usize, last: Option<&str>) -> (Option<String>, bool, Option<String>) {
    let at = Folder::new(&format!("heard-{size}"));
    let orders = Orders::make(&at.0).unwrap();
    let id = orders.begin().unwrap();
    if let Some(last) = last {
        orders.write(&id, LAST, last.as_bytes()).unwrap();
    }
    let mut heard = Heard::new(cli);
    said.as_bytes().chunks(size).for_each(|part| heard.add(part, true));
    heard.add(b"a note", false);
    let answer = heard.end(&orders, &id);
    assert!(heard.output().ends_with(b"a note") && heard.output().len() <= SAID);
    (heard.session().map(|one| one.as_str().into()), heard.failed(), answer)
}

#[test]
fn r12_what_a_cli_says_is_read_whatever_its_parts_and_nothing_else_is_believed() {
    let begun = format!(r#"{{"type": "thread.started", "thread_id": "{THREAD}"}}"#);
    let long = format!(r#"{{"type": "turn.failed", "x": "{}"}}"#, "é".repeat(LINE));
    let session = Some(THREAD.to_owned());
    for size in [1, 7, 1 << 16] {
        let codex = |said: &str, last| heard(Cli::Codex, said, size, last);
        let all = format!("noise\n{begun}\n[[[\n{{\"type\": \"turn.failed\"}}\n{long}\n{{\"type\": \"turn.completed\"}}");
        assert_eq!(codex(&all, Some("Done. ñ")), (session.clone(), false, Some("Done. ñ".into())), "{size}");
        assert_eq!(codex(&format!("{begun}\n{{\"type\": \"turn.failed\"}}\n{long}\n"), None), (session.clone(), true, None));
        assert_eq!(codex(r#"{"type": "thread.started", "thread_id": "--last"}"#, Some("")), (None, false, None));

        let claude = |said: &str| heard(Cli::Claude, said, size, Some("not of this one"));
        let said = format!(r#"{{"type": "result", "is_error": true, "result": "No.\nñ", "session_id": "{THREAD}"}}"#);
        let wanted = (session.clone(), true, Some("No.\nñ".to_owned()));
        assert_eq!(claude(&format!("a warning\n{said}\n\n")), wanted);
        assert_eq!(claude(&format!(r#"[{{"type": "system"}}, {said}, 3]"#)), wanted);
        assert_eq!(claude(&format!("{said}\nthe end")), (None, false, None));
        assert_eq!(claude(r#"{"result": 7, "session_id": "-c x", "is_error": "yes"}"#), (None, false, None));
    }
}
