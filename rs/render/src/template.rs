//! `{{ a.b }}` and `{{ LOOP:key }}…{{ ENDLOOP }}`.
use base::chars::is_space;
use base::error::Found;
use base::json::Value;
use kernel::python::str_of;

use crate::project::json;

/// What a template can name: the values of a render and, before them, those of one entry.
#[derive(Clone)]
pub struct Scope<'a> {
    all: &'a Value,
    own: Vec<(&'a str, &'a Value)>,
}

impl<'a> Scope<'a> {
    pub fn new(all: &'a Value) -> Self {
        Self { all, own: Vec::new() }
    }

    pub fn with(&self, name: &'a str, value: &'a Value) -> Self {
        let mut found = self.clone();
        found.own.push((name, value));
        found
    }

    fn find(&self, name: &str) -> Option<&'a Value> {
        let mut parts = name.split('.');
        let first = parts.next()?;
        let own = self.own.iter().rev().find(|(known, _)| *known == first).map(|(_, value)| *value);
        parts.try_fold(own.or_else(|| self.all.get(first))?, |value, part| value.get(part))
    }
}

/// The word of a `{{ word }}` at the start of a text, and what comes after.
fn tag(text: &str) -> Option<(&str, &str)> {
    let inner = text.strip_prefix("{{")?.trim_start_matches(is_space);
    let end = inner.find(|c: char| !c.is_ascii_alphanumeric() && !matches!(c, '_' | '.' | ':')).unwrap_or(inner.len());
    let (word, rest) = inner.split_at(end);
    Some((word, rest.trim_start_matches(is_space).strip_prefix("}}")?))
}

fn is_name(word: &str) -> bool {
    word.starts_with(|c: char| c.is_ascii_alphabetic() || c == '_') && !word.contains(':')
}

/// Each `{{ … }}` that `change` takes gives its text and where to go on; the rest stays as it is.
fn each<'t>(text: &'t str, mut change: impl FnMut(&'t str, &'t str) -> Found<Option<(String, &'t str)>>) -> Found<String> {
    let (mut found, mut rest) = (String::with_capacity(text.len()), text);
    while let Some(place) = rest.find("{{") {
        found.push_str(&rest[..place]);
        rest = &rest[place..];
        let changed = match tag(rest) {
            Some((word, after)) => change(word, after)?,
            None => None,
        };
        match changed {
            Some((said, after)) => {
                found.push_str(&said);
                rest = after;
            }
            None => {
                found.push('{');
                rest = &rest[1..];
            }
        }
    }
    found.push_str(rest);
    Ok(found)
}

/// Where the first `{{ ENDLOOP }}` is, and what comes after it.
fn end(text: &str) -> Option<(&str, &str)> {
    text.match_indices("{{").find_map(|(place, _)| match tag(&text[place..]) {
        Some(("ENDLOOP", after)) => Some((&text[..place], after)),
        _ => None,
    })
}

/// The loops first, and then the names, also those in what a loop gave: the same bytes as always.
pub fn fill(template: &str, scope: &Scope) -> Found<String> {
    let looped = each(template, |word, after| {
        let Some(key) = word.strip_prefix("LOOP:").filter(|key| is_name(key) && !key.contains('.')) else { return Ok(None) };
        let Some((body, after)) = end(after) else { return Ok(None) };
        let mut said = String::new();
        for item in scope.find(key).and_then(Value::list).unwrap_or_default() {
            said.push_str(&fill(body, &scope.with("item", item))?);
        }
        Ok(Some((said, after)))
    })?;
    each(&looped, |word, after| {
        if !is_name(word) {
            return Ok(None);
        }
        let said = match scope.find(word) {
            None | Some(Value::Null) => String::new(),
            Some(value @ (Value::List(_) | Value::Dict(_))) => json(value)?,
            Some(value) => str_of(value),
        };
        Ok(Some((said, after)))
    })
}
