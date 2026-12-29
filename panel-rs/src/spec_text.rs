//! Keep the displayed text, hidden count and two fingerprints together.
//! A changing set of files supplies no fingerprints.
use super::{TEXTS, plain};
use crate::files::{Mark, TEXT, check_size, join, mark, prefix};
use crate::raw::approval::{spec_digest, task_digest};
use crate::text::clean_lines;
use crate::trouble::{Found, Notes, Trouble};

pub(super) struct Snapshot {
    pub texts: [Option<String>; 3],
    pub hidden: usize,
    pub pair: Option<(String, String)>,
    pub error: Option<Trouble>,
    pub directory: String,
    marks: [Mark; 3],
}

fn paths(directory: &str) -> [String; 3] {
    TEXTS.map(|name| join(directory, &format!("{name}.md")))
}

impl Snapshot {
    pub fn unchanged(&self) -> bool {
        self.marks.iter().all(Option::is_some) && paths(&self.directory).map(|p| mark(&p)) == self.marks
    }

    pub fn read(directory: &str, folders: &[String], notes: &mut Notes) -> Self {
        Self::read_with(directory, notes, |p| prefix(p, TEXT + 1, folders))
    }

    fn read_with(directory: &str, notes: &mut Notes, mut read: impl FnMut(&str) -> Found<Vec<u8>>) -> Self {
        let paths = paths(directory);
        let marks = paths.each_ref().map(|p| mark(p));
        let mut error = None;
        let bytes = paths.each_ref().map(|p| {
            let result = read(p);
            // The workflow does not impose the page's display limit.
            if let Err(e) = &result {
                error.get_or_insert_with(|| e.clone());
            }
            notes.attempt("spec", p, result.and_then(|b| check_size(b, TEXT)))
        });
        let pair = match &bytes {
            [Some(r), Some(d), Some(t)] => Some((spec_digest(r, d), task_digest(t))),
            _ => None,
        };
        let plain = bytes.map(|b| b.map(|b| plain(&b)));
        let hidden = plain[..2].iter().flatten().map(|s| hidden(s)).sum();
        let texts = plain.map(|s| s.map(|s| clean_lines(&s, usize::MAX)));
        let mut snapshot = Self { texts, hidden, pair, error, directory: directory.into(), marks };
        if !snapshot.unchanged() {
            snapshot.pair = None;
        }
        snapshot
    }
}

// The spec counts HIDDEN, MARKS and BLANK, not every non-printable
// character. In particular a lone joiner and a wide space do not count.
fn counted(c: char) -> bool {
    matches!(c, '\0'..='\u{9}' | '\u{b}'..='\u{1f}' | '\u{7f}'..='\u{9f}' | '\u{ad}' | '\u{61c}'
        | '\u{200b}' | '\u{200c}' | '\u{200e}' | '\u{200f}' | '\u{2028}'..='\u{202e}' | '\u{2060}'..='\u{206f}'
        | '\u{feff}' | '\u{e0000}'..='\u{e0fff}' | '\u{34f}' | '\u{17b4}'..='\u{17b5}' | '\u{180b}'..='\u{180f}'
        | '\u{fe00}'..='\u{fe0f}' | '\u{fff9}'..='\u{fffb}' | '\u{1bca0}'..='\u{1bca3}' | '\u{1d173}'..='\u{1d17a}'
        | '\u{115f}' | '\u{1160}' | '\u{2800}' | '\u{3164}' | '\u{ffa0}' | '\u{1d159}')
}

fn emoji(c: char) -> bool {
    matches!(c, '©' | '®' | '‼' | '⁉' | '™' | 'ℹ' | '\u{2190}'..='\u{21ff}' | '\u{2300}'..='\u{23ff}'
        | 'Ⓜ' | '\u{25a0}'..='\u{27bf}' | '\u{2900}'..='\u{297f}' | '\u{2b00}'..='\u{2bff}'
        | '〰' | '〽' | '㊗' | '㊙' | '\u{1f000}'..='\u{1faff}')
}

// Skip exactly the sequences that panel_files.SEEN admits. Tag letters
// may be hidden in arbitrary strings starting with the black flag.
fn hidden(mut text: &str) -> usize {
    let mut total = 0;
    while let Some(c) = text.chars().next() {
        text = &text[c.len_utf8()..];
        if c == '🏴'
            && ["gbeng", "gbsct", "gbwls"].iter().any(|name| {
                let tags = name.bytes().chain([0x7f]).map(|b| 0xe0000 + u32::from(b));
                text.chars().take(6).map(u32::from).eq(tags)
            })
        {
            text = &text[24..];
        } else if emoji(c) {
            loop {
                text = text.strip_prefix('\u{fe0f}').unwrap_or(text);
                let Some(next) = text.strip_prefix('\u{200d}').and_then(|s| s.strip_prefix(emoji)) else { break };
                text = next;
            }
        } else if matches!(c, '0'..='9' | '#' | '*') {
            text = text.strip_prefix("\u{fe0f}\u{20e3}").unwrap_or(text);
        } else {
            total += usize::from(counted(c));
        }
    }
    total
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn a_text_replaced_while_reading_the_others_invalidates_both_digests() {
        use std::fs;
        let dir = std::env::temp_dir().join(crate::secret::token(18).unwrap());
        fs::create_dir(&dir).unwrap();
        let folder = dir.to_str().unwrap();
        for file in paths(folder) {
            fs::write(file, "first").unwrap();
        }
        let mut notes = Notes::default();
        let snapshot = Snapshot::read_with(folder, &mut notes, |file| {
            let bytes = fs::read(file)?;
            if file.ends_with("/tasks.md") {
                fs::write(dir.join("requirements.md"), "changed")?;
            }
            Ok(bytes)
        });
        fs::remove_dir_all(dir).unwrap();
        assert!(notes.problems.is_empty());
        assert_eq!(snapshot.texts, TEXTS.map(|_| Some("first".into())));
        assert_eq!(snapshot.pair, None);
    }

    #[test]
    fn only_marks_outside_emoji_count() {
        assert_eq!(hidden("👩‍💻 1️⃣ ☀️\u{200d}\u{3000}\u{202f}\n"), 0);
        assert_eq!(hidden("☀️️\u{ad}\u{2800}\u{034f}\u{200b}\0"), 6);
    }
}
