use super::*;
#[test]
fn roles_can_be_qualified_but_substrings_are_not_jobs() {
    for name in ["team:QACoder", "developer_ui", "subagent-programmer-2", "worker"] {
        assert_eq!(infer(name), Some("build"), "{name}");
    }
    for name in ["reviewer-security", "codeReviewer", "worker:auditor", "developer-reviewer"] {
        assert_eq!(infer(name), Some("review"), "{name}");
    }
    for name in ["previewer", "build-agent", "review-notes", "reviewer-picker", "reviewer:notes", ""] {
        assert_eq!(infer(name), None, "{name}");
    }
}
