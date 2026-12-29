//! The check of spec_text.py that a tasks.md is finished.
use std::collections::BTreeSet;

use base::chars::{digit, is_space, is_word};
use base::error::{Found, wrong};
use base::text::{lines, strip};

fn digits(text: &str) -> &str {
    text.trim_start_matches(|c| digit(c).is_some())
}

fn hidden(comment: &str) -> bool {
    let mut previous_word = false;
    for (at, c) in comment.char_indices() {
        let tail = &comment[at + c.len_utf8()..];
        if c == '['
            && (tail.starts_with(']') || tail.chars().next().is_some_and(|c| c != '\n' && tail[c.len_utf8()..].starts_with(']')))
        {
            return true;
        }
        if c == 'T' && !previous_word {
            let after = digits(tail);
            if after.len() < tail.len() && !after.starts_with(is_word) {
                return true;
            }
        }
        previous_word = is_word(c);
    }
    false
}

// A hidden declaration anywhere takes precedence over errors on earlier lines.
fn visible(mut text: &str) -> Found<String> {
    let mut out = String::new();
    while let Some((before, comment)) = text.split_once("<!--") {
        out.push_str(before);
        let (body, rest) = comment.split_once("-->").unwrap_or((comment, ""));
        if hidden(body) {
            return wrong("task declarations must not be hidden in HTML comments");
        }
        text = rest;
    }
    out.push_str(text);
    Ok(out)
}

fn unquote(line: &str) -> &str {
    let mut rest = line.trim_start_matches(is_space);
    while let Some(after) = rest.strip_prefix('>') {
        rest = after.strip_prefix(is_space).unwrap_or(after);
    }
    rest.trim_start_matches(is_space)
}

fn bullet(line: &str) -> Option<&str> {
    if let Some(rest) = line.strip_prefix(['-', '*', '+']) {
        return Some(rest);
    }
    let rest = digits(line);
    if rest.len() == line.len() { None } else { rest.strip_prefix(['.', ')']) }
}

fn checkbox(line: &str) -> Option<(bool, &str)> {
    let inside = bullet(line).unwrap_or(line).trim_start_matches(is_space).strip_prefix('[')?;
    let mark = inside.chars().next()?;
    for end in [mark.len_utf8(), 0] {
        if let Some(tail) = inside[end..].strip_prefix(']')
            && !tail.starts_with('(')
        {
            return Some((end > 0 && matches!(mark, 'x' | 'X'), tail.trim_start_matches(is_space)));
        }
    }
    None
}

fn emphasis(text: &str) -> &str {
    text.strip_prefix("**").or_else(|| text.strip_prefix("__")).unwrap_or(text)
}

// TASK_ID ends at a word boundary. If the last dotted part has none, the previous dot is a boundary too.
// BARE_TASK has its own set of permitted ends and needs a space after a bullet.
fn identifier(text: &str, bare: bool) -> Option<&str> {
    let task = emphasis(text);
    let mut rest = task.strip_prefix('T')?;
    let mut matched = None;
    loop {
        let next = digits(rest);
        if next.len() == rest.len() {
            break;
        }
        let ends = if bare {
            let tail = emphasis(next);
            tail.is_empty() || tail.starts_with(is_space) || tail.starts_with([':', '—', '–', '-'])
        } else {
            !next.starts_with(is_word)
        };
        if ends {
            matched = Some(&task[..task.len() - next.len()]);
        }
        let Some(after) = next.strip_prefix('.') else { break };
        rest = after;
    }
    matched
}

/// Every box has to be a task with its number and its mark; what is hidden or has no box is an error that names it.
pub fn validate_tasks(tasks: &str) -> Found<()> {
    let visible = visible(tasks)?;
    let mut seen = BTreeSet::new();
    let mut unfinished = Vec::new();
    for line in lines(&visible).map(unquote) {
        let Some((done, title)) = checkbox(line) else {
            let bare = bullet(line).filter(|s| s.starts_with(is_space)).unwrap_or(line).trim_start_matches(is_space);
            if identifier(bare, true).is_some() {
                return wrong(format!("task declaration has no checkbox: {}", strip(line)));
            }
            continue;
        };
        let Some(task) = identifier(title, false) else {
            return wrong(format!("malformed task declaration: {}", strip(line)));
        };
        if !seen.insert(task) {
            return wrong(format!("duplicate task identifier: {task}"));
        }
        if !done {
            unfinished.push(task);
        }
    }
    if seen.is_empty() {
        return wrong("no required tasks found");
    }
    if !unfinished.is_empty() {
        return wrong(format!("unfinished required tasks: {}", unfinished.join(", ")));
    }
    Ok(())
}

#[cfg(test)]
#[path = "../tests/unit/spec_text.rs"]
mod tests;
