use std::os::unix::fs::PermissionsExt;
use std::process::Command;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::channel;

use super::*;

/// Another process for a test that ends all of its places, in a temporary folder of its own.
fn apart(test: &str) {
    let folder = std::env::temp_dir().join(format!("place-{}-{test}", id()));
    fs::create_dir(&folder).unwrap();
    let name = format!("place::tests::{test}");
    let args = ["--exact", &name, "--ignored", "--test-threads=1"];
    let done = Command::new(std::env::current_exe().unwrap()).args(args).env("TMPDIR", &folder).output().unwrap();
    fs::remove_dir_all(folder).unwrap();
    let said = String::from_utf8_lossy(&done.stdout);
    assert!(done.status.success() && said.contains("1 passed"), "{said}");
}

#[test]
fn r12_the_folders_of_a_process_that_ends_go() {
    apart("leaves");
}

#[test]
#[ignore = "it is run apart"]
fn leaves() {
    let (one, other) = (Place::new().unwrap(), Place::new().unwrap());
    let closed = one.folder.join("closed");
    fs::create_dir(&closed).unwrap();
    fs::write(closed.join("x"), "x").unwrap();
    fs::set_permissions(&closed, fs::Permissions::from_mode(0o0)).unwrap();
    thread::spawn(move || {
        thread::sleep(Duration::from_millis(100));
        fs::set_permissions(closed, fs::Permissions::from_mode(0o700)).unwrap();
    });
    leave();
    assert!(!one.folder.exists() && !other.folder.exists());
    let (tell, hear) = channel();
    thread::spawn(move || tell.send(Place::new().is_ok()));
    assert!(hear.recv_timeout(Duration::from_millis(300)).is_err(), "nobody gets a new one");
    std::mem::forget((one, other)); // the process ends in place of deleting them again
}

#[test]
fn r12_a_folder_that_begins_is_never_taken_for_one_that_was_left() {
    apart("begin");
}

#[test]
#[ignore = "it is run apart"]
fn begin() {
    let over = std::env::temp_dir().canonicalize().unwrap();
    let (folder, ended) = (&over.join("begins"), AtomicBool::new(false));
    thread::scope(|scope| {
        // Each one looks as often as it can: between the two steps there are some microseconds.
        for _ in 0..3 {
            scope.spawn(|| {
                while !ended.load(Ordering::Relaxed) {
                    let Some(held) = File::open(folder.join(MARK)).ok().filter(|held| held.try_lock().is_ok()) else { continue };
                    // Of one that has just ended, what it locks is not there any more.
                    let locked = held.metadata().unwrap().ino();
                    let there = fs::symlink_metadata(folder.join(MARK)).is_ok_and(|said| said.ino() == locked);
                    assert!(!there, "it is taken for one that was left");
                }
            });
        }
        let whole = (0..5000).all(|_| {
            fs::DirBuilder::new().mode(0o700).create(folder).unwrap();
            let held = mark(folder);
            gone(folder) && held.is_ok()
        });
        ended.store(true, Ordering::Relaxed);
        assert!(whole);
    });
}
