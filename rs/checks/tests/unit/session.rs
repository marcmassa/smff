//! The first bytes of what a check runs, and the handlers of Linux.
use super::binfmt::registered;
use super::*;

#[test]
fn interpreter_boundaries() {
    let sh = Some(OsStr::new("/bin/sh"));
    let mut buf = [0; 256];
    buf[..9].copy_from_slice(b"#!/bin/sh");
    assert_eq!(interpreter(&buf, true), sh);
    assert_eq!(interpreter(&buf, false), None);
    buf[9..].fill(b'x');
    assert_eq!(interpreter(&buf, true), None);
    buf[9] = b'\t';
    assert_eq!(interpreter(&buf, true), sh);
    assert_eq!(interpreter(&buf, false), None);
    buf[255] = b'\n';
    assert_eq!(interpreter(&buf, false), sh);
}

#[test]
fn enabled_handlers() {
    use std::fs;

    let root = env::temp_dir().join(nonce());
    let dir = root.join("binfmt_misc");
    fs::create_dir(&root).unwrap();
    fs::create_dir(&dir).unwrap();
    let runs = |name: &str, bytes: &[u8]| registered(&root, Path::new(name), bytes);
    let rule = dir.join("sample");
    fs::write(dir.join("status"), "enabled\n").unwrap();
    fs::write(&rule, "enabled\ninterpreter /tool\nflags: F\noffset 1\nmagic abcd\nmask fff0\n").unwrap();
    assert!(runs("program", &[0, 0xab, 0xcf]));
    assert!(!runs("program", &[0, 0xaa, 0xcd]));
    assert!(!runs("program", &[0, 0xab]));
    fs::write(&rule, "enabled\noffset 0\nmagic 6162\n").unwrap();
    assert!(runs("program", b"abc"));
    assert!(!runs("program", b"xyz"));
    fs::write(&rule, "disabled\nextension .sample\n").unwrap();
    assert!(!runs("program.sample", b""));
    fs::write(&rule, "enabled\nextension .sample\n").unwrap();
    assert!(runs("program.sample", b""));
    assert!(!runs("program.sample.sh", b""));
    fs::write(dir.join("status"), "disabled\n").unwrap();
    assert!(!runs("program.sample", b""));
    fs::remove_dir_all(root).unwrap();
}
