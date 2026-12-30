use super::*;

#[test]
fn program_settings_match_whole_names_and_initial_values() {
    for yes in [
        "include.path",
        "protocol.allow",
        "protocol.ext.allow",
        "trailer.x.cmd",
        "custom.helper",
        "difftool.a.path",
        "includeif.gitdir:/a.path",
        "pager.log",
        "url.ext::a.insteadof",
    ] {
        assert!(runs_program(yes, ""), "{yes}");
    }
    for no in [
        "helper",
        ".helper",
        "x.helper.more",
        "pager.",
        "includeif.path",
        "protocol..allow",
        "alias.x",
        "submodule.a.update",
        "core.autocrlf",
    ] {
        assert!(!runs_program(no, " !x\next::not-at-start"), "{no}");
        assert!(runs_program(no, "ext::one\ntwo"));
    }
    assert!(runs_program("alias.x", "!one\ntwo"));
    assert!(runs_program("submodule.a.update", "!"));
    assert!(!runs_program("submodule..update", "!"));
}

#[test]
fn a_missing_config_root_is_an_error() {
    let absent = std::env::temp_dir().join("no such config root");
    assert!(runs(&Commands::new(1), &[&crate::text::from_os(absent.as_os_str())]).is_err());
}

#[test]
fn a_command_that_fails_says_why_in_one_line() {
    let nowhere = std::env::temp_dir().join("a folder that is not there");
    let found = run(&Commands::new(1), Path::new("."), &crate::text::from_os(nowhere.as_os_str()), &["rev-parse"]);
    assert!(matches!(&found, Err(Trouble::Other(why)) if why.starts_with("cannot change to")), "{found:?}");
    assert!(run(&Commands::new(1), Path::new("."), ".", &["version"]).unwrap().starts_with(b"git version"));
}

#[test]
fn callers_know_that_git_administration_links_are_refused() {
    let guide = include_str!("../../README.md");
    for name in [".git", "config", "HEAD"] {
        assert!(guide.lines().any(|line| line.contains(name) && line.contains("link")), "missing link rule for {name}");
    }
}

/// A repository of its own, with a program in each place where Git would run one: each says its name in `ran`.
struct Planted(std::path::PathBuf);

impl Planted {
    fn new(name: &str) -> Self {
        let place = std::env::temp_dir().canonicalize().unwrap().join(format!("planted-{name}-{}", std::process::id()));
        for folder in ["project", "notes", "hooks"] {
            std::fs::create_dir_all(place.join(folder)).unwrap();
        }
        let new = Self(place);
        new.git(&["init", "-q", "--template="]);
        new.edit("one\n", 100);
        new.git(&["add", "file"]);
        new.git(&["-c", "user.name=a", "-c", "user.email=a@b", "-c", "commit.gpgsign=false", "commit", "-qm", "a"]);
        new
    }

    /// The same size: until Git 2.55, another size is a change without a look inside, so without the filter.
    fn edit(&self, text: &str, at: u64) {
        let file = self.0.join("project/file");
        std::fs::write(&file, text).unwrap();
        let then = std::time::UNIX_EPOCH + std::time::Duration::from_secs(at);
        std::fs::File::options().write(true).open(file).unwrap().set_modified(then).unwrap();
    }

    fn git(&self, args: &[&str]) {
        let _ = Command::new("git").args(args).current_dir(self.0.join("project")).output().unwrap();
    }

    fn plant(&self, name: &str, body: &str) -> String {
        use std::os::unix::fs::PermissionsExt;
        let file = self.0.join("hooks").join(name);
        std::fs::write(&file, format!("#!/bin/sh\necho {name} >>'{}'\n{body}\n", self.0.join("ran").display())).unwrap();
        std::fs::set_permissions(&file, std::fs::Permissions::from_mode(0o700)).unwrap();
        format!("'{}'", file.display())
    }

    /// Git by itself runs `name`, and the read runs nothing.
    fn guards(&self, name: &str, args: &[&str]) -> Vec<u8> {
        let ran = self.0.join("ran");
        self.git(args);
        assert!(
            std::fs::read_to_string(&ran).is_ok_and(|said| said.lines().any(|one| one == name)),
            "{name}: Git did not run it"
        );
        std::fs::remove_file(&ran).unwrap();
        self.reads(args)
    }

    fn reads(&self, args: &[&str]) -> Vec<u8> {
        let root = crate::text::from_os(self.0.join("project").as_os_str());
        let said = run(&Commands::new(1), &self.0.join("notes"), &root, args).unwrap();
        assert!(!self.0.join("ran").exists(), "{args:?} ran a program");
        said
    }
}

impl Drop for Planted {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

const STATUS: [&str; 2] = ["status", "--porcelain"];

#[test]
fn r10_a_read_runs_no_hook_of_the_repository() {
    let at = Planted::new("hook");
    at.plant("post-index-change", ":");
    at.git(&["config", "core.hooksPath", &crate::text::from_os(at.0.join("hooks").as_os_str())]);
    at.edit("one\n", 1);
    at.git(&STATUS);
    assert!(at.0.join("ran").exists(), "Git did not run the hook");
    std::fs::remove_file(at.0.join("ran")).unwrap();
    at.edit("one\n", 2);
    at.reads(&STATUS);
}

#[test]
fn r10_a_read_runs_no_filter_of_the_repository() {
    let at = Planted::new("filter");
    at.edit("two\n", 1);
    for driver in ["sample", "a=b"] {
        std::fs::write(at.0.join("project/.gitattributes"), format!("file filter={driver}\n")).unwrap();
        at.git(&["config", &format!("filter.{driver}.clean"), &at.plant("clean", "cat")]);
        at.git(&["config", &format!("filter.{driver}.required"), "true"]);
        at.guards("clean", &STATUS);
        at.reads(&["diff"]);
        let process = format!("filter.{driver}.process");
        at.git(&["config", &process, &at.plant("process", "exit 1")]);
        at.guards("process", &STATUS);
        at.git(&["config", "--unset", &process]);
    }
    std::fs::write(at.0.join("project/.gitattributes"), "file filter=sample\n").unwrap();
    at.git(&["add", ".gitattributes"]);
    at.git(&["-c", "user.name=a", "-c", "user.email=a@b", "-c", "commit.gpgsign=false", "commit", "-qm", "b"]);
    let _ = std::fs::remove_file(at.0.join("ran"));
    at.git(&["config", "filter.sample.smudge", &at.plant("smudge", "cat")]);
    assert!(!at.guards("smudge", &["archive", "--format=tar", "HEAD"]).is_empty());
}
