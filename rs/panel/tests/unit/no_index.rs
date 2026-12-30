#[test]
fn show_bytes_and_controls() {
    assert_eq!(super::escaped(b"\xff\xe2\x80\xae\r\n"), "\\xff<U+202E>␍\n");
}
