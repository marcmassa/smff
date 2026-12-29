use super::*;

#[test]
fn r3_sections_comments_and_fences() {
    let text = "# A\n<!--\n## Ignore\n-->\n## B ##\n~~~md\n# example\n~~~~\n## C\n<!--smff:write-->\n## D";
    assert_eq!(of_document(text, true), [(10, "Write this part".into()), (11, "Write the section \"D\": it is empty".into())]);
    assert_eq!(of_document(text, false), [(10, "Write this part".into())]);
    assert_eq!(of_document("# T\n_\u{301}", true).len(), 1);
    assert!(of_document("# T\n三", true).is_empty());
}

#[test]
fn r3_long_lines_need_no_backtracking() {
    assert_eq!(marker(&format!("<!-- smff:write {}", " ".repeat(200_000))), None);
    assert!(of_document(&format!("# T\n{}word", "<!--".repeat(200_000)), true).is_empty());
    assert_eq!(of_document(&format!("# a{}b ###", " ".repeat(200_000)), true).len(), 1);
}

#[test]
fn r3_features_in_source_order() {
    let text = "{\n\"features\": [],\n\"project\": \"smff:write Name\"}";
    assert_eq!(of_features(text).unwrap(), [(2, "Add the first features of PROJECT.md".into()), (3, "Name".into())]);
    assert!(of_features("[]").is_err());
}

#[test]
fn r3_left_checks_the_path_but_filters_by_the_original_name() {
    let root = std::env::temp_dir().join(format!("pending-{}", std::process::id()));
    std::fs::create_dir(&root).unwrap();
    std::fs::write(root.join(BRIEF), "# Empty").unwrap();
    let exact = left(&root, &root, Some(BRIEF));
    let alias = left(&root, &root, Some("./PROJECT.md"));
    std::fs::remove_dir_all(root).unwrap();
    assert_eq!(exact.unwrap().len(), 1);
    assert!(alias.unwrap().is_empty());
}
