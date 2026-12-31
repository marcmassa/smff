use super::*;
use base::json::parse;

fn read(said: &str) -> Value {
    parse(said).unwrap()
}

fn two() -> Catalogue {
    let module = |name: &str, paths: &[&str], needs: &[&str]| Module {
        name: name.into(),
        paths: paths.iter().map(|path| path.to_string()).collect(),
        needs: needs.iter().map(|need| need.to_string()).collect(),
        ..Module::default()
    };
    Catalogue { modules: vec![module("a", &["a.py", "docs/a/"], &[]), module("b", &["b.py"], &["a"])], on_by_default: None }
}

#[test]
fn a_list_has_different_modules_with_those_that_they_need() {
    for (names, problem) in [
        (r#""a""#, "is not a list"),
        (r#"["a", "c", 1]"#, "names no module with 'c', 1"),
        (r#"["a", "a"]"#, "repeats a module"),
        (r#"["b"]"#, "has 'b' without 'a', which it needs"),
    ] {
        let why = valid(&read(names), &two(), "the list").unwrap_err();
        assert_eq!(why.said(), format!("the list {problem}; valid modules: a, b"));
    }
    assert_eq!(valid(&read(r#"["b", "a"]"#), &two(), ""), Ok(vec!["b".to_string(), "a".to_string()]));
}

#[test]
fn a_path_has_its_module_however_it_is_written() {
    for (path, module) in [
        ("a.py", Some("a")),
        ("./x/../a.py", Some("a")),
        ("docs//a/x", Some("a")),
        ("docs/a/", Some("a")),
        ("docs/a", None),
        ("docs/a/../b", None),
        ("/a.py", None),
        ("../b.py", None),
    ] {
        assert_eq!(owner(path, &two()), module, "{path}");
    }
}

#[test]
fn a_setting_is_on_as_the_code_that_reads_it_decides() {
    for (manifest, on) in [
        (r#"{"a": {"b": {"c": null}}}"#, false),
        (r#"{"a": {"b": {"c": {}}}}"#, true),
        (r#"{"a": {"b": []}}"#, false),
        (r#"{"a": {}}"#, true),
        (r#"{"a": "yes"}"#, true),
        ("{}", false),
    ] {
        assert_eq!(is_on(&read(manifest), "a.b", true), on, "{manifest}");
    }
    assert!(!is_on(&read(r#"{"a": {}}"#), "a.b", false));
}

#[test]
fn configured_modules_report_partial_files_and_recheck_each_call() {
    let root = std::env::temp_dir().join(format!("kernel-configured-{}", std::process::id()));
    fs::create_dir(&root).unwrap();
    assert_eq!(selection(&root, &root), Ok(None));
    fs::create_dir_all(root.join(CATALOGUE).parent().unwrap()).unwrap();
    let catalogue = r#"{"format_version":1,"on_by_default":["check"],"modules":{"a":{
        "purpose":"test","paths":["a","b","docs/"],"commands":[],"settings":["check"]
    }}}"#;
    fs::write(root.join(CATALOGUE), catalogue).unwrap();
    fs::write(root.join(MANIFEST), r#"{"modules":["team","a"]}"#).unwrap();
    fs::create_dir(root.join("docs")).unwrap();
    fs::write(root.join("docs/local"), "").unwrap();
    assert_eq!(lacks(&root, "a").unwrap(), "");
    fs::write(root.join("a"), "").unwrap();
    assert_eq!(lacks(&root, "a").unwrap(), "; missing files: b");
    let error = require_configured(&root).unwrap_err();
    assert_eq!(error, gate(&root, "a", "check").unwrap_err());
    assert!(error.said().ends_with("; missing files: b"));
    fs::write(root.join("b"), "").unwrap();
    require_configured(&root).unwrap();
    fs::write(root.join(MANIFEST), r#"{"modules":["unknown"]}"#).unwrap();
    assert_eq!(require_configured(&root).unwrap_err(), selection(&root, &root).unwrap_err());
    fs::remove_dir_all(&root).unwrap();
}

#[test]
fn a_catalogue_that_is_too_deep_is_an_error() {
    let root = std::env::temp_dir().join(format!("kernel-optional-{}", std::process::id()));
    let place = root.join(CATALOGUE);
    std::fs::create_dir_all(place.parent().unwrap()).unwrap();
    std::fs::write(place, "[".repeat(1001) + &"]".repeat(1001)).unwrap();
    let said = catalogue(&root);
    std::fs::remove_dir_all(&root).unwrap();
    assert_eq!(said.unwrap_err().said(), ".agents/schemas/modules.json is nested too deep");
}
