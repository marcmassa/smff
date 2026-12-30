use super::*;
use std::fs;
use std::os::unix::fs::symlink;
#[test]
fn replacement_and_redirect_are_never_the_same_read() {
    let root = std::env::temp_dir().join(crate::secret::token(18).unwrap());
    fs::create_dir_all(root.join("dir")).unwrap();
    let name = root.join("dir/file");
    let folder = root.to_str().unwrap();
    fs::write(&name, "one").unwrap();
    let first = Side::read(folder, "dir/file", HASH).unwrap().unwrap();
    fs::rename(&name, root.join("saved")).unwrap();
    fs::write(&name, "two").unwrap();
    assert!(!first.stands(folder, "dir/file").unwrap());
    fs::rename(root.join("dir"), root.join("away")).unwrap();
    symlink("away", root.join("dir")).unwrap();
    assert!(Side::read(folder, "dir/file", HASH).unwrap().is_none());
    fs::remove_dir_all(root).unwrap();
}
