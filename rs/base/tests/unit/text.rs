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
