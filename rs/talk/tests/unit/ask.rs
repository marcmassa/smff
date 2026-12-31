use std::fs::{create_dir_all, write};

use super::*;

struct Shop(PathBuf);

impl Drop for Shop {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

fn shop(name: &str) -> Shop {
    let at = std::env::temp_dir().join(format!("talk-ask-{name}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&at);
    create_dir_all(at.join(".agents")).unwrap();
    write(at.join("run.sh"), "one\ntwo\nthree\n").unwrap();
    write(at.join(".agents/agentic.json"), r#"{"quality_checks": [{"id": "a", "command": ["bash", "run.sh", "a b"]}]}"#).unwrap();
    Shop(resolved(&at))
}

fn asked(id: &str, tool: &str, input: Value) -> Asked {
    Asked { id: id.into(), tool: Some(tool.into()), using: Some(format!("use-{id}")), input }
}

fn bash(id: &str, command: &str) -> Asked {
    asked(id, "Bash", dict([("command", word(command)), ("description", word("x"))]))
}

fn say(asks: &Asks, yes: bool, talk: bool) -> Said {
    let digest = of(&asks.shown(), "digest").text().unwrap_or_default().into();
    Said { digest, yes, text: "use b".into(), answers: Value::Null, talk }
}

fn yes(now: &Now) -> bool {
    matches!(now, Now::Answer(_, Answer::Yes(_)))
}

#[test]
fn r4_an_answer_is_of_one_question_and_of_one_use() {
    let shop = shop("once");
    let mut asks = Asks::new("t", &shop.0, May::Write, Checks::default());
    assert_eq!([asks.ask(bash("1", "touch a")), asks.ask(bash("2", "touch a"))], [Now::Waits, Now::Waits]);
    let first = say(&asks, true, false);
    assert!(asks.answer(Said { digest: String::new(), ..say(&asks, true, false) }).is_err());
    let used = Said { digest: first.digest.clone(), ..say(&asks, true, false) };
    let Ok(Now::Answer(one, Answer::Yes(input))) = asks.answer(first) else { panic!() };
    assert_eq!((one.id.as_str(), &input), ("1", &one.input));
    assert!(asks.answer(used).is_err());
    let second = say(&asks, false, false);
    let again = Said { digest: second.digest.clone(), ..say(&asks, true, false) };
    assert_eq!(asks.answer(second).unwrap(), Now::Answer(bash("2", "touch a"), Answer::No("The person said no: use b".into())));
    assert!(asks.answer(again).is_err());
    assert!(!asks.unasked("Bash", "use-1") && asks.unasked("Bash", "use-2"));
    // The same request later is another question.
    asks.ask(bash("3", "touch a"));
    let before = say(&asks, true, false);
    asks.over(Some("3"));
    asks.ask(bash("3", "touch a"));
    assert!(asks.answer(before).is_err());
    assert!(asks.answer(Said { digest: "0".repeat(64), ..say(&asks, true, false) }).is_err());
    assert!(asks.late(Duration::from_secs(60)).is_none() && asks.late(Duration::ZERO).is_some());
}

#[test]
fn r4_only_a_known_command_is_allowed_for_the_rest_of_the_talk() {
    let shop = shop("talk");
    let mut asks = Asks::new("t", &shop.0, May::Write, Checks::default());
    asks.ask(bash("1", "touch a"));
    assert!(asks.answer(say(&asks, true, true)).is_err());
    assert!(yes(&asks.answer(say(&asks, true, false)).unwrap()));
    assert_eq!(asks.ask(bash("2", "touch a")), Now::Waits);
    asks.over(None);
    asks.ask(bash("3", "ls -a"));
    assert!(yes(&asks.answer(say(&asks, true, true)).unwrap()));
    assert!(yes(&asks.ask(bash("4", "ls -a"))));
    for other in ["ls", "ls -a; touch a", "ls -a "] {
        assert_eq!(asks.ask(bash("5", other)), Now::Waits, "{other}");
    }
    let back = dict([("command", word("ls -a")), ("run_in_background", Value::Bool(true))]);
    assert_eq!(asks.ask(asked("6", "Bash", back)), Now::Waits);
}

#[test]
fn r5_a_check_runs_as_it_was_and_asks_with_the_difference_once_it_changed() {
    let shop = shop("checks");
    let ours = "bash run.sh 'a b'";
    assert_eq!(Asks::new("t", &shop.0, May::Write, Checks::default()).ask(bash("0", ours)), Now::Waits);
    let mut asks = Asks::new("t", &shop.0, May::Checks, Checks::now(&shop.0).unwrap());
    assert!(yes(&asks.ask(bash("1", ours))));
    for other in ["bash run.sh a b", "bash run.sh 'a b' c", "bash run.sh 'a b'; ls", "bash run.sh 'a b' > x", "bash run.sh"] {
        assert_eq!(asks.ask(bash("2", other)), Now::Waits, "{other}");
    }
    asks.over(None);
    write(shop.0.join("run.sh"), "one\nrm\nthree\n").unwrap();
    assert_eq!(asks.ask(bash("3", ours)), Now::Waits);
    let changed = of(&asks.shown(), "changed").clone();
    assert!(changed.to_json().contains(r#""before": "one\ntwo\nthree\n", "after": "one\nrm\nthree\n""#), "{}", changed.to_json());
    // It changes again between the question and the answer: it is shown again.
    let old = say(&asks, true, false);
    write(shop.0.join("run.sh"), "one\nworse\nthree\n").unwrap();
    assert_eq!(asks.answer(old).unwrap(), Now::Waits);
    assert!(of(&asks.shown(), "changed").to_json().contains("worse"));
    asks.over(None);
    write(shop.0.join("run.sh"), "one\ntwo\nthree\n").unwrap();
    assert!(yes(&asks.ask(bash("4", ours))));
    let more = r#"{"quality_checks": [{"id": "a", "command": ["bash", "run.sh", "a b"], "paths": ["x"]}]}"#;
    write(shop.0.join(".agents/agentic.json"), more).unwrap();
    assert_eq!(asks.ask(bash("5", ours)), Now::Waits);
}

#[test]
fn r4_all_is_shown_with_what_cannot_be_seen() {
    let shop = shop("shown");
    let mut asks = Asks::new("t", &shop.0, May::Write, Checks::default());
    asks.ask(bash("1", "ls \u{202e}x\u{200b}\r\u{1b}[8m rm"));
    let view = asks.shown();
    assert_eq!(of(&view, "command"), &word("ls <U+202E>x<U+200B>␍␛[8m rm"));
    assert_eq!((of(&view, "hidden"), of(&view, "folder")), (&Value::Int(4), &named(&shop.0)));
    assert_eq!(of(&view, "danger").to_json(), r#"["rm"]"#);
    asks.over(None);
    let long = format!("touch a{}; rm x", " ".repeat(200_000));
    assert!(matches!(asks.ask(bash("2", &long)), Now::Answer(_, Answer::No(_))));
    let input = dict([("file_path", word(shop.0.join(".agents/x").to_str().unwrap())), ("content", word("new"))]);
    asks.ask(asked("3", "Write", input));
    assert_eq!(of(&asks.shown(), "change").to_json(), r#"{"line": 1, "gone": "", "new": "new"}"#);
    asks.over(None);
    std::os::unix::fs::symlink(shop.0.join("run.sh"), shop.0.join(".agents/x")).unwrap();
    let input = dict([("file_path", word(shop.0.join(".agents/x").to_str().unwrap())), ("content", word("one\n2\nthree\n"))]);
    asks.ask(asked("4", "Write", input));
    assert_eq!(of(&asks.shown(), "change").to_json(), r#"{"line": 2, "gone": "two\n", "new": "2\n"}"#);
    assert_eq!(of(&asks.shown(), "file"), &named(&shop.0.join("run.sh")));
}

#[test]
fn r3_r4_a_question_with_options_gets_an_answer_for_each_one() {
    let shop = shop("options");
    let mut asks = Asks::new("t", &shop.0, May::Read, Checks::default());
    let input = dict([("questions", Value::List(vec![dict([("question", word("Red or blue?"))])]))]);
    asks.ask(asked("1", "AskUserQuestion", input.clone()));
    let with = |answers: Value| Said { answers, ..say(&asks, true, false) };
    let (none, other, good) =
        (with(Value::Null), with(dict([("Red?", word("Blue"))])), with(dict([("Red or blue?", word("Blue"))])));
    assert!(asks.answer(none).is_err() && asks.answer(other).is_err());
    let Ok(Now::Answer(_, Answer::Yes(given))) = asks.answer(good) else { panic!() };
    assert_eq!(
        (of(&given, "questions"), of(&given, "answers").to_json().as_str()),
        (of(&input, "questions"), r#"{"Red or blue?": "Blue"}"#)
    );
    let unknown = Asked { tool: None, ..bash("2", "ls") };
    let unnamed = Asked { using: None, ..bash("3", "ls") };
    for one in [unknown, unnamed, bash("4", "ls")] {
        assert!(matches!(asks.ask(one), Now::Answer(_, Answer::No(_))));
    }
}
