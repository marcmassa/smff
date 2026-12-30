use super::*;

#[test]
fn a_question_without_an_answer_is_counted() {
    let points = "# T\n## Open questions\n1. **Q1** One?\n   - a detail\n2. **Q2** Two?\n## Next\n- not one\n";
    for (text, count) in [
        (points, 2),
        ("## Preguntas abiertas\n\n- Ninguna.\n", 0),
        ("## 7. Open questions\n\nNone.\n", 0),
        ("## Open questions\nWho pays?\n", 1),
        ("### Open question\n| Q | Proposal |\n|---|---|\n| Q1 | yes |\n", 1),
        ("```\n## Open questions\n- One?\n```\n", 0),
        ("- Open questions are below\n- One?\n", 0),
    ] {
        assert_eq!(asked(text), count, "{text}");
    }
}

#[test]
fn an_answer_is_what_was_proposed_or_words() {
    assert_eq!(answered(r#"{"Q1": true, "Q2": " A\n B "}"#), Some(vec!["Q1: as proposed".into(), "Q2: A B".into()]));
    assert_eq!(answered("{}"), Some(vec![]));
    for bad in ["[]", "x", r#"{"Q1": false}"#, r#"{"Q1": " "}"#, r#"{"Q1": null}"#] {
        assert_eq!(answered(bad), None, "{bad}");
    }
}
