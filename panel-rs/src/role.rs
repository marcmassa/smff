//! Infer work only after the log has assigned tasks and linked agents.
use crate::chars::{digit, is_word};

fn work(word: &str) -> Option<&'static str> {
    match word {
        "implementer" | "builder" | "developer" | "coder" | "programmer" => Some("build"),
        "reviewer" | "review" | "auditor" => Some("review"),
        "architect" => Some("spec"),
        _ => None,
    }
}

pub(super) fn infer(role: &str) -> Option<&'static str> {
    let role = role.rsplit(':').next()?;
    // Split both codeReviewer and QACoder before folding case.
    let mut split = String::new();
    let mut letters = role.chars().peekable();
    let mut prev = ' ';
    while let Some(c) = letters.next() {
        if c.is_ascii_uppercase()
            && (prev.is_ascii_lowercase() || prev.is_ascii_uppercase() && letters.peek().is_some_and(char::is_ascii_lowercase))
        {
            split.push('-');
        }
        split.push(c);
        prev = c;
    }
    let lower = split.to_lowercase();
    if matches!(lower.as_str(), "worker" | "build") {
        return Some("build");
    }
    let words: Vec<_> = lower
        .split(|c| c == '_' || !is_word(c) || digit(c).is_some())
        .filter(|s| !matches!(*s, "" | "agent" | "subagent"))
        .collect();
    match words.as_slice() {
        [first, last] if *first != "review" && work(last).is_none() && !last.ends_with("er") && !last.ends_with("or") => {
            work(first)
        }
        _ => work(words.last()?),
    }
}

#[cfg(test)]
mod tests {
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
}
