use super::*;

#[test]
fn a_name_cannot_leave_the_root_by_its_words() {
    for (said, found) in [("a/b", "a/b"), ("./a//b/", "a/b"), ("a/.b", "a/.b"), ("..a", "..a")] {
        assert_eq!(Name::new(said).unwrap().as_str(), found);
    }
    for said in ["", ".", "/a", "//a", "a/../b", ".."] {
        let why = Name::new(said).unwrap_err();
        assert_eq!(why.said(), format!("workflow state path must be a plain relative path: {said}"));
    }
    assert_eq!(Name::new("a/b/c").unwrap().parts().next_back(), Some("c"));
}

use base::error::Trouble;
use std::fs;
use std::os::unix::fs::{PermissionsExt, symlink};
use std::path::PathBuf;

struct Tree(PathBuf);

impl Tree {
    fn new(name: &str) -> Self {
        let path = std::env::temp_dir().join(format!("fs-{name}-{}", std::process::id()));
        fs::create_dir(&path).unwrap();
        Self(path)
    }
}

impl Drop for Tree {
    fn drop(&mut self) {
        fs::remove_dir_all(&self.0).unwrap();
    }
}

#[test]
fn r3_replace_only_an_exact_snapshot() {
    let dir = Tree::new("bytes");
    let root = &dir.0;
    let name = Name::new("p/work/x").unwrap();
    let file = root.join(name.as_str());
    assert_eq!(read(root, &name, None).unwrap(), None);
    assert!(!exists(root, &name).unwrap());
    replace_if_unchanged(root, &name, None, "a\r\n").unwrap();
    assert_eq!(file.metadata().unwrap().permissions().mode() & 0o7777, 0o644);
    fs::set_permissions(&file, fs::Permissions::from_mode(0o751)).unwrap();
    assert!(matches!(replace_if_unchanged(root, &name, Some("a\n"), ""), Err(Trouble::Late(_))));
    assert_eq!(read_text(root, &name).unwrap().unwrap(), "a\r\n");
    replace_if_unchanged(root, &name, Some("a\r\n"), "ñ").unwrap();
    assert_eq!(read(root, &name, Some(1)).unwrap_err().said(), "p/work/x is larger than 1 bytes");
    assert_eq!(read(root, &name, Some(2)).unwrap().unwrap(), "ñ".as_bytes());
    assert_eq!(file.metadata().unwrap().permissions().mode() & 0o7777, 0o751);
    assert_eq!(list(root, &Name::new("p/work").unwrap()).unwrap(), [("x".into(), Kind::File)]);
    remove_empty_parents(root, &name).unwrap();
    remove(root, &name).unwrap();
    assert!(matches!(remove(root, &name), Err(Trouble::Missing(_))));
    remove_empty_parents(root, &name).unwrap();
    assert!(!root.join("p").exists() && root.is_dir());
}

#[test]
fn r3_link_after_lookup_never_redirects() {
    let dir = Tree::new("links");
    let root = &dir.0;
    let name = Name::new("p/q/x").unwrap();
    replace(root, &name, b"old").unwrap();
    let (parent, leaf) = folder_of(root, &name, false).unwrap();
    fs::rename(root.join("p"), root.join("original")).unwrap();
    fs::create_dir_all(root.join("other/q")).unwrap();
    fs::write(root.join("other/q/x"), b"outside").unwrap();
    symlink("other", root.join("p")).unwrap();
    let why = "p must not be a symlink or non-directory";
    assert_eq!(read(root, &name, None).unwrap_err().said(), why);
    assert_eq!(replace(root, &name, b"changed").unwrap_err().said(), why);
    assert_eq!(remove(root, &name).unwrap_err().said(), why);
    assert_eq!(locked(root, &name, Duration::ZERO, || Ok(())).unwrap_err().said(), why);
    rustix::fs::unlinkat(parent, leaf, rustix::fs::AtFlags::empty()).unwrap();
    assert!(!root.join("original/q/x").exists());
    assert_eq!(fs::read(root.join("other/q/x")).unwrap(), b"outside");
}

#[test]
fn r3_lock_and_append_refuse_a_symlink_in_the_last_component() {
    let dir = Tree::new("lock-link");
    let name = Name::new("entry").unwrap();
    fs::write(dir.0.join("original"), "unchanged").unwrap();
    symlink("original", dir.0.join("entry")).unwrap();
    assert!(locked(&dir.0, &name, Duration::ZERO, || Ok(())).is_err());
    assert!(append(&dir.0, &name, "new line").is_err());
    assert_eq!(fs::read_to_string(dir.0.join("original")).unwrap(), "unchanged");
}

#[test]
fn r3_lock_is_reentrant_in_one_thread_only() {
    let dir = Tree::new("lock");
    let root = &dir.0;
    let lock = Name::new(LOCK).unwrap();
    let take = || locked(root, &lock, Duration::ZERO, || Ok(42));
    let result: Found<()> = locked(root, &lock, Duration::ZERO, || {
        assert_eq!(take()?, 42);
        let other = std::thread::scope(|s| s.spawn(take).join().unwrap());
        assert!(other.unwrap_err().said().contains("holds progress/work/.workflow.lock"));
        wrong("work failed")
    });
    assert_eq!(result.unwrap_err().said(), "work failed");
    assert_eq!(take().unwrap(), 42);
    let _ = std::panic::catch_unwind(|| locked(root, &lock, Duration::ZERO, || -> Found<()> { panic!() }));
    assert_eq!(take().unwrap(), 42);
}

#[test]
fn r3_publish_pins_the_parent_through_rename() {
    let dir = Tree::new("rename");
    let root = &dir.0;
    let name = Name::new("p/state").unwrap();
    replace(root, &name, b"old").unwrap();
    fs::create_dir(root.join("other")).unwrap();
    fs::write(root.join("other/state"), b"outside").unwrap();
    publish(root, &name, false, |file| {
        file.write_all(b"new")?;
        fs::rename(root.join("p"), root.join("moved"))?;
        symlink("other", root.join("p"))?;
        fs::remove_file(root.join("moved/state"))?;
        symlink("../other/state", root.join("moved/state"))?;
        Ok(())
    })
    .unwrap();
    assert_eq!(fs::read(root.join("other/state")).unwrap(), b"outside");
    assert_eq!(fs::read(root.join("moved/state")).unwrap(), b"new");
    assert_eq!(fs::read_dir(root.join("moved")).unwrap().count(), 1);
}

#[test]
fn r3_failed_writes_clean_only_their_own_temporary() {
    let dir = Tree::new("failed");
    let root = &dir.0;
    let name = Name::new("record.json").unwrap();
    replace(root, &name, b"old").unwrap();
    fs::write(root.join(".record.json.000000000000.tmp"), b"other").unwrap();
    let result = publish(root, &name, false, |file| {
        file.write_all(b"cut")?;
        wrong("cut")
    });
    assert_eq!(result.unwrap_err().said(), "cut");
    assert_eq!(fs::read(root.join("record.json")).unwrap(), b"old");
    assert_eq!(fs::read_dir(root).unwrap().count(), 2);
    assert_eq!(fs::read(root.join(".record.json.000000000000.tmp")).unwrap(), b"other");
}

#[test]
fn r3_release_is_immediate_even_with_a_duplicate_descriptor() {
    let dir = Tree::new("duplicate");
    let file = dir.0.join("lock");
    let handle = File::create(&file).unwrap();
    let _duplicate = handle.try_clone().unwrap();
    rustix::fs::flock(&handle, FlockOperation::NonBlockingLockExclusive).unwrap();
    drop(Guard { key: (dir.0.clone(), "lock".into()), handle: handle.into() });
    locked(&dir.0, &Name::new("lock").unwrap(), Duration::ZERO, || Ok(())).unwrap();
}

#[test]
fn r4_a_link_that_cannot_be_looked_at_is_not_a_plain_part() {
    let dir = Tree::new("closed");
    let closed = dir.0.join("closed");
    fs::create_dir(&closed).unwrap();
    symlink("/etc", closed.join("link")).unwrap();
    assert!(resolved(&closed.join("link/x")).unwrap().ends_with("etc/x"));
    fs::set_permissions(&closed, fs::Permissions::from_mode(0o0)).unwrap();
    let found = resolved(&closed.join("link/x"));
    fs::set_permissions(&closed, fs::Permissions::from_mode(0o700)).unwrap();
    assert!(found.unwrap_err().said().contains("Permission denied"));
}

#[test]
fn r4_a_read_during_a_write_is_all_of_one_or_an_error() {
    let dir = Tree::new("written");
    let (root, name) = (dir.0.clone(), Name::new("x").unwrap());
    let size = 1 << 21;
    let file = root.join("x");
    fs::write(&file, vec![b'0'; size]).unwrap();
    let going = std::sync::atomic::AtomicBool::new(true);
    let (mut whole, mut late) = (0, 0);
    std::thread::scope(|scope| {
        scope.spawn(|| {
            for letter in (b'a'..=b'z').cycle().take_while(|_| going.load(std::sync::atomic::Ordering::Relaxed)) {
                fs::write(&file, vec![letter; size]).unwrap();
                std::thread::sleep(std::time::Duration::from_millis(2));
            }
        });
        let began = Instant::now();
        while began.elapsed() < Duration::from_secs(10) && (whole == 0 || late < 20) {
            match read(&root, &name, None) {
                Ok(said) => {
                    let said = said.unwrap();
                    whole += 1;
                    // All that it gives was there at once; after the cut of a new write, nothing.
                    if ![0, size].contains(&said.len()) || said.iter().any(|byte| *byte != said[0]) {
                        going.store(false, std::sync::atomic::Ordering::Relaxed);
                        panic!("a part, or two: {}", said.len());
                    }
                }
                Err(why) => {
                    assert!(matches!(why, Trouble::Late(_)), "{why}");
                    late += 1;
                }
            }
        }
        going.store(false, std::sync::atomic::Ordering::Relaxed);
    });
    assert!(late > 0);
}

#[test]
fn r6_a_line_is_added_whole_and_only_to_a_file_with_one_name() {
    let dir = Tree::new("append");
    let root = &dir.0;
    let name = Name::new("a/b/lines").unwrap();
    std::thread::scope(|scope| {
        for at in 0..8 {
            let name = &name;
            scope.spawn(move || (0..20).for_each(|_| append(root, name, &at.to_string().repeat(3000)).unwrap()));
        }
    });
    let said = fs::read_to_string(root.join("a/b/lines")).unwrap();
    assert!(said.lines().count() == 160 && said.lines().all(|line| line.len() == 3000 && line.starts_with(&line[1..])));

    fs::write(root.join("a/b/lines"), "cut").unwrap();
    append(root, &name, "x").unwrap();
    assert_eq!(fs::read_to_string(root.join("a/b/lines")).unwrap(), "cut\nx\n");
    fs::hard_link(root.join("a/b/lines"), root.join("other")).unwrap();
    fs::write(root.join("one"), "").unwrap();
    symlink("../one", root.join("a/link")).unwrap();
    symlink("b", root.join("a/folder")).unwrap();
    // To open one to read and to write does not wait for another.
    assert!(std::process::Command::new("mkfifo").arg(root.join("a/fifo")).status().unwrap().success());
    for name in ["a/b/lines", "a/link", "a/folder/new", "a/b", "a/fifo"] {
        assert!(append(root, &Name::new(name).unwrap(), "y").is_err(), "{name}");
    }
    assert_eq!(fs::read_to_string(root.join("other")).unwrap(), "cut\nx\n");
    assert!(!root.join("a/b/new").exists());
}

#[test]
fn r4_the_start_of_a_larger_one_says_that_it_is_not_all() {
    let dir = Tree::new("start");
    let name = Name::new("x").unwrap();
    fs::write(dir.0.join("x"), "12345").unwrap();
    for (limit, said) in [(4, "12345"), (3, "1234"), (5, "12345")] {
        assert_eq!(read_start(&dir.0, &name, Some(limit)).unwrap().unwrap(), said.as_bytes());
        assert_eq!(read(&dir.0, &name, Some(limit)).is_ok(), limit == 5);
    }
}
