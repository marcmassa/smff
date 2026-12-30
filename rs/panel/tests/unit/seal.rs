use super::*;
use std::fs::{create_dir_all, remove_dir_all, remove_file, write};
use std::os::unix::fs::symlink;

struct Place(PathBuf);

impl Place {
    fn new(name: &str) -> Self {
        let folder = std::env::temp_dir().canonicalize().unwrap().join(format!("panel-seal-{name}-{}", std::process::id()));
        create_dir_all(folder.join("tools")).unwrap();
        write(folder.join("tools/one"), "one").unwrap();
        Self(folder)
    }

    fn sealed(&self) -> No<String> {
        let mut seal = Seal::new(Value::Null);
        seal.include(&self.0.join("tools"))?;
        seal.done()
    }
}

impl Drop for Place {
    fn drop(&mut self) {
        let _ = remove_dir_all(&self.0);
    }
}

#[test]
fn what_acts_changes_the_digest() {
    let place = Place::new("files");
    let mut seen = vec![place.sealed().unwrap()];
    assert_eq!(place.sealed().unwrap(), seen[0]);
    let (link, one, other) = (place.0.join("tools/link"), place.0.join("a"), place.0.join("b"));
    let steps: [&dyn Fn(); 5] = [
        &|| write(place.0.join("tools/one"), "two").unwrap(),
        &|| symlink(&one, &link).unwrap(),
        &|| write(&one, "a program").unwrap(),
        &|| symlink(&one, &other).unwrap(),
        // It leads to the same file by another name.
        &|| remove_file(&link).and_then(|()| symlink(&other, &link)).unwrap(),
    ];
    for (at, step) in steps.iter().enumerate() {
        step();
        let now = place.sealed().unwrap();
        assert_eq!(seen.contains(&now), at == 3, "step {at}"); // `b` is not of the tools
        seen.push(now);
    }
}

#[test]
fn a_change_while_it_is_made_a_pipe_and_a_link_in_the_way_are_refused() {
    let place = Place::new("changed");
    let mut seal = Seal::new(Value::Null);
    seal.include(&place.0.join("tools")).unwrap();
    write(place.0.join("tools/late"), "").unwrap();
    assert_eq!(seal.done(), Err(no("changed")));
    symlink(&place.0, place.0.join("round")).unwrap();
    assert_eq!(Seal::new(Value::Null).include(&place.0.join("round/tools")), Err(no("changed")));
    let mut small = Seal::new(Value::Null);
    small.left = 2;
    assert_eq!(small.include(&place.0.join("tools")), Err(no("inputs")));
    rustix::fs::mknodat(rustix::fs::CWD, place.0.join("tools/pipe"), rustix::fs::FileType::Fifo, 0o600.into(), 0).unwrap();
    assert_eq!(place.sealed(), Err(no("changed")));
}

#[test]
fn a_worktree_is_written_in_both_places() {
    let place = Place::new("tree");
    let (work, common) = (place.0.join("work"), place.0.join("main/.git"));
    let admin = common.join("worktrees/one");
    create_dir_all(&admin).unwrap();
    create_dir_all(&work).unwrap();
    write(work.join(".git"), format!("gitdir: {}\n", admin.display())).unwrap();
    write(admin.join("commondir"), "../..\n").unwrap();
    write(admin.join("gitdir"), format!("{}\n", work.join(".git").display())).unwrap();
    let sealed = || Seal::new(Value::Null).repository(&work, false);
    assert_eq!(sealed(), Ok(Some(common.clone())));
    for name in ["commondir", "gitdir"] {
        let before = std::fs::read(admin.join(name)).unwrap();
        write(admin.join(name), "/wrong\n").unwrap();
        assert_eq!(sealed(), Err(no("gone")), "{name}");
        write(admin.join(name), before).unwrap();
    }
    symlink(&place.0, common.join("refs")).unwrap();
    assert_eq!(sealed(), Err(no("changed")));
}
