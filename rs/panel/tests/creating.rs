use std::fs;

use panel::{raw::Raw, read::look, refs::Tree};

#[test]
fn creation_is_checked_even_when_only_worktree_changes_are_refreshed() {
    let home = std::env::temp_dir().join(format!("smff-panel-creating-{}", std::process::id()));
    let (root, log) = (home.join("shop"), home.join("log"));
    fs::create_dir_all(root.join(".agents")).unwrap();
    fs::create_dir(&log).unwrap();
    let root = root.canonicalize().unwrap();
    let mut raw = Raw::new(root.to_str().unwrap().into(), "shop".into(), 0);
    raw.log = Some(log.to_str().unwrap().into());
    raw.git = Some(true);
    let mut tree = Tree::alone(&raw.root);
    tree.uncommitted = Some(2);
    tree.edited = Some(1);
    tree.listed = true;
    raw.worktrees.push(tree);
    // No repository here: even trying to read changes would add a problem.
    let record = log.join("create.json");
    for contents in ["{}", "{broken", "null", r#"{"own":true}"#] {
        fs::write(&record, contents).unwrap();
        let fresh = look(&raw);
        assert!(fresh.problems.is_empty(), "{contents}: {:?}", fresh.problems);
        let tree = &fresh.worktrees[0];
        assert_eq!((tree.uncommitted, tree.edited, tree.listed), (None, None, false));
    }
    let mut other = Tree::alone(&raw.root);
    other.head = Some("a".repeat(40).into());
    raw.worktrees.push(other);
    assert!(look(&raw).problems.iter().any(|problem| problem.code == "changes"));
    fs::remove_dir_all(home).unwrap();
}
