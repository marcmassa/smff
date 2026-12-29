use super::*;
use std::fs;
use std::time::{Duration, UNIX_EPOCH};

#[test]
fn r3_versions_order_numbers_of_any_length() {
    let key = |s: &str| version_key(&Value::Text(s.into())).unwrap();
    assert_eq!(key("०.０９.3\n"), key("0.9.03"));
    assert!(key("18446744073709551616.0.0") > key("18446744073709551615.9.9"));
    assert!(key("9.0.0") < key("10.0.0"));
    assert!(version_key(&Value::Bool(true)).is_err());
}

#[test]
fn r3_paths_must_round_trip() {
    for s in ["a//b", "a/../b", "/a", "./a", ".", "a/", "a\\b"] {
        assert!(plain_path(&Value::Text(s.into())).is_err());
    }
    for s in [".env", "...", "a\u{200b}/b", "a\nb"] {
        assert_eq!(plain_path(&Value::Text(s.into())).unwrap(), s);
    }
}

fn during_read(label: &str, change: impl FnOnce(&Path) -> io::Result<()>) -> Found<Option<Vec<u8>>> {
    let root = std::env::temp_dir().join(format!("inventory-{label}-{}", std::process::id()));
    fs::create_dir(&root).unwrap();
    let name = root.join("file");
    fs::write(&name, "old").unwrap();
    File::open(&name).unwrap().set_modified(UNIX_EPOCH + Duration::from_secs(60)).unwrap();
    let check = read_with(&name, ReadAs::Owned, |handle| {
        let mut bytes = [0; 3];
        handle.read_exact(&mut bytes[..1])?;
        change(&name)?;
        handle.read_exact(&mut bytes[1..])?;
        Ok(bytes.into())
    });
    fs::remove_dir_all(&root).unwrap();
    check
}

#[test]
fn r3_replacement_during_a_read_cannot_certify_the_new_file() {
    let check = during_read("replace", |name| {
        let next = name.with_file_name("next");
        fs::write(&next, "new")?;
        File::open(&next)?.set_modified(UNIX_EPOCH + Duration::from_secs(60))?;
        fs::rename(next, name)
    });
    assert!(matches!(check, Err(Trouble::Late(_))));
}

#[test]
fn r3_same_inode_and_size_with_new_mtime() {
    for when in [Duration::from_secs(61), Duration::from_millis(60_500)] {
        let check = during_read("mtime", |file| {
            fs::write(file, "new")?;
            File::open(file)?.set_modified(UNIX_EPOCH + when)
        });
        assert!(matches!(check, Err(Trouble::Late(_))), "{when:?}");
    }
}

#[test]
fn r3_chmod_does_not_change_the_content() {
    let check = during_read("chmod", |file| fs::set_permissions(file, file.metadata()?.permissions()));
    assert_eq!(check.unwrap().unwrap(), b"old");
}

#[test]
fn r3_a_file_disappears_between_listing_and_stat() {
    let root = std::env::temp_dir().join(format!("payload-{}", std::process::id()));
    fs::create_dir(&root).unwrap();
    for name in ["temp", "keep"] {
        fs::write(root.join(name), "x").unwrap();
    }
    let parent = folder(&root, "").unwrap();
    let listing: Vec<_> = Dir::read_from(&parent).unwrap().map(Result::unwrap).collect();
    fs::remove_file(root.join("temp")).unwrap();
    let kept: Vec<_> = listing.iter().filter_map(|item| payload_entry(&parent, item.file_name())).collect();
    fs::remove_dir_all(&root).unwrap();
    assert!(listing.iter().any(|item| item.file_name().to_bytes() == b"temp"));
    assert_eq!(kept, [("keep".to_owned(), FileType::RegularFile)]);
}
