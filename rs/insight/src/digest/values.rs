//! Cuts in prose may cost words, never the concrete values they describe.
use std::collections::HashSet;

use base::chars::is_word;
use base::text::cut;

use super::markers::Marks;

/// The delimiters are part of a code span. An unmatched backtick is prose.
pub(super) fn spans(mut text: &str) -> impl Iterator<Item = (bool, &str)> {
    std::iter::from_fn(move || {
        let start = text.find('`').unwrap_or(text.len());
        let (code, size) = if start > 0 {
            (false, start)
        } else if text.is_empty() {
            return None;
        } else {
            let width = text.len() - text.trim_start_matches('`').len();
            let mark = &text[..width];
            let after = &text[width..];
            match after.find(mark) {
                Some(at) => (true, width + at + width),
                None => (false, width),
            }
        };
        let (part, rest) = text.split_at(size);
        text = rest;
        Some((code, part))
    })
}

pub(super) fn path(value: &str) -> bool {
    let v = value.trim_matches(['`', '"', '\'', '(', ')', '[', ']', ',', '.', ';', ':']);
    v.split_once('/').is_some_and(|(a, b)| !b.is_empty() && (!a.is_empty() || b.starts_with(is_word)))
        || v.rsplit_once('.').is_some_and(|(stem, ext)| {
            !stem.is_empty()
                && matches!(
                    ext,
                    "rs" | "js"
                        | "jsx"
                        | "tsx"
                        | "ts"
                        | "py"
                        | "go"
                        | "sh"
                        | "md"
                        | "txt"
                        | "log"
                        | "json"
                        | "toml"
                        | "yaml"
                        | "yml"
                        | "xml"
                        | "java"
                        | "kt"
                        | "c"
                        | "h"
                        | "cpp"
                        | "sql"
                        | "css"
                        | "html"
                )
        })
}

fn values(text: &str) -> Vec<(usize, &str)> {
    let mut offset = 0;
    let mut values = Vec::new();
    for (code, mut rest) in spans(text) {
        offset += rest.len();
        if code {
            values.push((offset - rest.len(), rest));
            continue;
        }
        while let Some(first) = rest.chars().next() {
            let start = offset - rest.len();
            let tail = &rest[first.len_utf8()..];
            if matches!(first, '\'' | '"' | '“' | '‘' | '«') {
                let end = match first {
                    '“' => '”',
                    '‘' => '’',
                    '«' => '»',
                    _ => first,
                };
                if let Some(at) = cut(tail, 120).find(end) {
                    let n = first.len_utf8() + at + end.len_utf8();
                    values.push((start, &rest[..n]));
                    rest = &rest[n..];
                    continue;
                }
            }
            if !is_word(first) && !matches!(first, '.' | '/') {
                rest = tail;
                continue;
            }
            let n = rest.find(|c: char| c.is_whitespace() || "()[]{};:\"".contains(c)).unwrap_or(rest.len());
            let token = rest[..n].trim_end_matches([',', '.', '!', '?']);
            if path(token) {
                values.push((start, token));
            } else if first.is_ascii_digit() {
                let digits = token.trim_start_matches(|c: char| c.is_ascii_digit() || matches!(c, ',' | '.'));
                let unit = rest[n..].trim_start();
                let suffix = unit.split(|c: char| !c.is_alphabetic() && c != '%').next().unwrap_or("");
                if digits.is_empty()
                    && matches!(
                        suffix.to_ascii_lowercase().as_str(),
                        "ns" | "ms"
                            | "μs"
                            | "us"
                            | "s"
                            | "sec"
                            | "seconds"
                            | "min"
                            | "minutes"
                            | "h"
                            | "hours"
                            | "d"
                            | "days"
                            | "b"
                            | "bits"
                            | "bytes"
                            | "kb"
                            | "mb"
                            | "gb"
                            | "tb"
                            | "kib"
                            | "mib"
                            | "gib"
                            | "tib"
                            | "hz"
                            | "px"
                            | "%"
                    )
                {
                    let end = rest.len() - unit.len() + suffix.len();
                    values.push((start, &rest[..end]));
                    rest = &rest[end..];
                    continue;
                }
                values.push((start, token));
            }
            rest = &rest[n..];
        }
    }
    values
}

fn sentences(text: &str) -> Vec<&str> {
    let mut result = Vec::new();
    let (mut offset, mut start) = (0, 0);
    for (code, part) in spans(text) {
        if !code {
            for (at, _) in part.match_indices(['.', '?', '!']) {
                let end = offset + at + 1;
                if text[end..].starts_with(char::is_whitespace)
                    && !text[start..end - 1].trim().chars().all(|c| c.is_ascii_digit())
                {
                    result.push(text[start..end].trim());
                    start = end;
                }
            }
        }
        offset += part.len();
    }
    if start < text.len() {
        result.push(text[start..].trim());
    }
    result
}

pub(super) fn narrative(text: &str) -> String {
    sentences(text).into_iter().filter(|s| s.split_whitespace().any(path)).collect::<Vec<_>>().join(" ")
}

fn prefix(text: &str, room: usize, protected: &[(usize, &str)]) -> usize {
    let part = cut(text, room);
    if part.len() == text.len() {
        return part.len();
    }
    let mut end = part.rfind(char::is_whitespace).unwrap_or(0);
    for &(start, value) in protected {
        if start < end && start + value.len() > end {
            end = start;
        }
    }
    end
}

#[derive(Clone, Copy)]
pub(super) enum Keep {
    Full,
    Item,
    Issue,
    Finding,
}

pub(super) fn compact(text: &str, kind: Keep, cap: usize, seen: &mut HashSet<String>) -> String {
    let mut room = match kind {
        Keep::Full => {
            seen.extend(values(text).into_iter().map(|(_, v)| v.to_owned()));
            return text.into();
        }
        Keep::Issue => cap * 3 / 2,
        Keep::Finding => cap.min(210),
        Keep::Item => cap,
    };
    let mut parts = Vec::new();
    for (i, sentence) in sentences(text).into_iter().enumerate() {
        let concrete = values(sentence);
        let keep = i == 0 || matches!(kind, Keep::Issue | Keep::Finding) || {
            let marks = Marks::read(sentence);
            marks.reason || marks.deviation || marks.issue() || marks.decision || marks.verdict
        };
        let end = if keep { prefix(sentence, room, &concrete) } else { 0 };
        let start = sentence[..end].trim_end();
        if !start.is_empty() {
            room = room.saturating_sub(start.chars().count() + 1);
            parts.push(start);
        }
        let mut cut_values = Vec::new();
        for (position, v) in concrete {
            if seen.insert(v.to_string()) && position >= end {
                cut_values.push(v);
            }
        }
        if (!cut_values.is_empty() || end < sentence.len() && keep) && parts.last() != Some(&"…") {
            parts.push("…");
        }
        parts.extend(cut_values);
    }
    parts.join(" ")
}
