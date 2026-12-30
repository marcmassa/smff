use super::{header, is_blank};

#[test]
fn r3_what_nobody_wrote_in_a_steering_file() {
    for line in ["- {Rule}", "  1. {two words}  ", "-{x}"] {
        assert!(is_blank(line), "{line}");
    }
    for line in ["- {}", "- {a} and {b}", "- text {a}", ". {a}", "{a}", "- {a{b}}"] {
        assert!(!is_blank(line), "{line}");
    }
    assert_eq!(header("text"), ["missing YAML frontmatter (---)"]);
    assert_eq!(header("---\nname: a\n---\n"), ["frontmatter missing 'description'"]);
    assert!(header("---\nname: a\ndescription: b\n---\n").is_empty());
}
