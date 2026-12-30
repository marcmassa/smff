use super::*;

#[test]
fn c4_a_name_is_plain_only_if_no_disk_makes_it_one_that_is_obeyed() {
    for name in ["notes.md", "docs/a.PNG", "docs/hooks/a.md", "docs/my-claude.md", "a b/ñ.txt", "claude.txt"] {
        assert!(plain(name), "{name}");
    }
    for name in [
        "a.py",
        "CLAUDE.md",
        "docs/Agents.md",
        "agent\u{17f}-x.md",
        "AGE\u{200c}NTS.md",
        "claud\u{e9}.md",
        "gemini.md",
        "hooks/a.md",
        "HOO\u{212a}S/a.md",
        ".x/a.md",
        "\u{200b}.x/a.md",
        "docs/a.docm",
        "md",
        "a.pageś",
    ] {
        assert!(!plain(name), "{name}");
    }
}

#[test]
fn c4_a_setting_is_shown_without_its_password() {
    assert_eq!(open("https://me:se@cret@host/x https://b@c"), "https://[redacted]@host/x https://[redacted]@c");
    assert_eq!(open("!sh -c 'a@b'"), "!sh -c 'a@b'");
    assert!(open(&"x".repeat(600)).ends_with("x [...]"));
}
