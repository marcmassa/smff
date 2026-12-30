//! What a person can lose, tried at each change of the disk: the process killed there, a file edited there, a folder that becomes a link
//! there. Both when an update is applied and when it is undone.
use std::cell::RefCell;
use std::collections::BTreeMap;
use std::fs;
use std::os::unix::fs::{PermissionsExt, symlink};
use std::os::unix::process::ExitStatusExt;
use std::path::PathBuf;
use std::process::Command;
use std::time::Duration;

use super::*;
use crate::Answer;
use crate::apply::{Last, Work};
use crate::journal::{Stage, journals};
use crate::plan::{Act, Action};
use crate::release::{Record, Release};
use crate::signals::Signals;
use crate::undo::restore;

type Meanwhile = (usize, Box<dyn FnOnce()>);
thread_local! { static AT: RefCell<Option<Meanwhile>> = const { RefCell::new(None) }; }

pub fn step() {
    let now = AT.with_borrow_mut(|at| {
        at.as_mut()?.0 -= 1;
        if at.as_ref()?.0 == 0 { at.take() } else { None }
    });
    if let Some((_, happens)) = now {
        happens();
    }
}

/// Whether it happened: false when there are fewer steps.
fn meanwhile(at: usize, happens: impl FnOnce() + 'static, work: impl FnOnce()) -> bool {
    AT.set(Some((at, Box::new(happens))));
    work();
    AT.take().is_none()
}

struct Folder(PathBuf);

impl Drop for Folder {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

const OLD: [(&str, &str); 8] = [
    (".agents/bootstrap.sh", "old"),
    ("check.sh", "old"),
    (".agents/program/run.sh", "old"),
    (".agents/schemas/modules.json", "old"),
    (".harness/installed.json", r#"{"files": {"docs/a": {"ownership": "framework"}, "docs/b": {"ownership": "framework"}}}"#),
    ("docs/a", "old a"),
    ("docs/b", "old b"),
    ("docs/gone/c", "old c"),
];
const NEW: [(&str, Option<&str>); 8] = [
    (".agents/bootstrap.sh", Some("new")),
    ("check.sh", Some("new")),
    // The person's own, beside it.
    ("check.sh.yours", Some("old")),
    (".agents/program/run.sh", Some("new")),
    (".agents/schemas/modules.json", Some("new")),
    ("docs/a", Some("new a")),
    ("docs/gone/c", None),
    ("more/deep/d", Some("new d")),
];
const KEPT: &str = r#"{"files": {"docs/b": {"ownership": "seed"}, "docs/a": {"ownership": "framework"}}}"#;

fn put_in(root: &Path, name: &str, text: &str) {
    let place = root.join(name);
    fs::create_dir_all(place.parent().unwrap()).unwrap();
    fs::write(place, text).unwrap();
}

fn project() -> Folder {
    static COUNT: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
    let number = COUNT.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
    let root = std::env::temp_dir().canonicalize().unwrap().join(format!("update-{}-{number}", std::process::id()));
    OLD.iter().for_each(|(name, text)| put_in(&root, name, text));
    fs::set_permissions(root.join("check.sh"), fs::Permissions::from_mode(0o755)).unwrap();
    Folder(root)
}

/// Every file and folder, with its mode and content, but for the copies.
fn all(root: &Path) -> BTreeMap<String, (u32, Vec<u8>)> {
    let (mut found, mut left) = (BTreeMap::new(), vec![root.to_path_buf()]);
    while let Some(folder) = left.pop() {
        for one in fs::read_dir(folder).unwrap().map(|one| one.unwrap().path()) {
            let name = one.strip_prefix(root).unwrap().to_str().unwrap().to_string();
            if name.starts_with(".harness/backups") {
                continue;
            }
            let info = fs::symlink_metadata(&one).unwrap();
            let said = if info.is_file() { fs::read(&one).unwrap() } else { Vec::new() };
            if info.is_dir() {
                left.push(one);
            }
            found.insert(name, (info.permissions().mode(), said));
        }
    }
    found
}

fn update(root: &Path, id: &str, changes: &[(&str, Option<&str>)]) -> Found<String> {
    let piece = |text: &str| Piece { bytes: text.into(), mode: 0o644 };
    let files = changes.iter().filter_map(|(name, text)| Some((name.to_string(), piece((*text)?)))).collect();
    let empty = || Value::Dict(Vec::new());
    let release = Release { root: root.into(), files, record: Record::of(empty()), catalogue: Default::default() };
    let action = |(name, text): &(&str, Option<&str>)| Action {
        path: name.to_string(),
        act: if text.is_none() { Act::Remove } else { Act::Replace },
        reason: String::new(),
        current: mark(root, name, false).unwrap().unwrap(),
        new: text.map(|text| sha256(text.as_bytes())),
    };
    let actions: Vec<Action> = changes.iter().map(action).collect();
    let inventory = kernel::python::loads(&fs::read_to_string(root.join(".harness/installed.json")).unwrap()).ok().unwrap();
    let (actions, conflicts) = (actions.iter().collect(), Vec::new());
    let (from, to, last) = (Value::Null, Value::Null, Last::Nothing);
    let work = Work { id: id.into(), from, to, release: &release, actions, conflicts, inventory, modules: None, last };
    work.run(root, &Signals::listen()?).map(|journal| journal.id)
}

fn undo(root: &Path, id: Option<&str>, overwrite: bool) -> Found<()> {
    match restore(root, overwrite, id, None)? {
        Answer::Done(_) => Ok(()),
        Answer::Changed(why) => base::error::wrong(why),
        _ => base::error::wrong("it only shows"),
    }
}

/// Not a test of its own: the process that the others kill.
#[test]
fn killed() {
    let Ok(said) = std::env::var("UPDATE_KILLED") else { return };
    let (at, root) = said.split_once(' ').unwrap();
    let (at, what) = at.split_once(':').unwrap();
    let die = || {
        let _ = Command::new("kill").args(["-9", &std::process::id().to_string()]).status();
        std::thread::sleep(Duration::from_secs(60));
    };
    let root = PathBuf::from(root);
    let happened = meanwhile(at.parse().unwrap(), die, || {
        if what == "apply" { update(&root, "1", &NEW).map(drop) } else { undo(&root, Some("1"), true) }.unwrap()
    });
    assert!(!happened);
}

/// Whether there was a step to be killed at.
fn kill_at(at: usize, what: &str, root: &Path) -> bool {
    let mut child = Command::new(std::env::current_exe().unwrap());
    child.args(["--exact", "write::tests::killed"]).env("UPDATE_KILLED", format!("{at}:{what} {}", root.display()));
    let said = child.output().unwrap();
    assert!(said.status.success() || said.status.signal() == Some(9), "{}", String::from_utf8_lossy(&said.stdout));
    !said.status.success()
}

fn is_cut(root: &Path) -> bool {
    journals(root).unwrap().iter().any(|one| one.stage == Stage::Started)
}

#[test]
fn r10_an_update_that_is_killed_at_any_write_can_be_undone_and_done_again() {
    let mut at = 1;
    loop {
        let project = project();
        let (root, before) = (&project.0, all(&project.0));
        let was_killed = kill_at(at, "apply", root);
        // Nothing judges in it until it is undone; without a cut journal it is as before, or whole.
        let judged = kernel::judge::whole(root);
        if is_cut(root) {
            let why = judged.unwrap_err();
            assert!(why.said().contains("was cut and not finished") && why.said().contains("update-restore"), "{at}: {why}");
            undo(root, None, false).unwrap();
            kernel::judge::whole(root).unwrap();
        } else if was_killed && all(root) != before {
            // It was whole, but for what it says.
            judged.unwrap();
            assert_eq!(journals(root).unwrap()[0].stage, Stage::Complete, "{at}");
            undo(root, None, false).unwrap();
        } else if !was_killed {
            break;
        } else {
            judged.unwrap();
        }
        assert_eq!(all(root), before, "{at}");
        update(root, "1", &NEW).unwrap();
        assert_eq!(fs::read_to_string(root.join("docs/a")).unwrap(), "new a");
        assert!(!root.join("docs/gone/c").exists());
        at += 1;
    }
    assert!(at > 30, "{at}");
}

#[test]
fn r10_r11_an_undoing_that_is_killed_at_any_write_ends_when_it_is_run_again_and_no_edit_is_lost() {
    let mut at = 1;
    loop {
        let project = project();
        let (root, mut before) = (&project.0, all(&project.0));
        update(root, "1", &NEW).unwrap();
        put_in(root, "docs/a", "mine");
        put_in(root, "more/mine", "mine too");
        put_in(root, ".harness/installed.json", KEPT);
        update(root, "accept-2", &[("docs/b", Some("new b"))]).unwrap();
        let was_killed = kill_at(at, "restore", root);
        let edits = || {
            let copies = Command::new("grep").args(["-rlx", "mine"]).arg(root).output().unwrap().stdout;
            String::from_utf8(copies).unwrap().lines().filter(|line| line.ends_with("docs/a")).count()
        };
        assert!(edits() > 0, "{at}");
        // Once it has begun, it goes on without its name too.
        let id = if is_cut(root) && at % 2 == 0 { None } else { Some("1") };
        if let Err(error) = undo(root, id, true) {
            assert!(error.to_string().contains("no update"), "{at}: {error}");
        }
        assert!(edits() > 0, "{at}");
        let inventory = fs::read_to_string(root.join(".harness/installed.json")).unwrap();
        let after = loads(&inventory);
        assert_eq!(after.get("files").unwrap().get("docs/b").unwrap().get("ownership").unwrap().text(), Some("seed"), "{at}");
        let mut now = all(root);
        for name in ["more", "more/mine", ".harness/installed.json"] {
            assert!(now.remove(name).is_some());
            before.remove(name);
        }
        assert_eq!(now, before, "{at}");
        assert!(journals(root).unwrap().is_empty(), "{at}");
        if !was_killed {
            break;
        }
        at += 1;
    }
    assert!(at > 30, "{at}");
}

fn loads(text: &str) -> Value {
    kernel::python::loads(text).ok().unwrap()
}

#[test]
fn r11_what_somebody_edits_while_an_update_is_applied_or_undone_stays() {
    for undoing in [false, true] {
        for name in ["docs/a", "docs/gone/c", "more/deep/d", "check.sh"] {
            for at in 1.. {
                let project = project();
                let root = project.0.clone();
                if undoing {
                    update(&root, "1", &NEW).unwrap();
                }
                let edited = root.clone();
                let happened = meanwhile(
                    at,
                    move || put_in(&edited, name, "mine"),
                    || {
                        let _ = if undoing { undo(&root, None, false) } else { update(&root, "1", &NEW).map(drop) };
                    },
                );
                if !happened {
                    break;
                }
                assert_eq!(fs::read_to_string(root.join(name)).unwrap(), "mine", "{undoing} {name} {at}");
                if is_cut(&root) {
                    let _ = undo(&root, None, true);
                    assert!(!is_cut(&root), "{undoing} {name} {at}");
                }
            }
        }
    }
}

#[test]
fn c7_a_folder_that_becomes_a_link_takes_nothing_out_of_the_project() {
    for undoing in [false, true] {
        for at in 1.. {
            let (project, outside) = (project(), project());
            let (root, there) = (project.0.clone(), outside.0.clone());
            if undoing {
                update(&root, "1", &NEW).unwrap();
            }
            let before = all(&there);
            let (inside, target) = (root.clone(), there.clone());
            let becomes = move || {
                fs::rename(inside.join("docs"), inside.join("moved")).unwrap();
                symlink(target.join("docs"), inside.join("docs")).unwrap();
            };
            let happened = meanwhile(at, becomes, || {
                let _ = if undoing { undo(&root, None, true) } else { update(&root, "1", &NEW).map(drop) };
            });
            let _ = undo(&root, None, true);
            assert_eq!(all(&there), before, "{undoing} {at}");
            if !happened {
                break;
            }
        }
    }
}
