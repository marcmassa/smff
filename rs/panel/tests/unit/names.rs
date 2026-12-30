use super::*;

#[test]
fn a_text_names_a_feature_by_its_identifier_and_a_branch_also_by_its_name() {
    let items = [("F-1", Some("F-1"), Some("login")), ("F-12", Some("F-12"), Some("api")), ("7", Some("7"), None)];
    let names = Names::new(items.into_iter());
    let text = |said: &str| names.text(said).into_iter().collect::<Vec<_>>();
    assert_eq!(text("f-12: and (F-1) but not xF-1, F-1x nor F-123"), ["F-1", "F-12"]);
    assert!(text("7 login").is_empty());
    assert_eq!(names.owner("feat/Login").as_deref(), Some("F-1"));
    assert_eq!(names.owner("x/F-12-anything").as_deref(), Some("F-12"));
    assert_eq!(names.owner("feat/7").as_deref(), Some("7"));
    assert_eq!(names.owner("F-1-and-F-12"), None);
}
