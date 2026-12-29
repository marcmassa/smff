//! Python-compatible text and system names.
//! A Rust string cannot contain a lone UTF-16 surrogate. Internally a prefix
//! followed by a private character encodes it. A literal prefix is doubled.
use std::borrow::Cow;
use std::ffi::{OsStr, OsString};
use std::path::PathBuf;

use crate::chars::{digit, is_mark, is_printable, is_space};

pub(crate) const PREFIX: char = '\u{10f7ff}';
const HALVES: u32 = 0x10f800;

pub(crate) fn push_code(out: &mut String, code: u32) -> Option<()> {
    if (0xd800..=0xdfff).contains(&code) {
        out.push(PREFIX);
        out.push(char::from_u32(HALVES + (code - 0xd800))?);
    } else {
        let c = char::from_u32(code)?;
        if c == PREFIX {
            out.push(PREFIX);
        }
        out.push(c);
    }
    Some(())
}

pub(crate) fn literal(out: &mut String, text: &str) {
    for (i, part) in text.split(PREFIX).enumerate() {
        if i != 0 {
            out.extend([PREFIX, PREFIX]);
        }
        out.push_str(part);
    }
}

/// A character, its Python code point and the length of its internal spelling.
fn first_unit(text: &str) -> Option<(char, u32, usize)> {
    let mut chars = text.chars();
    let c = chars.next()?;
    if c == PREFIX
        && let Some(next) = chars.next()
        && next >= PREFIX
    {
        let code = if next == PREFIX { PREFIX as u32 } else { next as u32 - HALVES + 0xd800 };
        return Some((PREFIX, code, 8));
    }
    Some((c, c as u32, c.len_utf8()))
}

pub(crate) fn units(mut text: &str) -> impl Iterator<Item = (char, u32)> {
    std::iter::from_fn(move || {
        let (c, code, n) = first_unit(text)?;
        text = &text[n..];
        Some((c, code))
    })
}

/// Restore a Unicode string, rejecting unpaired surrogates.
pub fn utf8(text: &str) -> Option<Cow<'_, str>> {
    if !text.contains(PREFIX) {
        return Some(Cow::Borrowed(text));
    }
    units(text).map(|(_, code)| char::from_u32(code)).collect::<Option<String>>().map(Cow::Owned)
}

/// Text of the system, as `os.fsdecode` gives it: a byte that is no text stays as a half.
pub fn from_system(said: &[u8]) -> String {
    let mut found = String::with_capacity(said.len());
    for part in said.utf8_chunks() {
        literal(&mut found, part.valid());
        for &byte in part.invalid() {
            push_code(&mut found, 0xdc00 + u32::from(byte)).unwrap();
        }
    }
    found
}

pub fn from_os(said: &OsStr) -> String {
    #[cfg(unix)]
    return from_system(std::os::unix::ffi::OsStrExt::as_bytes(said));
    #[cfg(not(unix))]
    return said.to_string_lossy().into_owned();
}

/// The path that a text names.
pub fn path(said: &str) -> PathBuf {
    if !said.contains(PREFIX) {
        return PathBuf::from(said);
    }
    let mut bytes = Vec::with_capacity(said.len());
    for (one, code) in units(said) {
        match code {
            0xdc80..=0xdcff => bytes.push((code - 0xdc00) as u8),
            _ => bytes.extend(one.encode_utf8(&mut [0; 4]).bytes()),
        }
    }
    PathBuf::from(to_os(bytes))
}

#[cfg(unix)]
fn to_os(bytes: Vec<u8>) -> OsString {
    std::os::unix::ffi::OsStringExt::from_vec(bytes)
}

#[cfg(not(unix))]
fn to_os(bytes: Vec<u8>) -> OsString {
    String::from_utf8_lossy(&bytes).into_owned().into()
}

/// Control characters but the end of a line, marks without width or of direction, and halves of a character. The mark that joins
/// two signs in one (U+200D) stays: many signs need it.
fn is_hidden(one: char) -> bool {
    match one {
        ' '..='~' | '\n' => false,
        '\0'..='\u{9f}' | '\u{ad}' | '\u{61c}' | '\u{200b}' | '\u{200c}' | '\u{200e}' | '\u{200f}' | '\u{2028}'..='\u{202e}' => {
            true
        }
        '\u{2060}'..='\u{206f}' | '\u{feff}' | '\u{e0000}'..='\u{e007f}' => true,
        _ => false,
    }
}

fn blank(c: char) -> bool {
    matches!(c, '\u{115f}' | '\u{1160}' | '\u{2800}' | '\u{3164}' | '\u{ffa0}' | '\u{1d159}')
}

fn hidden_mark(c: char) -> bool {
    matches!(c, '\u{34f}' | '\u{17b4}'..='\u{17b5}' | '\u{180b}'..='\u{180f}' | '\u{fe00}'..='\u{fe0f}'
        | '\u{fff9}'..='\u{fffb}' | '\u{1bca0}'..='\u{1bca3}' | '\u{1d173}'..='\u{1d17a}' | '\u{e0080}'..='\u{e0fff}')
}

fn emoji(c: char) -> bool {
    matches!(c, '©' | '®' | '‼' | '⁉' | '™' | 'ℹ' | '\u{2190}'..='\u{21ff}' | '\u{2300}'..='\u{23ff}'
        | 'Ⓜ' | '\u{25a0}'..='\u{27bf}' | '\u{2900}'..='\u{297f}' | '\u{2b00}'..='\u{2bff}'
        | '〰' | '〽' | '㊗' | '㊙' | '\u{1f000}'..='\u{1faff}')
}

/// Number of bytes in a permitted sequence at the start. Only three flags can contain tag text.
fn seen(text: &str, first: char) -> usize {
    if matches!(first, '\u{a0}' | '\u{202f}') {
        return first.len_utf8();
    }
    let mut rest = &text[first.len_utf8()..];
    if matches!(first, '0'..='9' | '#' | '*') && rest.starts_with("\u{fe0f}\u{20e3}") {
        return 1 + "\u{fe0f}\u{20e3}".len();
    }
    if !emoji(first) {
        return 0;
    }
    if first == '🏴' {
        for name in ["gbeng", "gbsct", "gbwls"] {
            let tags = name.bytes().chain([0x7f]).map(|b| 0xe0000 + u32::from(b));
            if rest.chars().take(6).map(u32::from).eq(tags) {
                return 7 * 4;
            }
        }
    }
    loop {
        rest = rest.strip_prefix('\u{fe0f}').unwrap_or(rest);
        let Some(next) = rest.strip_prefix('\u{200d}').and_then(|s| s.strip_prefix(emoji)) else { break };
        rest = next;
    }
    text.len() - rest.len()
}

/// Walk the original text so that counting hidden characters requires no allocation.
fn render(mut text: &str, lines: bool, prose: bool, mut out: Option<&mut String>) -> usize {
    use std::fmt::Write;
    let mut count = 0;
    while let Some((c, code, width)) = first_unit(text) {
        let n = if prose { seen(text, c) } else { 0 };
        let (part, rest) = text.split_at(n.max(width));
        text = rest;
        if n != 0 || c == '\t' || lines && c == '\n' || is_printable(c) && !blank(c) && !hidden_mark(c) {
            if let Some(s) = &mut out {
                s.push_str(part);
            }
        } else {
            count += 1;
            if let Some(s) = &mut out {
                match c {
                    '\0'..='\u{1f}' => s.push(char::from_u32(0x2400 + c as u32).unwrap()),
                    '\u{7f}' => s.push('␡'),
                    _ => write!(s, "<U+{:04X}>", code).unwrap(),
                }
            }
        }
    }
    count
}

/// A visible name or, with lines, a multiline command output.
pub fn visible(text: &str, lines: bool) -> String {
    let mut out = String::with_capacity(text.len());
    render(text, lines, false, Some(&mut out));
    out
}

/// Prose preserves joined emoji, keycaps and nonbreaking spaces.
pub fn readable(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    render(text, true, true, Some(&mut out));
    out
}

pub fn unseen(text: &str) -> usize {
    render(text, true, true, None)
}

/// One command argument for display. If a character could hide or change the
/// next, show the original bytes. An unencodable surrogate has no system spelling.
pub fn shown(word: &str) -> Option<String> {
    use std::fmt::Write;
    if word.chars().all(|c| is_printable(c) && !is_mark(c) && !blank(c)) {
        if !word.is_empty() && word.bytes().all(|b| b.is_ascii_alphanumeric() || b"_@%+=:,./-".contains(&b)) {
            return Some(word.to_string());
        }
        return Some(format!("'{}'", word.replace('\'', "'\"'\"'")));
    }
    let mut out = String::from("$'");
    for (c, code) in units(word) {
        let mut buf = [0; 4];
        let bytes = match code {
            0xdc80..=0xdcff => {
                buf[0] = code as u8;
                &buf[..1]
            }
            0xd800..=0xdfff => return None,
            _ => c.encode_utf8(&mut buf).as_bytes(),
        };
        for &b in bytes {
            if (32..127).contains(&b) && !matches!(b, b'\'' | b'\\') {
                out.push(b as char);
            } else {
                write!(out, "\\{b:03o}").unwrap();
            }
        }
    }
    out.push('\'');
    Some(out)
}

/// The first `limit` characters.
pub fn cut(text: &str, limit: usize) -> &str {
    if text.len() <= limit {
        return text;
    }
    if text.contains(PREFIX) {
        let mut rest = text;
        for _ in 0..limit {
            let Some((_, _, n)) = first_unit(rest) else { return text };
            rest = &rest[n..];
        }
        return &text[..text.len() - rest.len()];
    }
    text.char_indices().nth(limit).map_or(text, |(place, _)| &text[..place])
}

/// Text cut, and without the characters that change how the rest is shown; its ends of line stay.
pub fn clean_lines(text: &str, limit: usize) -> String {
    let mut out = String::new();
    for (one, code) in units(cut(text, limit)) {
        if is_hidden(one) || code != one as u32 {
            out.push(' ');
        } else {
            push_code(&mut out, code).unwrap();
        }
    }
    out
}

/// The same, in one line.
pub fn clean_to(text: &str, limit: usize) -> String {
    clean_lines(text, limit).replace('\n', " ")
}

pub fn clean(text: &str) -> String {
    clean_to(text, 200)
}

/// The words of a text, with one space between them.
pub fn squeezed(text: &str) -> String {
    let mut found = String::with_capacity(text.len());
    for word in text.split(is_space).filter(|word| !word.is_empty()) {
        if !found.is_empty() {
            found.push(' ');
        }
        found.push_str(word);
    }
    found
}

pub fn strip(text: &str) -> &str {
    text.trim_matches(is_space)
}

/// A short text that was read: cleaned, with its spaces joined; None when nothing is left.
pub fn word_of(text: &str, limit: usize) -> Option<String> {
    Some(squeezed(&clean_to(text, limit))).filter(|said| !said.is_empty())
}

/// `str.splitlines`.
pub fn lines(text: &str) -> impl Iterator<Item = &str> {
    let mut rest = text;
    std::iter::from_fn(move || {
        if rest.is_empty() {
            return None;
        }
        let ends = |one| matches!(one, '\n'..='\r' | '\u{1c}'..='\u{1e}' | '\u{85}' | '\u{2028}' | '\u{2029}');
        let Some(place) = rest.find(ends) else { return Some(std::mem::take(&mut rest)) };
        let line = &rest[..place];
        let end = if rest[place..].starts_with("\r\n") { 2 } else { rest[place..].chars().next().map_or(1, char::len_utf8) };
        rest = &rest[place + end..];
        Some(line)
    })
}

/// A number with an end, from digits of any alphabet; one that is too large is the largest.
pub fn number(digits: &str) -> u64 {
    digits.chars().fold(0, |all: u64, one| all.saturating_mul(10).saturating_add(digit(one).unwrap_or(0).into()))
}

/// `repr` of a text.
pub fn quoted(text: &str) -> String {
    let mark = if text.contains('\'') && !text.contains('"') { '"' } else { '\'' };
    let mut found = String::from(mark);
    for (one, code) in units(text) {
        match one {
            '\\' => found.push_str("\\\\"),
            '\n' => found.push_str("\\n"),
            '\r' => found.push_str("\\r"),
            '\t' => found.push_str("\\t"),
            _ if one == mark => found.extend(['\\', one]),
            _ if is_printable(one) => found.push(one),
            _ if code < 0x100 => found.push_str(&format!("\\x{code:02x}")),
            _ if code < 0x10000 => found.push_str(&format!("\\u{code:04x}")),
            _ => found.push_str(&format!("\\U{code:08x}")),
        }
    }
    found.push(mark);
    found
}

/// Bytes as UTF-8, with a mark for each part that is not.
pub fn decoded(said: &[u8]) -> Cow<'_, str> {
    String::from_utf8_lossy(said)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn what_is_no_text_is_itself_again_in_a_path() {
        let name = from_system(b"a\xff\xc3\xb1");
        assert_eq!(units(&name).count(), 3);
        assert_eq!((clean(&name), clean("a\u{200d}\u{200c}")), ("a ñ".into(), "a\u{200d} ".into()));
        #[cfg(unix)]
        assert_eq!(std::os::unix::ffi::OsStrExt::as_bytes(path(&name).as_os_str()), b"a\xff\xc3\xb1");
    }

    #[test]
    fn text_is_cut_by_characters_and_cleaned() {
        assert_eq!(cut("ñandú", 2), "ña");
        assert_eq!(clean("A\u{202e}B\0C\nD"), "A B C D");
        assert_eq!(clean_lines("A\tB\nC", 9), "A B\nC");
        assert_eq!(word_of("  a \u{a0} b ", 200).as_deref(), Some("a b"));
        assert_eq!(word_of(" \u{200b} ", 200), None);
    }

    #[test]
    fn lines_end_where_python_ends_them() {
        let found: Vec<_> = lines("a\r\nb\u{85}c\n\nd\x0ce\n").collect();
        assert_eq!(found, ["a", "b", "c", "", "d", "e"]);
        assert_eq!(lines("").count(), 0);
    }

    #[test]
    fn a_text_is_quoted_as_python_does() {
        assert_eq!(quoted("it's"), "\"it's\"");
        assert_eq!(quoted("a'\"\n\u{202e}\u{1}ñ"), "'a\\'\"\\n\\u202e\\x01ñ'");
    }
}
