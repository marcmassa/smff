//! Built-in English and Spanish markers. Word boundaries differ for identifiers and hyphenated names.
use base::chars::{digit, is_word};

use super::values::spans;

#[derive(Clone, Copy, Default)]
pub(super) struct Marks {
    pub trace: bool,
    pub review: bool,
    pub deviation: bool,
    pub decision: bool,
    pub open: bool,
    pub next: bool,
    pub verdict: bool,
    pub reason: bool,
    pub unfixed: bool,
    pub answer: bool,
}

fn joined(c: char) -> bool {
    is_word(c) || c == '-'
}

fn numbered(c: char) -> bool {
    digit(c).is_some()
}

fn starts(text: &str, choices: &[&str]) -> bool {
    choices.iter().any(|s| text.starts_with(s))
}

fn labelled(text: &str, choices: &[&str]) -> bool {
    choices.iter().any(|s| text.strip_prefix(s).is_some_and(|tail| tail.trim_start().starts_with([':', '—', '-'])))
}

fn trace(rest: &str) -> bool {
    let Some(tail) = rest.strip_prefix('r') else { return false };
    let tail = tail.strip_prefix("<n>").unwrap_or(tail).trim_start();
    ["↔", "<->", "→", "->"]
        .iter()
        .any(|arrow| tail.strip_prefix(arrow).is_some_and(|tail| starts(tail.trim_start(), &["test", "prueba"])))
}

fn answered(word: &str, rest: &str) -> bool {
    matches!(word.strip_suffix('s').unwrap_or(word), "owner" | "human" | "maintainer" | "user")
        && rest.starts_with(char::is_whitespace)
        && starts(rest.trim_start(), &["answered", "chose", "decided"])
}

impl Marks {
    pub fn read(text: &str) -> Self {
        let prose = spans(text).map(|(code, part)| if code { " " } else { part }).collect::<String>().to_lowercase();
        let has = |words: &[&str]| words.iter().any(|w| prose.contains(w));
        let mut found = Self {
            trace: has(&["trace", "trazab", "cobertura", "coverage"]),
            review: has(&["finding", "hallazgo"]),
            deviation: has(&["deviat", "desvia", "departure", "diverge"]),
            decision: has(&["decision", "decisión", "tradeoff", "trade-off"]),
            open: has(&[
                "blocker",
                "blocked",
                "question",
                "unresolved",
                "left for later",
                "backlog",
                "abiert",
                "bloque",
                "pregunta",
                "sin resolver",
                "por decidir",
            ]),
            next: has(&[
                "remaining",
                "for whoever",
                "continues",
                "handoff",
                "hand-off",
                "later phases",
                "siguiente",
                "proxim",
                "próxim",
                "pendiente",
            ]),
            verdict: has(&["changes required", "changes_required"])
                || prose.match_indices("veredicto").any(|(i, _)| labelled(&prose[i..], &["veredicto"])),
            reason: has(&[
                "because",
                "so that",
                "to avoid",
                "instead of",
                "rather than",
                "otherwise",
                "porque",
                "ya que",
                "para que",
                "en lugar de",
                "en vez de",
                "debido",
                "por eso",
            ]),
            unfixed: has(&[
                "not changed",
                "left as is",
                "left for later",
                "left open",
                "won't fix",
                "wont fix",
                "deferred",
                "not fixed",
                "still open",
                "not addressed",
                "no se cambi",
                "sin cambio",
                "se deja",
                "aplazad",
                "sin corregir",
                "no corregid",
            ]),
            answer: labelled(prose.trim_start_matches(|c| !is_word(c)), &["a", "answer", "respuesta"])
                || prose.split('→').skip(1).any(|s| starts(s.trim_start(), &["default", "decided"])),
        };
        let mut previous = None;
        for (i, c) in prose.char_indices() {
            if is_word(c) && !previous.is_some_and(is_word) {
                let tail = &prose[i..];
                let end = tail.find(|c| !is_word(c)).unwrap_or(tail.len());
                let (word, rest) = tail.split_at(end);
                if previous != Some('-') {
                    found.trace |= trace(tail);
                    found.review |= starts(word, &["revision", "revisión"])
                        || matches!(word, "review" | "reviews" | "reviewer" | "reviewers") && !rest.starts_with(joined);
                    found.open |= word == "open" && !rest.starts_with(joined);
                }
                found.review |= starts(word, &["ronda", "audit"])
                    || tail.strip_prefix("round").is_some_and(|r| r.trim_start().starts_with(numbered));
                found.decision |= word == "adr" || starts(word, &["chose", "decid", "eleg"]);
                found.open |= word == "todo"
                    || starts(word, &["owner", "dueno", "dueño"])
                    || word.strip_prefix('q').is_some_and(|n| !n.is_empty() && n.chars().all(numbered));
                found.next |= word == "next" || starts(word, &["pending", "queda", "falta"]);
                found.verdict |= labelled(tail, &["verdict"])
                    || matches!(word, "approve" | "approved" | "aprobado" | "aprobada" | "rechazado" | "rechazada");
                found.reason |= matches!(word, "since" | "why");
                found.answer |= answered(word, rest) || starts(tail, &["respuesta del", "respondio", "respondió"]);
            }
            previous = Some(c);
        }
        found
    }

    pub fn issue(self) -> bool {
        self.open || self.answer || self.unfixed
    }
}
