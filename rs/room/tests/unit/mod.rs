use super::*;
mod freeing;
use orders::{place::Orders, record::May};
use std::fs;
use std::process::Command;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::{Duration, SystemTime};

static NUMBER: AtomicUsize = AtomicUsize::new(0);

fn git(root: &Path, args: &[&str]) -> String {
    let mut cmd = Command::new("git");
    for (name, _) in env::vars_os().filter(|(k, _)| k.as_encoded_bytes().starts_with(b"GIT_")) {
        cmd.env_remove(name);
    }
    let out = cmd
        .current_dir(root)
        .env("GIT_CONFIG_GLOBAL", "/dev/null")
        .env("GIT_CONFIG_NOSYSTEM", "1")
        .args(["-c", "user.name=Room", "-c", "user.email=room@example.invalid", "-c", "core.hooksPath=/dev/null"])
        .args(args)
        .output()
        .unwrap();
    assert!(out.status.success(), "{args:?}: {}", String::from_utf8_lossy(&out.stderr));
    String::from_utf8(out.stdout).unwrap().trim_end().into()
}
fn write(file: impl AsRef<Path>, bytes: &str) {
    let file = file.as_ref();
    fs::create_dir_all(file.parent().unwrap()).unwrap();
    fs::write(file, bytes).unwrap()
}

struct Repo {
    base: PathBuf,
    main: PathBuf,
    work: PathBuf,
    ctx: Context,
}
impl Repo {
    fn new() -> Self {
        let base = env::temp_dir().canonicalize().unwrap().join(format!(
            "room-{}-{}",
            std::process::id(),
            NUMBER.fetch_add(1, Ordering::Relaxed)
        ));
        fs::create_dir(&base).unwrap();
        let main = base.join("main");
        let work = base.join("my copy");
        let ctx = Context {
            verify: base.join("verify"),
            cwd: Some(vec![]),
            starts: Some(Default::default()),
            since: SystemTime::now() + Duration::from_secs(3600),
        };
        let repo = Self { base, main, work, ctx };
        fs::create_dir(&repo.main).unwrap();
        git(&repo.main, &["init", "--template=", "-b", "main"]);
        write(repo.main.join(".gitignore"), "target/\nbuild/\nlocal/\n__pycache__/\n.harness/\n");
        write(repo.main.join("file"), "first");
        git(&repo.main, &["add", "."]);
        git(&repo.main, &["commit", "-m", "base"]);
        git(&repo.main, &["worktree", "add", "-b", "topic", repo.work.to_str().unwrap()]);
        repo
    }
    fn put(&self, path: &str, data: &str) {
        write(self.work.join(path), data)
    }
    fn log(&self, path: &str, data: &str) {
        write(self.main.join(".git/smff").join(path), data)
    }
    fn check(&self) -> Copy {
        let project = Project::at(&self.main).unwrap();
        let busy = project.busy(&self.ctx).unwrap();
        let entry = project.entries.iter().find(|e| e.path == self.work).unwrap();
        let mut copy = Copy::default();
        project.inspect(entry, &self.ctx, Some(&busy), &mut HashSet::new(), false, &mut copy).unwrap();
        copy
    }
    fn stays(&self, why: &str) {
        assert_eq!(self.check().stays, Some(why))
    }
    fn builds(&self) {
        self.put("target/CACHEDIR.TAG", "cache");
        self.put("target/debug/deps/libunit-a123456789abcdef.rlib", "cargo");
    }
}
impl Drop for Repo {
    fn drop(&mut self) {
        fs::remove_dir_all(&self.base).unwrap()
    }
}

#[test]
fn r3_measure_ignored_files_and_shared_bytes() {
    let r = Repo::new();
    r.builds();
    r.put("target/input", "mine");
    r.put("target/debug/input", "also mine");
    r.put("build/manual", "mine");
    write(r.main.join("local/one"), "hardlink");
    fs::hard_link(r.main.join("local/one"), r.work.join("target/shared")).unwrap();
    let result = r.check();
    assert_eq!(result.stays, None);
    assert_eq!(result.tree.bytes, 5);
    assert_eq!(result.tree.ignored, ["build/manual", "target/debug/input", "target/input", "target/shared"]);
    assert!(result.joined);
    let mut output = vec![];
    list(&Project::at(&r.work).unwrap(), &r.ctx, true, &mut output).unwrap();
    let value = base::json::parse_bytes(&output).unwrap();
    let rows = value.get("copies").unwrap().list().unwrap();
    assert_eq!(rows.len(), 2);
    assert_eq!(rows[0].get("stays"), Some(&Value::Text("main".into())));
    assert_eq!(rows[1].get("branch").unwrap().text(), Some("topic"));
    assert_eq!(rows[1].get("selected"), Some(&Value::Bool(false)));
    let item = |v: &Value, key: &str| match v.get(key) {
        Some(Value::Int(n)) => *n,
        _ => panic!(),
    };
    assert_eq!(item(&value, "total"), item(&rows[0], "size") + item(&rows[1], "size") - 8);
}

#[test]
fn r5_dirty_assumed_skipped_locked_operation_and_recent() {
    let mut r = Repo::new();
    r.put("file", "new");
    r.stays("changes");
    git(&r.work, &["update-index", "--assume-unchanged", "file"]);
    r.stays("hidden");
    git(&r.work, &["update-index", "--no-assume-unchanged", "file"]);
    git(&r.work, &["update-index", "--skip-worktree", "file"]);
    r.stays("hidden");
    git(&r.work, &["update-index", "--no-skip-worktree", "file"]);
    git(&r.work, &["restore", "file"]);
    git(&r.main, &["worktree", "lock", r.work.to_str().unwrap()]);
    r.stays("locked");
    git(&r.main, &["worktree", "unlock", r.work.to_str().unwrap()]);
    let mark = PathBuf::from(git(&r.work, &["rev-parse", "--absolute-git-dir"])).join("BISECT_START");
    write(&mark, "main");
    r.stays("operation");
    fs::remove_file(mark).unwrap();
    r.ctx.since = SystemTime::now() - Duration::from_secs(3600);
    r.stays("recent");
}

#[test]
fn r5_reflog_even_after_orig_head_is_gone() {
    let r = Repo::new();
    git(&r.work, &["commit", "--allow-empty", "-m", "old"]);
    let id = git(&r.work, &["rev-parse", "HEAD"]);
    assert!(!r.check().joined);
    git(&r.work, &["reset", "--hard", "main"]);
    git(&r.work, &["update-ref", "-d", "ORIG_HEAD"]);
    let result = r.check();
    assert_eq!(result.stays, Some("only-here"));
    assert_eq!(result.state.only, std::slice::from_ref(&id));
    git(&r.work, &["tag", "backup", &id]);
    assert_eq!(r.check().stays, None);
}

#[test]
fn r5_nested_repository_and_copy_even_in_cargo() {
    let r = Repo::new();
    r.builds();
    let inside = r.work.join("target/inside");
    git(&r.work, &["init", "--template=", inside.to_str().unwrap()]);
    r.stays("nested");
    fs::remove_dir_all(inside).unwrap();
    git(&r.main, &["worktree", "add", "--detach", r.work.join("target/copy").to_str().unwrap()]);
    r.stays("nested");
}

#[test]
fn r5_verification_queue_cwd_order_and_update() {
    let mut r = Repo::new();
    r.ctx.verify = r.work.clone();
    r.stays("verification");
    r.ctx.verify = r.base.join("verify");
    let queue = r.ctx.verify.join("queue.json");
    write(&queue, &format!(r#"[{{"root":"{}","commit":"{}"}}]"#, r.work.display(), git(&r.work, &["rev-parse", "HEAD"])));
    r.stays("queued");
    fs::remove_file(queue).unwrap();
    r.ctx.cwd = Some(vec![r.work.join("local/sub")]);
    r.stays("process");
    r.ctx.cwd = None;
    let project = Project::at(&r.main).unwrap();
    assert_eq!(
        project.measure(&project.entries[1], &r.ctx, project.busy(&r.ctx).ok().as_ref(), &mut HashSet::new(), false).stays,
        Some("unknown")
    );
    r.ctx.cwd = Some(vec![]);
    let lock = Orders::make(&r.main.join(".git")).unwrap().lock(&r.work, "test", May::Write, &[]).unwrap();
    r.stays("order");
    lock.free().unwrap();
    r.put(".harness/backups/x/journal.json", r#"{"state":"started"}"#);
    r.stays("update");
}

#[test]
fn r5_no_expiry_two_names_and_reused_pid() {
    let mut r = Repo::new();
    let other = r.base.join("other/my copy");
    git(&r.main, &["worktree", "add", "--detach", other.to_str().unwrap()]);
    let start = r#"{"event":"session started","session":"abc","at":"2026-01-01T10:00:00Z","worktree":"my copy"}"#;
    r.log("activity.jsonl", start);
    r.stays("session");
    let project = Project::at(&r.main).unwrap();
    let busy = project.busy(&r.ctx).unwrap();
    assert_eq!(busy.who(&other), ["abc"]);
    r.log("processes.jsonl", r#"{"session":"abc","at":"2026-01-01T10:00:00Z","pid":77,"started":"Thu Jan  1 10:00:00 2026"}"#);
    r.ctx.starts.as_mut().unwrap().insert(77, "Thu Jan  1 10:00:00 2026".into());
    r.stays("session");
    r.ctx.starts.as_mut().unwrap().insert(77, "Fri Jan  2 10:00:00 2026".into());
    assert_eq!(r.check().stays, None);
    let resumed = format!("{start}\n{}", start.replace("10:00", "11:00"));
    r.log("activity.jsonl", &format!("{start}\n{start}"));
    r.stays("session");
    r.log("activity.jsonl", &resumed);
    r.stays("session");
    r.log("activity.jsonl", &format!("{resumed}\n{{\"event\":\"session finished\",\"session\":\"abc\"}}"));
    assert_eq!(r.check().stays, None);
}
