use super::*;

#[test]
fn it_reads_what_a_package_writes() {
    let said = r#"
# a comment
[package]
name = "one" # another
version.workspace = true
keywords = [
    "a", # inside
    'b',
]

[dependencies]
near = { path = "../near", features = ["x", "y"] }
"with quotes" = "1"

[target.'cfg(unix)'.dependencies]
far = { version = "1", default-features = false }

[[bin]]
name = "first"

[[bin]]
name = """
sec\
    ond"""
at = 2026-12-30T10:00:00Z
"#;
    let table = parse(said).unwrap();
    assert_eq!(table["package"].get("name").unwrap().text(), Some("one"));
    assert_eq!(table["package"].get("version").unwrap().get("workspace"), Some(&Toml::Bool(true)));
    assert_eq!(table["package"].get("keywords").unwrap().list().len(), 2);
    let near = at(&table, &["dependencies", "near"]).unwrap();
    assert_eq!(near["path"].text(), Some("../near"));
    assert!(at(&table, &["dependencies"]).unwrap().contains_key("with quotes"));
    assert!(at(&table, &["target", "cfg(unix)", "dependencies", "far"]).is_some());
    assert_eq!(table["bin"].list()[1].get("name").unwrap().text(), Some("second"));
    assert_eq!(parse(&said.replace('\n', "\r\n")).unwrap()["package"], table["package"]);
}

#[test]
fn what_is_broken_is_none() {
    for said in [
        "[package",
        "name = ",
        "name = \"one",
        "a = 1 b = 2",
        "a = 1\na = 2",
        "a = [1, 2",
        "a = {b = 1",
        "= 1",
        "a = word",
        "a = 1\n[a]",
    ] {
        assert_eq!(parse(said), None, "{said}");
    }
    assert_eq!(parse(&format!("a = {}", "[".repeat(100_000))), None);
    assert_eq!(parse(&format!("{}a = 1", "a.".repeat(100_000))), None);
}
