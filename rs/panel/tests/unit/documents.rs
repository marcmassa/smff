use super::*;

#[test]
fn a_header_is_only_one_with_a_field_that_is_known() {
    let (fields, from) = head(b"---\ntitle: A: b \nby:\nother: x\ntitle: c\n---\ntext");
    assert_eq!((fields[0].as_deref(), fields[1].as_deref(), from), (Some("A: b"), None, 43));
    assert_eq!(head(b"---\nother: x\n---\ntext").1, 0);
    assert_eq!((head(b"---\n---\ntext").1, head(b"a\n---\n").1, head(b"").1), (0, 0, 0));
}

#[test]
fn a_name_says_when_and_what() {
    assert_eq!(named("1766318400123-a-title.md"), Some((1_766_318_400, "a-title")));
    for name in ["176631840012-a.md", "1766318400123-A.md", "1766318400123-.md", "1766318400123-a.txt", "1766318400123.md"] {
        assert_eq!(named(name), None, "{name}");
    }
    assert_eq!(shown(b"a\tb\r\n\tc\rd"), "a   b\n    c\nd");
}
