//! What a text says, found by hand: each function has beside it the expression of the Python panel that it stands for, with
//! the letters, spaces and digits of Python. None goes back over what it has read, so no text holds it.
use crate::chars::{digit, is_space, is_word};

/// Whether a character is this small letter in either case, as Python compares them.
fn is_letter(one: char, letter: char) -> bool {
    one.to_ascii_lowercase() == letter
        || matches!((letter, one), ('s', 'ſ') | ('k', '\u{212a}') | ('i', 'İ' | 'ı'))
        || (!letter.is_ascii() && one.to_lowercase().eq([letter]))
}

/// The characters of a text, and what is at a place of them.
pub struct Said(pub Vec<char>);

impl Said {
    pub fn new(text: &str) -> Self {
        Said(text.chars().collect())
    }

    pub fn at(&self, place: usize) -> Option<char> {
        self.0.get(place).copied()
    }

    pub fn is(&self, place: usize, one: char) -> bool {
        self.at(place) == Some(one)
    }

    pub fn is_word(&self, place: usize) -> bool {
        self.at(place).is_some_and(is_word)
    }

    /// Whether a word can begin here.
    pub fn begins(&self, place: usize) -> bool {
        place == 0 || !self.is_word(place - 1)
    }

    /// The end of these small letters at a place, in either case.
    pub fn letters(&self, place: usize, letters: &str) -> Option<usize> {
        let mut end = place;
        for letter in letters.chars() {
            is_letter(self.at(end)?, letter).then_some(())?;
            end += 1;
        }
        Some(end)
    }

    /// The end of exactly this at a place.
    pub fn exactly(&self, place: usize, text: &str) -> Option<usize> {
        let mut end = place;
        for one in text.chars() {
            self.is(end, one).then_some(())?;
            end += 1;
        }
        Some(end)
    }

    pub fn skip(&self, mut place: usize, what: impl Fn(char) -> bool) -> usize {
        while self.at(place).is_some_and(&what) {
            place += 1;
        }
        place
    }

    pub fn spaces(&self, place: usize) -> usize {
        self.skip(place, is_space)
    }

    /// The end of one or more digits.
    pub fn digits(&self, place: usize) -> Option<usize> {
        Some(self.skip(place, |one| digit(one).is_some())).filter(|end| *end > place)
    }

    pub fn number(&self, from: usize, to: usize) -> u64 {
        crate::text::number(&self.part(from, to))
    }

    pub fn part(&self, from: usize, to: usize) -> String {
        self.0[from..to].iter().collect()
    }

    pub fn len(&self) -> usize {
        self.0.len()
    }

    pub fn is_empty(&self) -> bool {
        self.0.is_empty()
    }
}

/// The branch that the text of a merge names:
/// `Merge (?:remote-tracking )?branch(?:es)? '(?:origin/)?([^']+)'`, `Merge pull request #\d+ from [^/\s]+/(\S+)` or
/// `Merged in (\S+) \(pull request #\d+\)`.
pub fn merged_branch(text: &str) -> Option<&str> {
    let digits = |text: &str| text.find(|one| digit(one).is_none()).unwrap_or(text.len());
    let until_space = |text: &str| text.find(is_space).unwrap_or(text.len());
    if let Some(rest) = text.strip_prefix("Merge pull request #") {
        let from = rest.get(digits(rest)..).filter(|from| from.len() < rest.len())?.strip_prefix(" from ")?;
        let (owner, rest) = from.split_once('/')?;
        let branch = &rest[..until_space(rest)];
        return (!owner.is_empty() && !owner.contains(is_space) && !branch.is_empty()).then_some(branch);
    }
    if let Some(rest) = text.strip_prefix("Merged in ") {
        let (branch, rest) = rest.split_at(until_space(rest));
        let rest = rest.strip_prefix(" (pull request #")?;
        let end = digits(rest);
        return (!branch.is_empty() && end > 0 && rest[end..].starts_with(')')).then_some(branch);
    }
    let rest = text.strip_prefix("Merge ")?;
    let rest = rest.strip_prefix("remote-tracking ").unwrap_or(rest).strip_prefix("branch")?;
    let rest = rest.strip_prefix("es").unwrap_or(rest).strip_prefix(" '")?;
    let named = &rest[..rest.find('\'')?];
    Some(named.strip_prefix("origin/").filter(|own| !own.is_empty()).unwrap_or(named)).filter(|name| !name.is_empty())
}

/// `(hot)?fix/` at the beginning of the name of a branch.
pub fn is_fix(branch: Option<&str>) -> bool {
    let said = Said::new(branch.unwrap_or_default());
    said.letters(0, "hotfix/").or_else(|| said.letters(0, "fix/")).is_some()
}

/// `spec/`: a branch that brings the spec alone, and nothing gets to the main line with it.
pub fn is_spec(branch: Option<&str>) -> bool {
    Said::new(branch.unwrap_or_default()).letters(0, "spec/").is_some()
}

/// `\b(?:review|revisi[oó]n)`.
pub fn names_a_review(text: &str) -> bool {
    let said = Said::new(text);
    (0..said.len()).filter(|&place| said.begins(place)).any(|place| {
        said.letters(place, "review")
            .or_else(|| said.letters(place, "revision"))
            .or_else(|| said.letters(place, "revisión"))
            .is_some()
    })
}

/// The dates in a text, from the last: `(?<!\d)(20\d\d)-(\d\d)-(\d\d)(?!\d)`.
pub fn dates(text: &str) -> Vec<(i64, i64, i64)> {
    let said = Said::new(text);
    let is_digit = |place: usize| said.at(place).is_some_and(|one| digit(one).is_some());
    let (mut found, mut place) = (Vec::new(), 0);
    while place + 10 <= said.len() {
        let form = said.exactly(place, "20").is_some()
            && "dd-dd-dd".chars().enumerate().all(|(more, kind)| {
                let place = place + 2 + more;
                if kind == 'd' { is_digit(place) } else { said.is(place, kind) }
            });
        if form && !is_digit(place + 10) && !(place > 0 && is_digit(place - 1)) {
            let part = |from: usize, to: usize| said.number(place + from, place + to) as i64;
            found.push((part(0, 4), part(5, 7), part(8, 10)));
            place += 10;
        } else {
            place += 1;
        }
    }
    found.reverse();
    found
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_branch_of_a_merge_is_the_one_that_its_text_names() {
        for (said, found) in [
            ("Merge branch 'feat/x' into y", Some("feat/x")),
            ("Merge remote-tracking branch 'origin/feat/x'", Some("feat/x")),
            ("Merge branches 'a' and 'b'", Some("a")),
            ("Merge branch 'origin/'", Some("origin/")),
            ("Merge branch ''", None),
            ("Merge branch 'x", None),
            ("Merge pull request #12 from me/feat/x\n\nmore", Some("feat/x")),
            ("Merge pull request # from me/x", None),
            ("Merge pull request #1 from a b/x", None),
            ("Merged in fix/a (pull request #3)", Some("fix/a")),
            ("Merged in fix/a (pull request #)", None),
            ("merge branch 'x'", None),
        ] {
            assert_eq!(merged_branch(said), found, "{said}");
        }
    }

    #[test]
    fn kinds_and_words_are_known_in_any_case() {
        assert!(is_fix(Some("HotFix/x")) && is_fix(Some("fix/")) && !is_fix(Some("feat/fix/x")) && !is_fix(None));
        assert!(is_spec(Some("SPEC/x")) && !is_spec(Some("specs/x")));
        for (said, found) in
            [("a Review", true), ("la revisión", true), ("REVISIÓN", true), ("preview", false), ("revise", false)]
        {
            assert_eq!(names_a_review(said), found, "{said}");
        }
    }

    #[test]
    fn dates_are_found_from_the_last() {
        assert_eq!(dates("on 2025-12-21 and 2026-01-02, not 12025-12-21 nor 2025-12-211"), [(2026, 1, 2), (2025, 12, 21)]);
        assert!(dates("1999-01-01 2025-1-1").is_empty());
    }
}
