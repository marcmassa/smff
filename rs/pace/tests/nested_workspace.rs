use base::json::parse;
use checks::Selected;
use pace::affected::select;
use std::fs;

#[test]
fn clippy_uses_the_manifest_of_the_nested_workspace() {
    let root = std::env::temp_dir().join(format!("smff-lint-{}", std::process::id()));
    fs::create_dir(&root).unwrap();
    let workspace = root.join("my code");
    for package in ["first", "second"] {
        let dir = workspace.join(package);
        fs::create_dir_all(dir.join("src")).unwrap();
        fs::write(dir.join("Cargo.toml"), format!("[package]\nname='{package}'\nversion='0.1.0'\nedition='2024'\n")).unwrap();
        fs::write(dir.join("src/lib.rs"), "").unwrap();
    }
    fs::write(workspace.join("Cargo.toml"), "[workspace]\nmembers=['first','second']\nresolver='3'\n").unwrap();
    let changed = ["my code/second/src/lib.rs".into()];
    let frozen =
        parse(r#"{"command":["cargo","clippy","--frozen","--manifest-path","my code/Cargo.toml","{owners:cargo}"]}"#).unwrap();
    assert!(matches!(select(&root, &frozen, Some(&changed)), Ok(Selected::Whole { .. })));
    assert!(kernel::look::entry(&workspace.join("Cargo.lock")).unwrap().is_none());
    let results = [
        r#"{"command":["cargo","clippy","--manifest-path","my code/Cargo.toml","{owners:cargo}"]}"#,
        r#"{"command":["cargo","clippy","--manifest-path=my code/Cargo.toml","{owners:cargo}"]}"#,
    ]
    .map(|json| select(&root, &parse(json).unwrap(), Some(&changed)));
    fs::remove_dir_all(&root).unwrap();
    for result in results {
        let Selected::Packages { packages, command } = result.unwrap() else { panic!("expected a single package") };
        assert_eq!(packages, ["second"]);
        assert!(command.ends_with(&["-p".into(), "second".into()]));
    }
}
