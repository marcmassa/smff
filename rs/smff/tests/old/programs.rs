use super::*;
use std::fs::Permissions;
use std::os::unix::fs::{PermissionsExt, symlink};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Mutex, MutexGuard, PoisonError};

const TARGET: &str = "aarch64-darwin";
const ACTIVE: &str = "active";
const UNUSED: &str = "old";
static NEXT: AtomicUsize = AtomicUsize::new(0);
// One test at a time: a Git that another one starts holds, for an instant, a copy of the lock of the store.
static TURN: Mutex<()> = Mutex::new(());

struct Fixture {
    root: PathBuf,
    store: PathBuf,
    project: PathBuf,
    now: SystemTime,
    _turn: MutexGuard<'static, ()>,
}

fn id(label: &str) -> String {
    sha256(label.as_bytes())
}

fn put(path: &Path, body: &str, mode: u32, at: SystemTime) {
    fs::create_dir_all(path.parent().unwrap()).unwrap();
    let mut file = File::create(path).unwrap();
    std::io::Write::write_all(&mut file, body.as_bytes()).unwrap();
    file.set_modified(at).unwrap();
    file.set_permissions(Permissions::from_mode(mode)).unwrap();
}

fn idle(_: &Path, _: Candidates) -> Option<BTreeSet<u64>> {
    Some(BTreeSet::new())
}

impl Drop for Fixture {
    fn drop(&mut self) {
        fs::remove_dir_all(&self.root).unwrap();
    }
}

impl Fixture {
    fn new() -> Self {
        let turn = TURN.lock().unwrap_or_else(PoisonError::into_inner);
        let path = env::temp_dir().join(format!("old programs {}-{}", std::process::id(), NEXT.fetch_add(1, Ordering::SeqCst)));
        fs::create_dir(&path).unwrap();
        let root = path.canonicalize().unwrap();
        let store = root.join("programs");
        let project = root.join("a project");
        fs::create_dir(&store).unwrap();
        fs::set_permissions(&store, Permissions::from_mode(0o700)).unwrap();
        let this = Self { root, store, project, now: SystemTime::UNIX_EPOCH + Duration::from_secs(2_000_000_000), _turn: turn };
        put(&this.project.join(SOURCE), &id(ACTIVE), 0o600, this.now);
        this.list("");
        this.install(ACTIVE, ACTIVE, 2 * AGE);
        this.install(UNUSED, UNUSED, 2 * AGE);
        this
    }

    fn list(&self, extra: &str) {
        let panel = format!(r#"{{"version":1,"projects":["~/a project"{extra}]}}"#);
        put(&self.root.join("smff/panel.json"), &panel, 0o600, self.now);
    }

    fn binary(&self, name: &str) -> PathBuf {
        self.store.join(id(&format!("program {name}")))
    }

    fn receipt(&self, name: &str) -> PathBuf {
        self.store.join(format!("{}.{TARGET}", id(name)))
    }

    fn install(&self, source: &str, name: &str, age: Duration) {
        let path = self.binary(name);
        if !path.exists() {
            put(&path, &format!("program {name}"), 0o500, self.now - age);
        }
        let receipt = format!("{}\n{TARGET}\n{}\n", id(source), path.file_name().unwrap().to_str().unwrap());
        put(&self.receipt(source), &receipt, 0o600, self.now - age);
    }

    fn build(&self) -> Build<'_> {
        Build {
            declaration: Some("1".as_ref()),
            store: &self.store,
            checkout: &self.project,
            home: &self.root,
            config: &self.root,
            stage: Path::new("unused"),
            target: TARGET,
        }
    }

    fn kept(&self) {
        assert!(self.binary(UNUSED).exists() && self.receipt(UNUSED).exists());
    }
}

#[test]
fn only_the_exact_owner_declaration_allows_a_scan() {
    let f = Fixture::new();
    for declaration in [None, Some("0".as_ref()), Some("true".as_ref()), Some("1 ".as_ref())] {
        let b = Build { declaration, ..f.build() };
        assert_eq!(b.clean(f.now, |_, _| panic!("observed processes")), Some(0));
        f.kept();
    }
    assert_eq!(f.build().clean(f.now, idle), Some(1));
}

#[test]
fn older_than_fourteen_days_and_only_when_no_project_or_alias_uses_it() {
    let f = Fixture::new();
    for (name, age) in [("today", Duration::ZERO), ("boundary", AGE), ("future", AGE), ("shared", 2 * AGE)] {
        f.install(name, name, age);
    }
    File::open(f.receipt("future")).unwrap().set_modified(f.now + AGE).unwrap();
    f.install("new receipt", "shared", Duration::ZERO);
    let other = f.root.join("another");
    put(&other.join(SOURCE), &id("other"), 0o600, f.now);
    f.list(r#","~/another""#);
    f.install("other", "other", 2 * AGE);
    assert_eq!(f.build().clean(f.now, idle), Some(1));
    assert!(!f.binary(UNUSED).exists() && !f.receipt(UNUSED).exists());
    for name in [ACTIVE, "today", "boundary", "future", "shared", "other"] {
        assert!(f.binary(name).exists() && f.receipt(name).exists());
    }
    assert_eq!(f.build().clean(f.now, idle), Some(0));
}

#[test]
fn a_backup_protects_the_old_source_and_a_broken_backup_stops_cleanup() {
    let f = Fixture::new();
    let backup = f.project.join(".harness/backups/u");
    let source = backup.join("before").join(SOURCE);
    put(&source, &id(UNUSED), 0o600, f.now);
    let journal = format!(r#"{{"state":"complete","actions":[{{"path":"{SOURCE}","before":"{}"}}]}}"#, id(&id(UNUSED)));
    put(&backup.join("journal.json"), &journal, 0o600, f.now);
    assert_eq!(f.build().clean(f.now, idle), Some(0));
    fs::remove_file(source).unwrap();
    assert_eq!(f.build().clean(f.now, idle), None);
    f.kept();
}

#[test]
fn a_live_program_or_unknown_process_list_keeps_the_receipt_too() {
    let f = Fixture::new();
    let ino = f.binary(UNUSED).metadata().unwrap().ino();
    assert_eq!(f.build().clean(f.now, |_, _| Some(BTreeSet::from([ino]))), Some(0));
    assert_eq!(f.build().clean(f.now, |_, _| None), None);
    f.kept();
}

#[test]
fn missing_inventory_project_and_invalid_source_stop_cleanup() {
    let f = Fixture::new();
    fs::remove_file(f.root.join("smff/panel.json")).unwrap();
    assert_eq!(f.build().clean(f.now, idle), None);
    f.list(r#","~/missing""#);
    assert_eq!(f.build().clean(f.now, idle), None);
    f.list("");
    for invalid in ["invalid".into(), format!("{}\nunexpected\n", id(ACTIVE))] {
        put(&f.project.join(SOURCE), &invalid, 0o600, f.now);
        assert_eq!(f.build().clean(f.now, idle), None);
    }
    fs::remove_file(f.project.join(SOURCE)).unwrap();
    symlink("missing", f.project.join(SOURCE)).unwrap();
    assert_eq!(f.build().clean(f.now, idle), None);
    f.kept();
}

#[test]
fn malformed_receipts_links_and_changed_binaries_are_not_candidates() {
    let f = Fixture::new();
    let old = f.receipt(UNUSED);
    let backup = f.root.join("receipt");
    fs::rename(&old, &backup).unwrap();
    symlink(&backup, &old).unwrap();
    assert_eq!(f.build().clean(f.now, idle), None);
    fs::remove_file(&old).unwrap();
    put(&old, "invalid", 0o600, f.now - 2 * AGE);
    assert_eq!(f.build().clean(f.now, idle), None);
    fs::rename(backup, old).unwrap();
    let program = f.binary(UNUSED);
    fs::hard_link(&program, f.root.join("another name")).unwrap();
    assert_eq!(f.build().clean(f.now, idle), Some(0));
    fs::remove_file(&program).unwrap();
    put(&program, "bad bytes", 0o500, f.now - 2 * AGE);
    assert_eq!(f.build().clean(f.now, idle), None);
    f.kept();
}

fn git(f: &Fixture, args: &[&str]) {
    let mut command = Command::new("git");
    base::git::quiet(&mut command);
    assert!(
        command
            .current_dir(&f.project)
            .env("GIT_CONFIG_GLOBAL", "/dev/null")
            .env("GIT_CONFIG_NOSYSTEM", "1")
            .args(["-c", "core.hooksPath=/dev/null", "-c", "user.name=Test", "-c", "user.email=test@example.invalid"])
            .args(args)
            .status()
            .unwrap()
            .success()
    );
}

#[test]
fn unopened_local_branch_and_broken_git_protect_old_programs() {
    let f = Fixture::new();
    git(&f, &["init", "-q", "--template=", "-b", "main"]);
    git(&f, &["add", SOURCE]);
    git(&f, &["commit", "-qm", "active"]);
    git(&f, &["switch", "-qc", "idle"]);
    put(&f.project.join(SOURCE), &id(UNUSED), 0o600, f.now);
    git(&f, &["commit", "-qam", "keep"]);
    git(&f, &["switch", "-q", "main"]);
    assert_eq!(f.build().clean(f.now, idle), Some(0));
    f.kept();
    put(&f.project.join(".git/refs/heads/idle"), "broken", 0o600, f.now);
    assert_eq!(f.build().clean(f.now, idle), None);
    f.kept();
}

#[test]
fn incomplete_worktree_registration_preserves_every_program() {
    let f = Fixture::new();
    git(&f, &["init", "-q", "--template=", "-b", "main"]);
    git(&f, &["commit", "-qm", "root", "--allow-empty"]);
    git(&f, &["worktree", "add", "-q", "--detach", "../copy"]);
    put(&f.root.join("copy").join(SOURCE), &id(UNUSED), 0o600, f.now);
    fs::remove_file(f.project.join(".git/worktrees/copy/gitdir")).unwrap();
    assert_eq!(f.build().clean(f.now, idle), None);
    f.kept();
}

#[test]
fn doubled_separator_under_home_stays_relative_to_home() {
    let f = Fixture::new();
    let other = f.root.join("another");
    fs::create_dir(&other).unwrap();
    let sub = f.root.join(other.strip_prefix("/").unwrap());
    put(&sub.join(SOURCE), &id(UNUSED), 0o600, f.now);
    f.list(&format!(r#","~/{}""#, other.display()));
    assert_eq!(f.build().clean(f.now, idle), Some(0));
    f.kept();
}

#[test]
fn nested_project_protects_its_unopened_branch_and_linked_copies() {
    let f = Fixture::new();
    f.list(r#","~/a project/apps/tool""#);
    git(&f, &["init", "-q", "--template=", "-b", "main"]);
    let relative = format!("apps/tool/{SOURCE}");
    let source = f.project.join(&relative);
    put(&source, &id(ACTIVE), 0o600, f.now);
    git(&f, &["add", &relative]);
    git(&f, &["commit", "-qm", "root"]);
    git(&f, &["switch", "-qc", "idle"]);
    put(&source, &id(UNUSED), 0o600, f.now);
    git(&f, &["commit", "-qam", "keep"]);
    git(&f, &["switch", "-q", "main"]);
    git(&f, &["worktree", "add", "-q", "--detach", "../copy"]);
    put(&f.root.join("copy").join(&relative), &id("copy"), 0o600, f.now);
    f.install("copy", "copy", 2 * AGE);
    f.install("free", "free", 2 * AGE);
    assert_eq!(f.build().clean(f.now, idle), Some(1));
    f.kept();
    assert!(f.binary("copy").exists() && !f.binary("free").exists());
}

#[test]
fn a_missing_source_is_not_a_pin_but_backups_still_count() {
    let f = Fixture::new();
    fs::remove_file(f.project.join(SOURCE)).unwrap();
    let backup = f.project.join(".harness/backups/u");
    put(&backup.join("journal.json"), r#"{"state":"complete","actions":[]}"#, 0o600, f.now);
    put(&backup.join("before").join(SOURCE), &id(UNUSED), 0o600, f.now);
    assert_eq!(f.build().clean(f.now, idle), Some(1));
    f.kept();
}

#[test]
fn discovers_worktree_even_if_it_has_no_source() {
    let f = Fixture::new();
    let git = |args: &[&str]| git(&f, args);
    git(&["init", "-q", "--template=", "-b", "main"]);
    git(&["commit", "-qm", "root", "--allow-empty"]);
    git(&["worktree", "add", "-q", "--detach", "../copy"]);
    let copy = f.root.join("copy");
    f.install("extra", "extra", 2 * AGE);
    put(&f.project.join(SOURCE), &id(ACTIVE), 0o600, f.now);
    put(&copy.join(SOURCE), &id(UNUSED), 0o600, f.now);
    assert_eq!(f.build().clean(f.now, idle), Some(1));
    fs::remove_file(copy.join(SOURCE)).unwrap();
    let backup = copy.join(".harness/backups/u");
    put(&backup.join("journal.json"), r#"{"state":"complete","actions":[]}"#, 0o600, f.now);
    put(&backup.join("before").join(SOURCE), &id(UNUSED), 0o600, f.now);
    assert_eq!(f.build().clean(f.now, idle), Some(0));
    f.kept();
}

#[test]
fn a_partial_inventory_or_concurrent_cleanup_cannot_authorise_deletion() {
    let f = Fixture::new();
    let inventory = f.root.join("smff/panel.json");
    put(&inventory, &format!("{}\n", f.project.display()), 0o600, f.now);
    assert_eq!(f.build().clean(f.now, idle), None);
    f.list("");
    let locked = File::open(&f.store).unwrap();
    locked.try_lock().unwrap();
    assert_eq!(f.build().clean(f.now, idle), None);
    f.kept();
}

#[test]
fn restored_numbered_edit_can_be_the_only_reference() {
    let f = Fixture::new();
    let backup = f.project.join(".harness/backups/u.restored-1");
    put(&backup.join("journal.json"), r#"{"state":"restored","actions":[]}"#, 0o600, f.now);
    put(&backup.join("edited/.agents/program/source.2"), &id(UNUSED), 0o600, f.now);
    assert_eq!(f.build().clean(f.now, idle), Some(0));
    f.kept();
}

#[test]
fn a_new_install_pin_or_live_process_during_retirement_preserves_every_group() {
    for event in ["published", "pinned", "running"] {
        let f = Fixture::new();
        f.install("also", "also", 2 * AGE);
        let ino = f.binary(UNUSED).metadata().unwrap().ino();
        let result = f.build().clean(f.now, |dir, files| {
            if dir != f.store {
                match event {
                    "published" => f.install(UNUSED, UNUSED, Duration::ZERO),
                    "pinned" => put(&f.project.join(SOURCE), &id(UNUSED), 0o600, f.now),
                    _ => return Some(BTreeSet::from([ino])),
                }
            }
            idle(dir, files)
        });
        assert_eq!(result, None);
        f.kept();
        assert!(f.binary("also").exists() && f.receipt("also").exists());
        if event == "published" {
            assert_eq!(f.receipt(UNUSED).metadata().unwrap().modified().unwrap(), f.now);
        }
    }
}

#[test]
fn rechecks_pins_and_store_after_observing_processes() {
    let f = Fixture::new();
    let changed = |p: &Path, w| {
        put(&f.project.join(SOURCE), &id(UNUSED), 0o600, f.now);
        idle(p, w)
    };
    assert_eq!(f.build().clean(f.now, changed), None);
    put(&f.project.join(SOURCE), &id(ACTIVE), 0o600, f.now);
    assert_eq!(
        f.build().clean(f.now, |p, w| {
            fs::create_dir(p.join(".take.x")).unwrap();
            idle(p, w)
        }),
        None
    );
    f.kept();
}
