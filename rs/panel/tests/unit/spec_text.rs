use super::*;
#[test]
fn a_text_replaced_while_reading_the_others_invalidates_both_digests() {
    use std::fs;
    let dir = std::env::temp_dir().join(crate::secret::token(18).unwrap());
    fs::create_dir(&dir).unwrap();
    let folder = dir.to_str().unwrap();
    for file in paths(folder) {
        fs::write(file, "first").unwrap();
    }
    let mut notes = Notes::default();
    let snapshot = Snapshot::read_with(folder, &mut notes, |file| {
        let bytes = fs::read(file)?;
        if file.ends_with("/tasks.md") {
            fs::write(dir.join("requirements.md"), "changed")?;
        }
        Ok(bytes)
    });
    fs::remove_dir_all(dir).unwrap();
    assert!(notes.problems.is_empty());
    assert_eq!(snapshot.texts, TEXTS.map(|_| Some("first".into())));
    assert_eq!(snapshot.pair, None);
}

#[test]
fn only_marks_outside_emoji_count() {
    assert_eq!(hidden("👩‍💻 1️⃣ ☀️\u{200d}\u{3000}\u{202f}\n"), 0);
    assert_eq!(hidden("☀️️\u{ad}\u{2800}\u{034f}\u{200b}\0"), 6);
}
