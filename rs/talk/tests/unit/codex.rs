use std::path::PathBuf;

use super::*;

const THREAD: &str = "019b0000-0000-7000-8000-000000000001";

fn root() -> PathBuf {
    resolved(&std::env::temp_dir())
}

fn line(said: &str) -> String {
    said.replace("ROOT", &from_os(root().as_os_str())).replace("THREAD", THREAD)
}

fn hear(codex: &mut Codex, said: &str) -> Vec<Heard> {
    codex.hear(line(said).as_bytes())
}

/// What `config/read` says of a Codex that does what it was told.
fn config(more: &str) -> String {
    let off: Vec<_> = OFF.split_whitespace().map(|name| format!(r#""{name}": false"#)).collect();
    format!(
        r#"{{"id": "config", "result": {{"config": {{"web_search": "disabled", "agents": {{"enabled": false}}, "features": {{{}}}, "mcp_servers": {{"mail": {{"command": "x"}}}}}}, "layers": [{{"name": {{"type": "sessionFlags"}}}}{more}]}}}}"#,
        off.join(", ")
    )
}

fn thread(policy: &str, reviewer: &str, sandbox: &str) -> String {
    format!(
        r#"{{"id": "thread", "result": {{"approvalPolicy": "{policy}", "approvalsReviewer": "{reviewer}", "sandbox": {sandbox}, "thread": {{"id": "THREAD"}}}}}}"#
    )
}

const WRITES: &str = r#"{"type": "workspaceWrite", "writableRoots": [], "networkAccess": false}"#;

fn works(may: May) -> Codex {
    let mut codex = Codex::new(&root(), may, None, false);
    codex.say("Hello");
    assert_eq!(hear(&mut codex, r#"{"id": "begin", "result": {"userAgent": "smff/0.180.0 (Mac OS 27; arm64) x"}}"#), []);
    assert_eq!(hear(&mut codex, &config("")), []);
    let sandbox = if may.writes() { WRITES } else { r#"{"type": "readOnly", "networkAccess": false}"# };
    assert_eq!(hear(&mut codex, &thread("untrusted", "user", sandbox)), [Heard::Session(Session::new(THREAD).unwrap())]);
    assert_eq!(
        hear(&mut codex, r#"{"method": "turn/started", "params": {"threadId": "THREAD", "turn": {"id": "t"}}}"#),
        [Heard::Began]
    );
    codex
}

fn ends(heard: &[Heard]) -> bool {
    matches!(heard, [Heard::Wrong(_)])
}

#[test]
fn r4_r5_it_never_works_with_what_does_not_ask_nor_with_the_settings_of_the_project() {
    for may in [May::Read, May::Write, May::Checks] {
        let words = words(Path::new("/a \"b"), false).join(" ");
        assert!(words.contains("features.hooks=false") && words.contains(r#"projects={"/a \"b"={trust_level="untrusted"}}"#));
        assert!(!["danger", "never", "auto_review", "bypass"].iter().any(|never| words.contains(never)), "{words}");
        let said = String::from_utf8(works(may).more()).unwrap();
        let mode = if may.writes() { "workspaceWrite" } else { "readOnly" };
        assert!(said.contains(r#""mcp_servers":{"mail": {"enabled": false}}"#) && said.contains(mode), "{said}");
        assert_eq!(said.matches(r#""approvalPolicy":"untrusted","approvalsReviewer":"user""#).count(), 2, "{said}");
    }
    let begun = || Codex::new(&root(), May::Write, None, false);
    for old in ["smff/0.179.9 (x)", "smff", ""] {
        assert!(ends(&hear(&mut begun(), &format!(r#"{{"id": "begin", "result": {{"userAgent": "{old}"}}}}"#))), "{old}");
    }
    let on = |name: &str| config("").replace(&format!("\"{name}\": false"), &format!("\"{name}\": true"));
    let own = r#", {"name": {"type": "project", "dotCodexFolder": "/x/.codex"}}"#;
    for bad in [on("hooks"), on("enabled"), on("unified_exec_tty"), config("").replace("disabled", "live"), config(own)] {
        assert!(ends(&hear(&mut begun(), &bad)), "{bad}");
    }
    let more = |on: &str| config("").replace(r#""features": {"#, &format!(r#""features": {{"config_tools": {on}, "#));
    assert!(!words(Path::new("/a"), false).join(" ").contains("config_tools")); // the real one refuses it as `-c`
    assert!(ends(&hear(&mut begun(), &more("true"))) && hear(&mut begun(), &more("false")).is_empty());
    let off = own.replace("}}", r#"}, "disabledReason": "x"}"#);
    assert_eq!(hear(&mut begun(), &config(&off)), []);
    for bad in [
        thread("on-request", "user", WRITES),
        thread("never", "user", WRITES),
        thread("untrusted", "auto_review", WRITES),
        thread("untrusted", "user", r#"{"type": "dangerFullAccess"}"#),
        thread("untrusted", "user", &WRITES.replace("[]", "[\"/\"]")),
        thread("untrusted", "user", &WRITES.replace("false", "true")),
    ] {
        assert!(ends(&hear(&mut begun(), &bad)), "{bad}");
    }
    let other = Session::new("019b0000-0000-7000-8000-000000000002").ok();
    assert!(ends(&hear(&mut Codex::new(&root(), May::Write, other, false), &thread("untrusted", "user", WRITES))));
    let kept = |store: &str| {
        config("").replacen(r#""config": {"#, &format!(r#""config": {{"cli_auth_credentials_store": "{store}", "#), 1)
    };
    assert!(words(&root(), true).contains(&r#"cli_auth_credentials_store="file""#.into()));
    for (store, bad) in [("file", false), ("keyring", true), ("auto", true)] {
        assert_eq!(ends(&hear(&mut Codex::new(&root(), May::Write, None, true), &kept(store))), bad, "{store}");
    }
    let changed = r#"{"method": "thread/settings/updated", "params": {"threadId": "THREAD", "threadSettings": {"approvalPolicy": "never"}}}"#;
    assert!(ends(&hear(&mut works(May::Write), changed)));
}

#[test]
fn r4_a_rule_of_the_person_that_lets_commands_run_is_said_before_the_talk() {
    let at = root().join(format!("talk-codex-rules-{}", std::process::id()));
    std::fs::create_dir_all(at.join("rules")).unwrap();
    let said = config(&format!(r#", {{"name": {{"type": "user", "file": "{}/config.toml"}}}}"#, at.display()));
    let heard = |text: &str| {
        std::fs::write(at.join("rules/default.rules"), text).unwrap();
        hear(&mut Codex::new(&root(), May::Read, None, false), &said)
    };
    assert_eq!(heard("# nothing\n\n"), []);
    assert!(ends(&heard("prefix_rule(pattern=[\"git\"], decision=\"allow\")\n")));
    std::fs::remove_dir_all(&at).unwrap();
}

#[test]
fn r4_only_what_is_understood_is_asked_and_a_tool_that_does_not_ask_ends_the_talk() {
    let mut codex = works(May::Write);
    let ask = |more: &str| {
        format!(
            r#"{{"id": 0, "method": "item/commandExecution/requestApproval", "params": {{"threadId": "THREAD", "turnId": "t", "itemId": "i", "command": "/bin/zsh -lc 'touch a'", "cwd": "ROOT"{more}}}}}"#
        )
    };
    let mut input = |said: &str| match hear(&mut codex, said).pop() {
        Some(Heard::Asks(asked)) => asked.input,
        other => panic!("{other:?}"),
    };
    assert_eq!(input(&ask("")).to_json(), r#"{"command": "touch a", "shell": "/bin/zsh -lc"}"#);
    assert_eq!(of(&input(&ask(r#", "reason": "out of the sandbox""#)), "reason"), &word("out of the sandbox"));
    for more in [
        r#", "kind": "writeStdin""#,
        r#", "networkApprovalContext": {"host": "x"}"#,
        r#", "additionalPermissions": {"network": true}"#,
        r#", "environmentId": "remote""#,
    ] {
        assert_eq!(input(&ask(more)), Value::Null, "{more}");
    }
    for (from, to) in [("ROOT", "/"), ("THREAD", "other"), (r#""t""#, r#""u""#)] {
        assert_eq!(input(&ask("").replace(from, to)), Value::Null, "{to}");
    }
    let patch = r#"{"id": 1, "method": "item/fileChange/requestApproval", "params": {"threadId": "THREAD", "turnId": "t", "itemId": "never seen"}}"#;
    assert_eq!(input(patch), Value::Null);
    let started = |thread: &str, kind: &str| {
        format!(r#"{{"method": "item/started", "params": {{"threadId": "{thread}", "item": {{"type": "{kind}", "id": "x"}}}}}}"#)
    };
    for kind in ["mcpToolCall", "dynamicToolCall", "collabAgentToolCall", "webSearch", "imageView", "imageGeneration", "new", ""]
    {
        assert!(ends(&hear(&mut works(May::Write), &started("THREAD", kind))), "{kind}");
    }
    assert!(ends(&hear(&mut works(May::Write), &started("another", "commandExecution"))));
}

#[test]
fn r3_r4_the_answers_are_those_that_codex_was_seen_to_take() {
    let mut codex = works(May::Write);
    codex.more();
    let asked =
        |tool: Option<&str>| Asked { id: "0".into(), tool: tool.map(Into::into), using: Some("i".into()), input: Value::Null };
    let mut said = |tool, answer| String::from_utf8(codex.answer(&asked(tool), &answer)).unwrap();
    assert_eq!(said(Some("Shell"), Answer::Yes(Value::Null)), "{\"id\":0,\"result\":{\"decision\":\"accept\"}}\n");
    let no = "{\"id\":0,\"result\":{\"decision\":\"decline\"}}\n";
    let why = said(Some("Patch"), Answer::No("use b".into()));
    assert!(why.starts_with(no) && why.contains("turn/steer") && why.contains("use b"), "{why}");
    // A turn that is stopped is told no more.
    assert_eq!(said(Some("Shell"), Answer::Ends("x".into())), no);
    assert!(said(None, Answer::Ends("x".into())).contains(r#""error":{"code":-32601"#));
    let stop = String::from_utf8(codex.interrupt()).unwrap();
    assert!(stop.contains(r#""method":"turn/interrupt""#) && stop.contains(r#""turnId":"t""#), "{stop}");
}
