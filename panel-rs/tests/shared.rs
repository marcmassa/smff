//! Compile the reusable files as their own crate, with no panel modules available.
#[path = "../src/chars.rs"]
pub mod chars;
#[path = "../src/digest.rs"]
pub mod digest;
#[path = "../src/error.rs"]
pub mod error;
#[path = "../src/files.rs"]
pub mod files;
#[path = "../src/git.rs"]
pub mod git;
#[path = "../src/json.rs"]
pub mod json;
#[path = "../src/order_guard.rs"]
pub mod order_guard;
#[path = "../src/process.rs"]
pub mod process;
#[path = "../src/text.rs"]
pub mod text;

#[test]
fn reject_ambiguous_relative_paths() {
    assert!(files::plain_path("a/file"));
    for name in ["", "/x", "./x", "a//b", "../x", "a\\b", "a\0b"] {
        assert!(!files::plain_path(name));
        assert!(files::blocked(".", name));
    }
}
