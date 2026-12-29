use base::files;

#[test]
fn reject_ambiguous_relative_paths() {
    assert!(files::plain_path("a/file"));
    for name in ["", "/x", "./x", "a//b", "../x", "a\\b", "a\0b"] {
        assert!(!files::plain_path(name));
        assert!(files::blocked(".", name));
    }
}
