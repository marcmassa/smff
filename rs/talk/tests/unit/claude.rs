use super::*;

const SESSION: &str = "0a1b2c3d-0000-4000-8000-000000000001";

fn claude() -> Claude {
    Claude::new(Session::new(SESSION).unwrap(), &Value::Null)
}

#[test]
fn r4_with_a_permission_that_does_not_ask_it_ends() {
    let init = |mode: &str| {
        let line = format!(r#"{{"type": "system", "subtype": "init", "permissionMode": "{mode}", "session_id": "{SESSION}"}}"#);
        claude().hear(line.as_bytes())
    };
    assert_eq!(init("default"), [Heard::Began]);
    for mode in ["bypassPermissions", "acceptEdits", "auto", ""] {
        assert!(matches!(init(mode)[..], [Heard::Wrong(_)]), "{mode}");
    }
    let session = Session::new(SESSION).unwrap();
    for may in [May::Read, May::Write, May::Checks] {
        let words = words(&session, true, may, "{}").join(" ");
        assert!(words.contains("--permission-mode manual") && words.contains("--setting-sources user --strict-mcp-config"));
        assert!(!["dangerously", "bypass", "acceptEdits", "auto"].iter().any(|never| words.contains(never)), "{words}");
    }
}

#[test]
fn r10_the_cost_goes_on_after_a_resume_and_is_not_added_again() {
    let before = dict([("cost", Value::Float(0.00747)), ("input", Value::Int(1)), ("output", Value::Int(1))]);
    let mut claude = Claude::new(Session::new(SESSION).unwrap(), &before);
    let heard = claude.hear(br#"{"type": "result", "total_cost_usd": 0.0081, "usage": {"input_tokens": 2, "output_tokens": 3}}"#);
    let Some(Heard::Used(used)) = heard.first() else { panic!("{heard:?}") };
    assert_eq!([of(used, "cost"), of(used, "output")], [&Value::Float(0.0081), &Value::Int(4)]);
}

#[test]
fn r4_a_yes_gives_back_what_was_asked_and_a_request_that_is_not_known_gets_none() {
    let mut claude = claude();
    let line = br#"{"type": "control_request", "request_id": "r", "request": {"subtype": "can_use_tool", "tool_name": "Bash", "tool_use_id": "u", "input": {"command": "ls"}}}"#;
    let Some(Heard::Asks(asked)) = claude.hear(line).pop() else { panic!() };
    let said = String::from_utf8(claude.answer(&asked, &Answer::Yes(asked.input.clone()))).unwrap();
    assert!(said.contains(r#""behavior": "allow", "updatedInput": {"command": "ls"}"#), "{said}");
    let line = br#"{"type": "control_cancel_request", "request_id": "r"}"#;
    assert_eq!(claude.hear(line), [Heard::Gone("r".into())]);
}

#[test]
fn r4_the_cli_says_which_use_did_not_run() {
    let line = br#"{"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "u", "is_error": true, "content": "No."},
        {"type": "tool_result", "tool_use_id": "v", "is_error": true, "content": "No."}]},
        "tool_result_meta": [{"id": "u", "non_execution_kind": "user-rejected"}, {"id": "v"}]}"#;
    let ran = |heard: &Heard| match heard {
        Heard::Line("result", fields) => fields.iter().find(|(name, _)| *name == "ran").map(|(_, said)| said.clone()),
        _ => panic!("{heard:?}"),
    };
    let heard: Vec<_> = claude().hear(line).iter().map(ran).collect();
    assert_eq!(heard, [Some(Value::Bool(false)), None]);
}
