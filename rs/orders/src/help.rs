//! What the help of a CLI says that it has.
//!
//! An entry is its names, what each one takes, and its text, two spaces away or in the next line, further in. The text of another
//! entry can name an option, also at the beginning of a line, and that does not count.
use base::chars::{is_space, is_word};

/// Columns before the names of an entry.
const DEEPEST: usize = 8;

/// Whether there is an entry for this option or command, with this value in it.
pub fn has(said: &str, option: &str, value: Option<&str>) -> bool {
    let lines: Vec<&str> = said.split('\n').collect();
    let mut entries: Vec<(Vec<&str>, String)> = Vec::new();
    for (at, line) in lines.iter().enumerate() {
        match (entry(line, lines.get(at + 1).copied()), entries.last_mut()) {
            (Some((names, text)), _) => entries.push((names, text.into())),
            (None, Some((_, text))) => {
                text.push('\n');
                text.push_str(line);
            }
            (None, None) => (),
        }
    }
    let first = entries.iter().find(|(names, _)| names.contains(&option));
    first.is_some_and(|(_, text)| value.is_none_or(|value| whole(text, value)))
}

/// Whether a text has these words, and not as a part of others.
fn whole(text: &str, words: &str) -> bool {
    let more = |one: Option<char>| one.is_some_and(|one| one == '-' || is_word(one));
    text.match_indices(words)
        .any(|(at, _)| !more(text[..at].chars().next_back()) && !more(text[at + words.len()..].chars().next()))
}

fn spaces(line: &str) -> usize {
    line.len() - line.trim_start_matches(' ').len()
}

/// The names of the entry that begins in this line, and the rest of the line.
fn entry<'a>(line: &'a str, next: Option<&str>) -> Option<(Vec<&'a str>, &'a str)> {
    let deep = spaces(line);
    if !(1..=DEEPEST).contains(&deep) {
        return None;
    }
    let (mut names, mut rest) = (Vec::new(), &line[deep..]);
    loop {
        let word = rest.trim_start_matches('-');
        let dashes = rest.len() - word.len();
        if dashes > 2 || dashes == 0 && !names.is_empty() || !word.starts_with(is_word) {
            return None;
        }
        let end = dashes + word.find(|one| one != '-' && !is_word(one)).unwrap_or(word.len());
        names.push(&rest[..end]);
        rest = &rest[end..];
        match rest.strip_prefix(", ") {
            Some(more) => rest = more,
            None => break,
        }
    }
    while let Some(more) = value(rest) {
        rest = more;
    }
    let text = |from: &str, least: usize| {
        let far = spaces(from);
        far >= least && from[far..].starts_with(|one| !is_space(one))
    };
    let below = rest.trim_start_matches(' ').is_empty() && next.is_some_and(|next| text(next, deep + 1));
    (text(rest, 2) || below).then_some((names, rest))
}

/// What is after a `<value>` or a `[value]`.
fn value(rest: &str) -> Option<&str> {
    let inner = rest.strip_prefix([' ', '=']).unwrap_or(rest).strip_prefix(['<', '['])?;
    let more = &inner[inner.find(['<', '>', '[', ']'])?..];
    let more = more.strip_prefix(['>', ']'])?;
    Some(more.strip_prefix("...").unwrap_or(more))
}

/// A text without the colours of a terminal.
pub fn plain(said: &str) -> String {
    let mut parts = said.split("\x1b[");
    let mut found = String::from(parts.next().unwrap_or_default());
    for part in parts {
        let rest = part.trim_start_matches(|one| matches!(one, '0'..='?')).trim_start_matches(|one| matches!(one, ' '..='/'));
        match rest.strip_prefix(|one| matches!(one, '@'..='~')) {
            Some(rest) => found.push_str(rest),
            None => {
                found.push_str("\x1b[");
                found.push_str(part);
            }
        }
    }
    found
}
