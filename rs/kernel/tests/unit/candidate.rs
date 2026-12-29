use super::*;

#[test]
fn r3_only_state_names_are_exempt() {
    assert!(only_state_paths(["progress/", "progress/work/x", "feature_list.json"]));
    for name in ["progress", "progression/x", "progress\n/file", "feature_list.json/child", "feature_list.json\u{200b}"] {
        assert!(!only_state_paths([name]));
    }
}

#[test]
fn r3_object_id_dollar_accepts_one_terminal_lf_only_for_the_match() {
    let check = |text| require_commit(Path::new("/"), &Value::Text(text), "head").unwrap_err().to_string();
    let id = "a".repeat(40);
    assert_eq!(check(format!("{id}\n")), "workflow revision checks require a Git repository");
    assert_eq!(check(format!("{id}\n\n")), "head must be a full Git object id");
}
