use super::*;

#[test]
fn r3_the_counts_go_with_their_files_and_what_is_strange_is_said() {
    let said = b":100644 000000 1 2 D\0a\tb\0:000000 100644 3 4 A\0\xff\0-\t-\ta\tb\x005\t6\t\xff\0";
    let (found, blobs) = changed(said).unwrap();
    assert_eq!(blobs, ["1", "4"]);
    assert_eq!((found[0].kind, found[0].lines, found[1].kind, found[1].lines), ('D', None, 'A', Some((5, 6))));
    assert_eq!(found[0].name.as_str(), "a\tb");
    for cut in [&said[..26], &said[..said.len() - 7], b"5\t6\ta\0", b":100644 000000 1 2 D\0a\x001\t2\tb\0", b":1 2\0a\0"] {
        assert!(changed(cut).is_err());
    }
}

#[test]
fn r12_a_merge_takes_the_settings_and_no_driver() {
    let found =
        merging(b"merge.x.driver\nrun\0merge.default\nx\0merge.renames\0core.editor\nvi\0diff.renames\nfalse\0", Path::new("/r"));
    let found: Vec<_> = found.iter().map(|(key, value)| (key.as_str(), value.as_str())).collect();
    let all = [("merge.x.driver", NO_DRIVER), ("merge.default", "x"), ("merge.renames", "true"), ("diff.renames", "false")];
    assert_eq!(found, all);
    for (said, whole) in [("x", "/r/x"), ("/x", "/x"), ("~/x", "~/x"), ("", "")] {
        let list = format!("core.attributesfile\n{said}\0");
        assert_eq!(merging(list.as_bytes(), Path::new("/r"))[0].1, whole);
    }
}

#[test]
fn r5_a_merge_says_its_tree_and_its_conflicts_or_is_not_known() {
    let tree = "a".repeat(40);
    let said = |rest: &str| format!("{tree}\0{rest}").into_bytes();
    let two = said("100644 b 2\tx\x00100644 c 3\tx\0");
    assert_eq!(joined(false, &two).unwrap(), (tree.clone(), vec![Name::new("x").unwrap()]));
    assert_eq!(joined(true, &said("")).unwrap(), (tree.clone(), vec![]));
    for (well, said) in [(true, two), (false, said("")), (false, said("x\0")), (false, said("160000 b 2\tx\0")), (true, vec![])] {
        assert!(joined(well, &said).is_err());
    }
}
