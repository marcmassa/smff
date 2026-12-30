use super::*;
use crate::text::from_os;
use std::process::Command;

/// A folder of its own, that goes with it.
struct Folder(String);

impl Folder {
    fn new(name: &str) -> Self {
        let there = format!("{}/smff-tar-{name}-{}", real(&from_os(std::env::temp_dir().as_os_str())), std::process::id());
        fs::create_dir_all(&there).unwrap();
        Folder(there)
    }
}

impl Drop for Folder {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

/// A header with a name, a kind, a link and a size.
fn header(name: &str, kind: u8, to: &str, size: usize) -> Vec<u8> {
    let mut found = vec![0; BLOCK];
    found[..name.len()].copy_from_slice(name.as_bytes());
    found[124..135].copy_from_slice(format!("{size:011o}").as_bytes());
    found[156] = kind;
    found[157..157 + to.len()].copy_from_slice(to.as_bytes());
    found
}

#[test]
fn what_git_archives_is_written_as_it_was() {
    let (from, to) = (Folder::new("from"), Folder::new("to"));
    let long = format!("{}/{}", "a".repeat(120), "b".repeat(130));
    let script = format!(
        "cd '{}' && git init -q && mkdir -p '{}' && echo long > '{long}' && printf x > run && chmod +x run && ln -s '{long}' link && \
             git add -A && tree=$(git write-tree) && git archive --format=tar $tree > .git/a.tar",
        from.0,
        "a".repeat(120)
    );
    assert!(Command::new("sh").args(["-c", &script]).status().unwrap().success());
    extract(&fs::read(format!("{}/.git/a.tar", from.0)).unwrap(), &to.0).unwrap();
    assert_eq!(fs::read(format!("{}/{long}", to.0)).unwrap(), b"long\n");
    assert_eq!(fs::read(format!("{}/link", to.0)).unwrap(), b"long\n");
    let mode = std::os::unix::fs::MetadataExt::mode(&fs::metadata(format!("{}/run", to.0)).unwrap());
    assert_eq!(mode & 0o100, 0o100);
}

#[test]
fn nothing_is_written_out_of_the_folder() {
    let to = Folder::new("out");
    for name in ["../x", "/x", "a/../../x", "a//b"] {
        assert!(extract(&header(name, b'0', "", 0), &to.0).is_err(), "{name}");
    }
    let through = [header("a", b'2', "/tmp", 0), header("a/smff-odd", b'0', "", 0)].concat();
    assert!(extract(&through, &to.0).is_err());
    assert!(extract(&header("b", b'0', "", 9), &to.0).is_err() && extract(&header("c", b'3', "", 0), &to.0).is_err());
    assert!(extract(&header("d", b'0', "", usize::pow(8, 11) - 1), &to.0).is_err());
}
