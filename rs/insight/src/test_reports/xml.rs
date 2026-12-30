//! A bounded XML reader for JUnit. No DTD, external resources or user-defined entities. Only start and end tags
//! reach the counter. In particular failure messages, captured output and CDATA have no representation there.
use std::borrow::Cow;
use std::collections::HashSet;
use std::time::Instant;

use super::junit::Report;
use super::{LATE, MOST};

const BAD: &str = "not readable as JUnit";
const TAG: usize = 2_000_000;
type Read<T> = Result<T, &'static str>;

#[derive(Default)]
pub(super) struct Attributes<'a> {
    pub name: Cow<'a, str>,
    pub class: Cow<'a, str>,
    pub time: Cow<'a, str>,
    pub status: Cow<'a, str>,
}

fn space(c: char) -> bool {
    matches!(c, ' ' | '\t' | '\r' | '\n')
}

fn character(c: char) -> bool {
    space(c) || (c >= ' ' && c != '\u{fffe}' && c != '\u{ffff}')
}

fn name_start(c: char) -> bool {
    c.is_ascii_alphabetic()
        || matches!(c, '_' | ':' | '\u{c0}'..='\u{d6}' | '\u{d8}'..='\u{f6}' | '\u{f8}'..='\u{2ff}' |
        '\u{370}'..='\u{37d}' | '\u{37f}'..='\u{1fff}' | '\u{200c}'..='\u{200d}' | '\u{2070}'..='\u{218f}' |
        '\u{2c00}'..='\u{2fef}' | '\u{3001}'..='\u{d7ff}' | '\u{f900}'..='\u{fdcf}' | '\u{fdf0}'..='\u{fffd}' |
        '\u{10000}'..='\u{effff}')
}

fn name<'a>(rest: &mut &'a str) -> Read<&'a str> {
    let source = *rest;
    if !source.starts_with(name_start) {
        return Err(BAD);
    }
    *rest = source.trim_start_matches(|c| {
        name_start(c) || c.is_ascii_digit() || matches!(c, '-' | '.' | '\u{b7}' | '\u{300}'..='\u{36f}' | '\u{203f}'..='\u{2040}')
    });
    Ok(&source[..source.len() - rest.len()])
}

fn entity(word: &str) -> Read<char> {
    match word {
        "lt" => Ok('<'),
        "gt" => Ok('>'),
        "amp" => Ok('&'),
        "apos" => Ok('\''),
        "quot" => Ok('"'),
        _ => {
            let (digits, radix) = match word.strip_prefix("#x") {
                Some(hex) => (hex, 16),
                None => (word.strip_prefix('#').ok_or(BAD)?, 10),
            };
            if digits.starts_with('+') {
                return Err(BAD);
            }
            u32::from_str_radix(digits, radix).ok().and_then(char::from_u32).filter(|&c| character(c)).ok_or(BAD)
        }
    }
}

fn decode(mut source: &str, keep: bool) -> Read<Cow<'_, str>> {
    if !source.contains('&') {
        return Ok(Cow::Borrowed(source));
    }
    let mut decoded = String::new();
    while let Some((before, after)) = source.split_once('&') {
        let (word, rest) = after.split_once(';').ok_or(BAD)?;
        let c = entity(word)?;
        if keep {
            decoded.push_str(before);
            decoded.push(c);
        }
        source = rest;
    }
    if keep {
        decoded.push_str(source);
    }
    Ok(Cow::Owned(decoded))
}

fn quoted<'a>(rest: &mut &'a str) -> Read<&'a str> {
    let after = rest.trim_start_matches(space).strip_prefix('=').ok_or(BAD)?.trim_start_matches(space);
    let quote = after.chars().next().filter(|c| matches!(c, '"' | '\'')).ok_or(BAD)?;
    let (value, more) = after[1..].split_once(quote).ok_or(BAD)?;
    *rest = more;
    Ok(value)
}

// XML defaults to UTF-8. A byte-order mark also identifies UTF-16 without trusting a declaration in the document.
fn source(bytes: &[u8]) -> Read<(Cow<'_, str>, &'static str)> {
    let (body, encoding) = match bytes {
        [0xff, 0xfe, rest @ ..] => (rest, "utf-16le"),
        [0xfe, 0xff, rest @ ..] => (rest, "utf-16be"),
        _ => {
            let text = std::str::from_utf8(bytes).map_err(|_| BAD)?;
            return Ok((Cow::Borrowed(text.strip_prefix('\u{feff}').unwrap_or(text)), "utf-8"));
        }
    };
    let (pairs, tail) = body.as_chunks::<2>();
    if !tail.is_empty() {
        return Err(BAD);
    }
    let pair = if encoding == "utf-16le" { u16::from_le_bytes } else { u16::from_be_bytes };
    let text = char::decode_utf16(pairs.iter().copied().map(pair)).collect::<Result<String, _>>().map_err(|_| BAD)?;
    Ok((Cow::Owned(text), encoding))
}

fn declaration(mut rest: &str, detected: &str, source: &str) -> Read<()> {
    rest = rest.trim_start_matches(space).strip_prefix("version").ok_or(BAD)?;
    if quoted(&mut rest)? != "1.0" {
        return Err(BAD);
    }
    let mut standalone = false;
    let mut encoding = false;
    while !rest.trim_start_matches(space).is_empty() {
        if !rest.starts_with(space) || standalone {
            return Err(BAD);
        }
        rest = rest.trim_start_matches(space);
        let key = name(&mut rest)?;
        let value = quoted(&mut rest)?;
        match key {
            "encoding" if !encoding => {
                let agrees = value.eq_ignore_ascii_case(detected)
                    || if detected == "utf-8" {
                        value.eq_ignore_ascii_case("utf8") || value.eq_ignore_ascii_case("us-ascii") && source.is_ascii()
                    } else {
                        value.eq_ignore_ascii_case("utf-16")
                    };
                if !agrees {
                    return Err(BAD);
                }
                encoding = true
            }
            "standalone" if matches!(value, "yes" | "no") => standalone = true,
            _ => return Err(BAD),
        }
    }
    Ok(())
}

#[derive(Default)]
struct Names<'a>(HashSet<&'a str>);

impl<'a> Names<'a> {
    fn take(&mut self, rest: &mut &'a str) -> Read<&'a str> {
        let word = name(rest)?;
        self.0.insert(word);
        if self.0.len() > MOST { Err(BAD) } else { Ok(word) }
    }

    fn attributes(&mut self, rest: &mut &'a str) -> Read<Attributes<'a>> {
        let mut attrs = Attributes::default();
        let mut seen = HashSet::new();
        while rest.starts_with(space) {
            *rest = rest.trim_start_matches(space);
            if rest.starts_with(['/', '>']) {
                break;
            }
            let key = self.take(rest)?;
            let raw = quoted(rest)?;
            if raw.contains('<') || !seen.insert(key) {
                return Err(BAD);
            }
            match key {
                "name" => attrs.name = decode(raw, true)?,
                "classname" => attrs.class = decode(raw, true)?,
                "time" => attrs.time = decode(raw, true)?,
                "status" => attrs.status = decode(raw, true)?,
                _ => {
                    decode(raw, false)?;
                }
            }
        }
        Ok(attrs)
    }
}

/// A bad ending invalidates even the complete suites before it. The caller only merges a successful document.
pub(super) fn read(bytes: &[u8], until: Instant, report: &mut Report<'_>) -> Read<()> {
    if Instant::now() >= until {
        return Err(LATE);
    }
    let (source, encoding) = source(bytes)?;
    let source = source.as_ref();
    if !source.chars().all(character) {
        return Err(BAD);
    }
    let mut rest = source;
    let mut stack = Vec::new();
    let mut root = false;
    let mut names = Names::default();
    while !rest.is_empty() {
        if Instant::now() >= until {
            return Err(LATE);
        }
        if !rest.starts_with('<') {
            let (text, after) = rest.split_at(rest.find('<').unwrap_or(rest.len()));
            if stack.is_empty() && !text.chars().all(space) || text.contains("]]>") {
                return Err(BAD);
            }
            decode(text, false)?;
            rest = after;
            continue;
        }
        let limit = rest.floor_char_boundary(TAG.min(rest.len()));
        let mut tag = &rest[..limit];
        if let Some(comment) = tag.strip_prefix("<!--") {
            let (body, after) = comment.split_once("-->").ok_or(BAD)?;
            if body.contains("--") || body.ends_with('-') {
                return Err(BAD);
            }
            tag = after;
        } else if let Some(data) = rest.strip_prefix("<![CDATA[") {
            if stack.is_empty() {
                return Err(BAD);
            }
            rest = data.split_once("]]>").ok_or(BAD)?.1;
            continue;
        } else if let Some(pi) = tag.strip_prefix("<?") {
            let (mut text, after) = pi.split_once("?>").ok_or(BAD)?;
            let target = name(&mut text)?;
            if !text.is_empty() && !text.starts_with(space) {
                return Err(BAD);
            }
            if target.eq_ignore_ascii_case("xml") {
                if target != "xml" || rest.len() != source.len() {
                    return Err(BAD);
                }
                declaration(text, encoding, source)?;
            }
            tag = after;
        } else if let Some(end) = tag.strip_prefix("</") {
            tag = end;
            let closed = name(&mut tag)?;
            if stack.pop() != Some(closed) {
                return Err(BAD);
            }
            tag = tag.trim_start_matches(space).strip_prefix('>').ok_or(BAD)?;
            report.end(stack.len() + 1)?;
        } else {
            tag = &tag[1..];
            let element = names.take(&mut tag)?;
            if stack.len() >= 100 || stack.is_empty() && (root || !matches!(element, "testsuites" | "testsuite")) {
                return Err(BAD);
            }
            root = true;
            let attrs = names.attributes(&mut tag)?;
            let depth = stack.len() + 1;
            report.start(element, &attrs, depth);
            if let Some(after) = tag.strip_prefix("/>") {
                report.end(depth)?;
                tag = after;
            } else {
                tag = tag.strip_prefix('>').ok_or(BAD)?;
                stack.push(element);
            }
        }
        let consumed = limit - tag.len();
        if encoding != "utf-8" && consumed > TAG / 2 && rest[..consumed].encode_utf16().count() > TAG / 2 {
            return Err(BAD);
        }
        rest = &rest[consumed..];
    }
    if Instant::now() >= until {
        return Err(LATE);
    }
    if !root || !stack.is_empty() {
        return Err(BAD);
    }
    Ok(())
}
