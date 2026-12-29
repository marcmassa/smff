use super::*;

#[test]
fn the_folders_above_a_name() {
    assert_eq!(above("a/b/c").collect::<Vec<_>>(), ["a/b", "a"]);
}
