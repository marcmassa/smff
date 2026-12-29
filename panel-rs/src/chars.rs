//! What kind a character is, as Python's `str` and `re` say it: the standard library of Rust counts marks as
//! letters and gives no value to digits of other alphabets. Decimal zeros use Unicode 15.1.

#[path = "chars_marks.rs"]
mod marks;
#[path = "chars_printable.rs"]
mod printable;
use marks::MARKS;
use printable::PRINTABLE;

/// The zero of each alphabet; its other nine digits follow it.
#[rustfmt::skip]
const ZEROS: &[u32] = &[
    0x30, 0x660, 0x6f0, 0x7c0, 0x966, 0x9e6, 0xa66, 0xae6, 0xb66, 0xbe6, 0xc66, 0xce6, 0xd66, 0xde6,
    0xe50, 0xed0, 0xf20, 0x1040, 0x1090, 0x17e0, 0x1810, 0x1946, 0x19d0, 0x1a80, 0x1a90, 0x1b50,
    0x1bb0, 0x1c40, 0x1c50, 0xa620, 0xa8d0, 0xa900, 0xa9d0, 0xa9f0, 0xaa50, 0xabf0, 0xff10, 0x104a0,
    0x10d30, 0x11066, 0x110f0, 0x11136, 0x111d0, 0x112f0, 0x11450, 0x114d0, 0x11650, 0x116c0,
    0x11730, 0x118e0, 0x11950, 0x11c50, 0x11d50, 0x11da0, 0x11f50, 0x16a60, 0x16ac0, 0x16b50,
    0x1d7ce, 0x1d7d8, 0x1d7e2, 0x1d7ec, 0x1d7f6, 0x1e140, 0x1e2f0, 0x1e4f0, 0x1e950, 0x1fbf0,
];
/// Letters in a circle or a square, which are symbols.
const SIGNS: [(u32, u32); 4] = [(0x24b6, 0x24e9), (0x1f130, 0x1f149), (0x1f150, 0x1f169), (0x1f170, 0x1f189)];

fn among(ranges: &[(u32, u32)], one: u32) -> bool {
    let place = ranges.partition_point(|&(_, last)| last < one);
    ranges.get(place).is_some_and(|&(first, _)| first <= one)
}

/// `str.isspace`, which `\s` of a text is too.
pub fn is_space(one: char) -> bool {
    one.is_whitespace() || ('\u{1c}'..='\u{1f}').contains(&one)
}

/// `\w` of a text.
pub fn is_word(one: char) -> bool {
    if one.is_ascii() {
        return one.is_ascii_alphanumeric() || one == '_';
    }
    one.is_alphanumeric() && !among(MARKS, one as u32) && !among(&SIGNS, one as u32)
}

/// `str.isprintable` of one character.
pub fn is_printable(one: char) -> bool {
    if one.is_ascii() {
        return (' '..='~').contains(&one);
    }
    among(PRINTABLE, one as u32)
}

pub fn is_mark(one: char) -> bool {
    among(MARKS, one as u32)
}

/// The value of a decimal digit of any alphabet, as `int` takes it.
pub fn digit(one: char) -> Option<u32> {
    if one.is_ascii() {
        return one.to_digit(10);
    }
    let place = ZEROS.partition_point(|&zero| zero <= one as u32);
    let value = one as u32 - ZEROS[place - 1];
    (value < 10).then_some(value)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn kinds_are_those_of_python() {
        assert!(is_space('\u{1c}') && is_space('\u{a0}') && !is_space('\u{200b}'));
        assert!(is_word('ñ') && is_word('_') && is_word('²') && !is_word('\u{301}') && !is_word('Ⓐ'));
        assert!(is_printable('ñ') && is_printable('\u{301}') && is_printable('\'') && is_printable('"'));
        assert!(!is_printable('\u{200b}') && !is_printable('\u{e000}') && !is_printable('\u{a0}'));
        assert_eq!((digit('٣'), digit('7'), digit('²'), digit('a')), (Some(3), Some(7), None, None));
    }
}
