use super::*;

#[test]
fn r4_the_words_of_the_checks_are_files_or_folders_and_never_all() {
    let first =
        First::new(&base::json::parse(r#"{"quality_checks": [{"command": [".", "", "./", "./Tools/", 3]}, {}, 1]}"#).unwrap());
    let why = |name: &str| first.why(&Name::new(name).unwrap());
    assert_eq!(why("tools/x").as_deref(), Some("decides what is checked"));
    assert_eq!((why("a.txt"), why("tools2"), why("id_generator.py")), (None, None, None));
    assert_eq!(why("CHECK.SH").as_deref(), Some("decides what is checked"));
}
