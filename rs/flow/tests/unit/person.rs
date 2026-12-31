use super::*;

#[test]
fn r6_inside_only_an_agent_signs_a_review() {
    let review = |by| refused("review", Some("approved"), Some(by));
    for by in ["Ana", "Claude", "MarcMassa (project owner)", "", "the agency of Ana"] {
        assert_eq!(review(by), Some(PERSON), "{by}");
        assert_eq!(refused("review", Some("changes_requested"), Some(by)), Some(PERSON), "{by}");
    }
    for by in ["Claude Code, an agent that built nothing of it", "two independent review sub-agents (Rust; page)", "SUBAGENT 3"] {
        assert_eq!(review(by), None, "{by}");
    }
    // An agent does not decide for a person either.
    assert!(refused("review", Some("waived"), Some("an agent")).unwrap().starts_with("waive"));
    assert!(refused("approve", None, Some("an agent")).unwrap().starts_with("approve"));
    assert!(refused("recover", None, None).unwrap().starts_with("decide"));
    assert_eq!(refused("transition", None, None), None);
}

#[test]
fn r6_the_name_of_who_approves_is_seen_whatever_is_said_besides() {
    let list = base::json::parse(
        r#"{"features": [{"id": "F-0"}, {"spec_approval": {"reviewer": "Ana Li (owner)"}}, {"spec_approval": {"reviewer": "an agent"}}]}"#,
    )
    .unwrap();
    for by in ["Ana Li, by her agent", "the agent of ANA  LI"] {
        assert_eq!(signed(&list, by), Some(PERSON), "{by}");
    }
    for by in ["a review agent", "an analysis agent, Li"] {
        assert_eq!(signed(&list, by), None, "{by}");
    }
}
