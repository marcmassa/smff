use super::{origin, worktree};

#[test]
fn a_worktree_and_a_clone_are_known_by_their_words() {
    for (said, project) in [
        ("gitdir: /a/shop/.git/worktrees/side\n", Some("/a/shop")),
        ("gitdir: ../shop/.git/worktrees/side/", Some("/a/shop")),
        ("gitdir: /a/shop/.git/modules/x\n", None),
        ("gitdir: /a\n/.git/worktrees/side", None),
        ("gitdir: /.git/worktrees/side", None),
    ] {
        assert_eq!(worktree(said, "/a/side").as_deref(), project, "{said:?}");
    }
    let from = |said: &str| origin(&vec![("remote.origin.url".into(), "old".into()), ("remote.origin.url".into(), said.into())]);
    for said in ["https://host/shop", "https://me:x@host/shop.git", "https://host/shop/.git/"] {
        assert_eq!(from(said).as_deref(), Some("https://host/shop"), "{said}");
    }
    assert_eq!(from("file:///a/shop/.git").as_deref(), Some("/a/shop"));
    assert_eq!(from(""), None);
}
