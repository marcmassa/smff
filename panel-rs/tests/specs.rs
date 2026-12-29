use std::collections::hash_map::DefaultHasher;
use std::fs;
use std::hash::Hasher;

#[test]
fn design_changes_the_worktree_stamp() {
    let dir = std::env::temp_dir().join(format!("panel-stamp-{}", std::process::id()));
    let spec = dir.join(".kiro/specs/one");
    fs::create_dir_all(&spec).unwrap();
    let folder = smff_panel::files::real(dir.to_str().unwrap());
    let stamp = || {
        let mut hash = DefaultHasher::new();
        smff_panel::features::add_marks(&folder, std::slice::from_ref(&folder), &mut hash);
        hash.finish()
    };
    fs::write(spec.join("design.md"), "old").unwrap();
    let old = stamp();
    fs::write(spec.join("design.md"), "changed").unwrap();
    let changed = stamp();
    fs::remove_dir_all(dir).unwrap();
    assert_ne!(old, changed);
}
