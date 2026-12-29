use super::*;
use std::fs;
use std::os::unix::fs::{PermissionsExt, symlink};
use std::path::PathBuf;
use std::process::Command;
use std::time::{Duration, Instant, UNIX_EPOCH};

type Change = fn(&Path) -> io::Result<()>;

struct Folder(PathBuf);

impl Folder {
    fn new(name: &str) -> Self {
        let root = std::env::temp_dir().join(format!("look-{name}-{}", std::process::id()));
        fs::create_dir(&root).unwrap();
        Self(root)
    }
}

impl Drop for Folder {
    fn drop(&mut self) {
        let _ = fs::set_permissions(&self.0, fs::Permissions::from_mode(0o700));
        fs::remove_dir_all(&self.0).unwrap();
    }
}

#[test]
fn r4_only_what_does_not_exist_is_not_there() {
    let folder = Folder::new("absent");
    let root = &folder.0;
    fs::write(root.join("file"), "x").unwrap();
    symlink("nothing", root.join("dangling")).unwrap();
    symlink("loop", root.join("loop")).unwrap();
    symlink("file", root.join("link")).unwrap();
    assert!(seen(&root.join("none/below")).unwrap().is_none());
    assert!(seen(&root.join("dangling")).unwrap().is_none());
    assert!(entry(&root.join("dangling")).unwrap().unwrap().is_symlink());
    assert!(entry(&root.join("link/")).unwrap().unwrap().is_symlink());
    assert!(seen(&root.join("link")).unwrap().unwrap().is_file());
    for name in ["file/below", "loop"] {
        let said = seen(&root.join(name)).unwrap_err();
        assert!(said.said().contains(name) && !matches!(said, Trouble::Missing(_)), "{said}");
        assert!(read(&root.join(name), 9).is_err());
    }
    let closed = root.join("closed");
    fs::create_dir(&closed).unwrap();
    fs::set_permissions(&closed, fs::Permissions::from_mode(0o0)).unwrap();
    for found in
        [seen(&closed.join("x")).map(|_| ()), entry(&closed.join("x")).map(|_| ()), read(&closed.join("x"), 9).map(|_| ())]
    {
        assert!(found.unwrap_err().said().contains("Permission denied"));
    }
    fs::set_permissions(&closed, fs::Permissions::from_mode(0o700)).unwrap();
}

#[test]
fn r4_a_read_gives_all_of_a_regular_file_or_says_why_not() {
    let folder = Folder::new("read");
    let root = &folder.0;
    let file = root.join("file");
    fs::write(&file, "four").unwrap();
    assert_eq!(read(&file, 4).unwrap().unwrap(), b"four");
    assert_eq!(read(&root.join("none"), 4), Ok(None));
    assert!(matches!(read(&file, 3), Err(Trouble::Refused(why)) if why.ends_with("is larger than 3 bytes")));
    assert!(Command::new("mkfifo").arg(root.join("pipe")).status().unwrap().success());
    let began = Instant::now();
    for place in [root.join("pipe"), "/dev/zero".into()] {
        assert!(matches!(read(&place, 9), Err(Trouble::Refused(why)) if why.ends_with("is not a regular file")), "{place:?}");
    }
    assert!(read(root, 9).unwrap_err().said().starts_with("[Errno 21] Is a directory"));
    assert!(began.elapsed() < Duration::from_secs(5));
    fs::set_permissions(&file, fs::Permissions::from_mode(0o0)).unwrap();
    assert!(read(&file, 9).unwrap_err().said().contains("Permission denied"));
}

#[test]
fn r4_what_is_cut_grows_goes_or_becomes_a_pipe_during_a_read_is_an_error() {
    let pipe = |file: &Path| {
        fs::remove_file(file)?;
        Command::new("mkfifo").arg(file).status().map(|_| ())
    };
    let changes: [(&str, Change); 3] = [
        ("cut", |file| fs::write(file, "o")),
        ("grown", |file| fs::write(file, "older")),
        ("gone", |file| fs::remove_file(file)),
    ];
    for (label, change) in changes.into_iter().chain([("pipe", pipe as Change)]) {
        let folder = Folder::new(label);
        let file = folder.0.join("file");
        fs::write(&file, "old").unwrap();
        let found = read_as(&file, true, 9, |handle, size| {
            change(&file)?;
            all(handle, size)
        });
        assert!(matches!(found, Err(Trouble::Late(_))), "{label}: {found:?}");
    }
}

fn during_read(label: &str, change: impl FnOnce(&Path) -> io::Result<()>) -> Found<Option<Vec<u8>>> {
    let root = std::env::temp_dir().join(format!("look-{label}-{}", std::process::id()));
    fs::create_dir(&root).unwrap();
    let name = root.join("file");
    fs::write(&name, "old").unwrap();
    File::open(&name).unwrap().set_modified(UNIX_EPOCH + Duration::from_secs(60)).unwrap();
    let check = read_as(&name, false, 3, |handle, _| {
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
fn r4_a_pipe_in_the_place_of_a_file_between_the_look_and_the_open_is_not_waited_for() {
    let folder = Folder::new("swap");
    let root = folder.0.clone();
    fs::write(root.join("file"), "old").unwrap();
    assert!(Command::new("mkfifo").arg(root.join("pipe")).status().unwrap().success());
    symlink("file", root.join("place")).unwrap();
    let (tell, hear) = std::sync::mpsc::channel();
    let reader = root.clone();
    std::thread::spawn(move || {
        for _ in 0..3000 {
            if let Ok(found) = read(&reader.join("place"), 9) {
                assert_eq!(found.unwrap(), b"old");
            }
        }
        tell.send(()).unwrap();
    });
    let began = Instant::now();
    let ended = loop {
        for to in ["pipe", "file"] {
            symlink(to, root.join("next")).unwrap();
            fs::rename(root.join("next"), root.join("place")).unwrap();
        }
        match hear.try_recv() {
            Err(std::sync::mpsc::TryRecvError::Empty) if began.elapsed() < Duration::from_secs(20) => (),
            ended => break ended,
        }
    };
    assert_eq!(ended, Ok(()));
}
