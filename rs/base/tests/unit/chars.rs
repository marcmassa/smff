use super::*;

#[test]
fn kinds_are_those_of_python() {
    assert!(is_space('\u{1c}') && is_space('\u{a0}') && !is_space('\u{200b}'));
    assert!(is_word('ñ') && is_word('_') && is_word('²') && !is_word('\u{301}') && !is_word('Ⓐ'));
    assert!(is_printable('ñ') && is_printable('\u{301}') && is_printable('\'') && is_printable('"'));
    assert!(!is_printable('\u{200b}') && !is_printable('\u{e000}') && !is_printable('\u{a0}'));
    assert_eq!((digit('٣'), digit('7'), digit('²'), digit('a')), (Some(3), Some(7), None, None));
}
