use super::*;

#[test]
fn r4_hash_only_once_per_mark_and_never_accept_a_replacement_during_read() {
    use std::fs;
    let root = crate::test_folder("read");
    let inputs = Inputs::new(&root);
    let name = Path::new("one");
    let file = root.join(name);
    fs::write(&file, "old").unwrap();
    let before = inspect(&file, name).unwrap().unwrap();
    let read = inputs.read_file(&file, name, &before, |input, n| {
        let hash = crate::stream::digest(input, n)?;
        fs::write(root.join("next"), "new")?;
        fs::rename(root.join("next"), &file)?;
        Ok(hash)
    });
    assert!(read.unwrap_err().said().contains("one changed"));
    assert!(!inputs.hashes.lock().unwrap().contains_key(&stamp(&before)));
    let now = inspect(&file, name).unwrap().unwrap();
    assert_eq!(inputs.content("one").unwrap(), sha256(b"new"));
    assert_eq!(inputs.read_file(&file, name, &now, |_, _| panic!("second read")).unwrap(), sha256(b"new"));
    fs::write(&file, "changed").unwrap();
    assert_eq!(inputs.content("one").unwrap(), sha256(b"changed"));
    fs::remove_dir_all(root).unwrap();
}

#[test]
fn r8_what_was_just_written_is_read_again() {
    let root = crate::test_folder("young");
    std::fs::write(root.join("one"), "old").unwrap();
    let read = |began| {
        let inputs = Inputs::new(&root);
        inputs.content("one").unwrap();
        inputs.hashes(began).len()
    };
    let now = SystemTime::now();
    assert_eq!((read(now), read(now + Duration::from_secs(9))), (0, 1));
    std::fs::remove_dir_all(root).unwrap();
}
