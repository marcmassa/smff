use super::*;

#[test]
fn a_secret_is_long_and_never_the_same() {
    let (one, other) = (token(32).unwrap(), token(32).unwrap());
    assert_eq!((one.len(), token(6).unwrap().len()), (43, 8));
    assert!(one != other && one.bytes().all(|byte| LETTERS.contains(&byte)));
    assert!(is_same(b"ab", b"ab") && !is_same(b"ab", b"ac") && !is_same(b"ab", b"a") && is_same(b"", b""));
}
