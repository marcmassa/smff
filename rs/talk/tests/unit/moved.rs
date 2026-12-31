use super::*;
use std::fs;

struct Folder(PathBuf);

impl Drop for Folder {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn list(root: &Path, features: &[&str]) {
    fs::write(root.join("feature_list.json"), format!(r#"{{"features": [{}]}}"#, features.join(", "))).unwrap();
}

#[test]
fn r6_a_state_an_approval_and_what_cannot_be_known_are_said() {
    let at = Folder(std::env::temp_dir().canonicalize().unwrap().join(format!("held-moved-{}", std::process::id())));
    fs::create_dir_all(at.0.join(".git")).unwrap();
    let one = |id: &str, status: &str, by: &str| format!(r#"{{"id": "{id}", "name": "{id}", "status": "{status}"{by}}}"#);
    let (first, second) = (r#", "spec_approval": {"reviewer": "Ana"}"#, r#", "spec_approval": {"reviewer": "Eva"}"#);
    let same = one("F-0", "done", first);
    list(&at.0, &[&same, &one("F-1", "spec_ready", ""), &one("F-2", "in_progress", first), &one("F-3", "in_progress", first)]);
    let then = Moment::now(&at.0).unwrap();
    assert_eq!(Moment::now(&at.0).unwrap().since(&then), (vec![], vec![]));

    list(&at.0, &[&same, &one("F-1", "in_progress", first), &one("F-2", "in_progress", second), &one("F-3", "done", first)]);
    let (moved, unknown) = Moment::now(&at.0).unwrap().since(&then);
    let said: Vec<_> = moved.iter().map(|one| (one.id.as_str(), one.from.as_deref(), one.to.as_deref(), one.approved)).collect();
    let (begun, done) = (Some("in_progress"), Some("done"));
    assert_eq!(said, [("F-1", Some("spec_ready"), begun, true), ("F-2", begun, begun, true), ("F-3", begun, done, false)]);
    assert!(unknown.is_empty());

    // The approval can be in the record of the work alone.
    fs::create_dir_all(at.0.join("progress/work")).unwrap();
    let then = Moment::now(&at.0).unwrap();
    fs::write(at.0.join("progress/work/F-3.json"), r#"{"approval": {"reviewer": "Eva"}}"#).unwrap();
    let (moved, _) = Moment::now(&at.0).unwrap().since(&then);
    assert_eq!(moved.iter().map(|one| (one.id.as_str(), one.approved)).collect::<Vec<_>>(), [("F-3", true)]);

    for hide in ["progress/work/F-3.json", "feature_list.json"] {
        fs::write(at.0.join(hide), "{").unwrap();
        let (moved, unknown) = Moment::now(&at.0).unwrap().since(&then);
        assert!(moved.is_empty() && unknown.len() == 1, "{hide}");
    }
    fs::remove_file(at.0.join("feature_list.json")).unwrap();
    assert_eq!(Moment::now(&at.0).unwrap().since(&then).1.len(), 1);
}
