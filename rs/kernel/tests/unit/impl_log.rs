use super::*;

#[test]
fn sections_contain_their_children_and_skip_fenced_headings() {
    let text = "# Phase 2 ##\r\n\t~~~\n## Open\n~~~\n### Deviations \n\n## Review\n";
    let sections = index(text);
    assert_eq!(sections.len(), 3);
    assert_eq!(sections[0], Section { start: 1, end: 5, title: "Phase 2".into() });
    let selected = for_phase(&sections, Some(2));
    assert_eq!(selected.len(), 2);
    assert_eq!(selected[1].0.start, 7);
    assert_eq!(for_review(&sections)[0].0.start, 5);
}

#[test]
fn only_the_first_word_can_number_a_phase() {
    assert_eq!(phase_number(4, "• FASE ١٢a"), 12);
    assert_eq!(phase_heading(4, "Revisar fase 1"), "## Phase 5 — Revisar fase 1");
    assert_eq!(phase_heading(4, "PHASE001"), "## PHASE001");
}

#[test]
fn r3_only_the_message_joins_the_words_of_a_title() {
    let root = std::env::temp_dir().join(format!("log-{}", std::process::id()));
    let title = "Phase   2\t —\u{a0}  details";
    let text = format!("## {title}\n{}", "item\n".repeat(BUDGET as usize));
    std::fs::create_dir_all(root.join("progress")).unwrap();
    std::fs::write(root.join("progress/impl_a.md"), &text).unwrap();
    let notes = over_budget(&root, Some(&["a".into()]));
    std::fs::remove_dir_all(root).unwrap();
    assert_eq!(index(&text)[0].title, title);
    assert!(notes[0].contains("\"Phase 2 — details\""));
}
