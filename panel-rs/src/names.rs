//! Which features a branch or a text names.
use std::collections::{BTreeSet, HashMap};

use crate::chars::digit;

/// The names of the features by their keys. A text names one only by an identifier with letters and numbers, as FEAT-013: any
/// other is also a word.
#[derive(Default)]
pub struct Names {
    whole: HashMap<String, BTreeSet<String>>,
    ids: HashMap<String, BTreeSet<String>>,
    shapes: Vec<Vec<Part>>,
}

/// Forms of identifier that are looked for in a text.
const SHAPES: usize = 20;

#[derive(Clone, Debug, PartialEq)]
enum Part {
    Text(String),
    Digits,
}

/// An identifier with any number in the place of each of its numbers.
fn shape(id: &str) -> Vec<Part> {
    let mut found = Vec::new();
    for one in id.chars() {
        match (digit(one), found.last_mut()) {
            (Some(_), Some(Part::Digits)) => {}
            (Some(_), _) => found.push(Part::Digits),
            (None, Some(Part::Text(text))) => text.push(one),
            (None, _) => found.push(Part::Text(one.into())),
        }
    }
    found
}

/// Whether a byte of a text goes on with the name beside it.
fn joins(byte: Option<&u8>) -> bool {
    byte.is_some_and(|byte| byte.is_ascii_lowercase() || byte.is_ascii_digit())
}

fn end_of(shape: &[Part], text: &[u8], from: usize) -> Option<usize> {
    let mut place = from;
    for part in shape {
        match part {
            Part::Text(said) => place += text[place..].starts_with(said.as_bytes()).then_some(said.len())?,
            Part::Digits => {
                let digits = text[place..].iter().take_while(|byte| byte.is_ascii_digit()).count();
                place += Some(digits).filter(|count| *count > 0)?;
            }
        }
    }
    (!joins(text.get(place))).then_some(place)
}

impl Names {
    /// `items`: the key, the identifier and the name of each feature.
    pub fn new<'a>(items: impl Iterator<Item = (&'a str, Option<&'a str>, Option<&'a str>)>) -> Self {
        let (mut found, mut counts): (Names, Vec<(Vec<Part>, usize)>) = (Names::default(), Vec::new());
        for (key, id, name) in items {
            let both = format!("{}-{}", id.unwrap_or("None"), name.unwrap_or("None"));
            for name in [id, name, Some(&both)].into_iter().flatten() {
                found.whole.entry(name.to_lowercase()).or_default().insert(key.into());
            }
            let Some(id) =
                id.filter(|id| id.chars().any(|one| digit(one).is_some()) && id.chars().any(|one| one.is_ascii_alphabetic()))
            else {
                continue;
            };
            let id = id.to_lowercase();
            if !found.ids.contains_key(&id) {
                let shape = shape(&id);
                match counts.iter_mut().find(|(known, _)| *known == shape) {
                    Some((_, count)) => *count += 1,
                    None => counts.push((shape, 1)),
                }
            }
            found.ids.entry(id).or_default().insert(key.into());
        }
        counts.sort_by_key(|(_, count)| std::cmp::Reverse(*count));
        found.shapes = counts.into_iter().take(SHAPES).map(|(shape, _)| shape).collect();
        found
    }

    /// The keys of the features that a text names, in order.
    pub fn text(&self, text: &str) -> BTreeSet<String> {
        let mut found = BTreeSet::new();
        if self.shapes.is_empty() {
            return found;
        }
        let (text, mut place) = (text.to_lowercase(), 0);
        let said = text.as_bytes();
        while place < said.len() {
            let begins = place == 0 || !joins(said.get(place - 1));
            let end = self.shapes.iter().filter(|_| begins).find_map(|shape| end_of(shape, said, place));
            if let Some(end) = end {
                let keys = text.get(place..end).and_then(|name| self.ids.get(name));
                found.extend(keys.into_iter().flatten().cloned());
                place = end;
            } else {
                place += 1;
            }
        }
        found
    }

    /// `feat/<name>`, `<id>`, `x/<id>-<anything>`.
    pub fn branch(&self, name: Option<&str>) -> BTreeSet<String> {
        let name = name.unwrap_or_default().to_lowercase();
        let last = name.rsplit('/').next().unwrap_or(&name);
        self.whole.get(last).or_else(|| self.whole.get(&name)).cloned().unwrap_or_else(|| self.text(&name))
    }

    /// The feature that a branch is of, when it names exactly one.
    pub fn owner(&self, branch: &str) -> Option<String> {
        let found = self.branch(Some(branch));
        if found.len() == 1 { found.into_iter().next() } else { None }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_text_names_a_feature_by_its_identifier_and_a_branch_also_by_its_name() {
        let items = [("F-1", Some("F-1"), Some("login")), ("F-12", Some("F-12"), Some("api")), ("7", Some("7"), None)];
        let names = Names::new(items.into_iter());
        let text = |said: &str| names.text(said).into_iter().collect::<Vec<_>>();
        assert_eq!(text("f-12: and (F-1) but not xF-1, F-1x nor F-123"), ["F-1", "F-12"]);
        assert!(text("7 login").is_empty());
        assert_eq!(names.owner("feat/Login").as_deref(), Some("F-1"));
        assert_eq!(names.owner("x/F-12-anything").as_deref(), Some("F-12"));
        assert_eq!(names.owner("feat/7").as_deref(), Some("7"));
        assert_eq!(names.owner("F-1-and-F-12"), None);
    }
}
