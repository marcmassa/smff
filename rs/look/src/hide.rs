//! Secrets in addresses. What Git would run is shown, so a mask never takes a part that a shell would understand.
use base::chars::is_space;
use base::json::Value;
use base::text::{cut, visible};

/// Characters of a setting or of a note that are shown.
const LONG: usize = 500;
const MASK: &str = "[redacted]";
const NAMES: [&str; 4] = ["access_token", "token", "password", "api_key"];

/// Signs that end an address: those of a shell, and those that `visible` puts for what is not seen.
fn ends(one: char) -> bool {
    ";|&$`()<>\"'\\{},".contains(one) || ('\u{2400}'..='\u{2421}').contains(&one)
}

/// The bytes at the start of a text that are of an address and not one of `but`.
fn run(text: &str, but: &str, spaces: bool) -> usize {
    let stops = |one: char| ends(one) || but.contains(one) || if spaces { matches!(one, '\r' | '\n') } else { is_space(one) };
    text.find(stops).unwrap_or(text.len())
}

/// How much of what follows `://` is a user and a password, with its `@`. A password can have a `/`; that of a note, spaces too.
fn authority(text: &str, spaces: bool) -> Option<usize> {
    if let Some(at) = text[..run(text, "/?#", false)].rfind('@').filter(|at| *at > 0) {
        return Some(at + 1);
    }
    let user = run(text, "/:@?#", false);
    let rest = text[user..].strip_prefix(':')?;
    let secret = run(rest, ":@?#", spaces);
    rest[secret..].starts_with('@').then_some(user + 1 + secret + 1)
}

/// The same when a quote cuts it before its `@`. A port before the quote stays.
fn torn(text: &str) -> Option<usize> {
    let user = run(text, "/:@?#", false);
    let rest = text[user..].strip_prefix(':')?;
    let secret = run(rest, "/@?#", false);
    let is_port = rest[..secret].bytes().all(|byte| byte.is_ascii_digit());
    (secret > 0 && !is_port && rest[secret..].starts_with(['\'', '"'])).then_some(user + 1 + secret)
}

fn of_addresses(text: &str, spaces: bool) -> String {
    let (mut found, mut rest) = (String::with_capacity(text.len()), text);
    while let Some(at) = rest.find("://") {
        let (before, after) = rest.split_at(at + 3);
        found.push_str(before);
        rest = after;
        if let Some(end) = authority(rest, spaces) {
            found.extend([MASK, "@"]);
            rest = &rest[end..];
        } else if let Some(end) = torn(rest) {
            found.push_str(MASK);
            rest = &rest[end..];
        }
    }
    found + rest
}

fn of_questions(text: &str) -> String {
    let (mut found, mut rest) = (String::with_capacity(text.len()), text);
    while let Some(at) = rest.find(['?', '&']) {
        let (before, after) = rest.split_at(at + 1);
        found.push_str(before);
        rest = after;
        let named = |name: &&&str| {
            rest.get(..name.len()).is_some_and(|said| said.eq_ignore_ascii_case(name)) && rest[name.len()..].starts_with('=')
        };
        if let Some(name) = NAMES.iter().find(named) {
            let (name, value) = rest.split_at(name.len() + 1);
            let end = run(value, "#", false);
            found.push_str(name);
            found.push_str(if end > 0 { MASK } else { "" });
            rest = &value[end..];
        }
    }
    found + rest
}

pub(crate) fn hidden(text: &str) -> String {
    of_questions(&of_addresses(text, false))
}

fn short(text: String) -> String {
    let said = cut(&text, LONG);
    if said.len() == text.len() { text } else { format!("{said} [...]") }
}

pub(crate) fn setting(text: &str) -> String {
    short(hidden(&visible(text, false)))
}

/// A note that a person wrote: its password can have spaces.
pub(crate) fn note(text: &str) -> String {
    short(of_questions(&of_addresses(&visible(text, false), true)))
}

/// All the texts of an answer but `programs` and `left`, which were masked before they were cut.
pub(crate) fn clean(value: Value) -> Value {
    match value {
        Value::Text(said) => Value::Text(hidden(&said)),
        Value::List(all) => Value::List(all.into_iter().map(clean).collect()),
        Value::Dict(all) => {
            let one = |(name, value): (String, Value)| {
                let value = if matches!(name.as_str(), "programs" | "left") { value } else { clean(value) };
                (name, value)
            };
            Value::Dict(all.into_iter().map(one).collect())
        }
        other => other,
    }
}

#[cfg(test)]
#[path = "../tests/unit/hide.rs"]
mod tests;
