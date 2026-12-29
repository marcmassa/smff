//! The program from outside, over one invented project: its commands, and what it serves and to whom.
#![cfg(unix)]
use std::fs;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::TcpStream;
use std::path::PathBuf;
use std::process::{Child, Command, Output, Stdio};

struct Home(PathBuf);

impl Home {
    fn new(name: &str) -> Self {
        let there = std::env::temp_dir().join(format!("smff-panel-{name}-{}", std::process::id()));
        fs::create_dir_all(there.join("code/shop/.agents")).unwrap();
        let there = there.canonicalize().unwrap();
        fs::write(there.join("code/shop/.agents/agentic.json"), "{\"version\": 1}").unwrap();
        fs::write(there.join("code/shop/feature_list.json"), "{\"features\": [{\"id\": \"F-1\", \"status\": \"done\"}]}")
            .unwrap();
        Home(there)
    }

    fn panel(&self, args: &[&str]) -> Command {
        let mut command = Command::new(env!("CARGO_BIN_EXE_smff-panel"));
        command.args(args).current_dir(&self.0).env("HOME", &self.0).env("GIT_CONFIG_GLOBAL", "/dev/null");
        command.env_remove("XDG_CONFIG_HOME").env_remove("XDG_CACHE_HOME").stdout(Stdio::piped()).stderr(Stdio::piped());
        command
    }

    fn run(&self, args: &[&str]) -> Output {
        self.panel(args).output().unwrap()
    }
}

impl Drop for Home {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

struct Served(Child, String, String);

impl Served {
    fn new(home: &Home) -> Self {
        let mut child = home.panel(&["--root", "code/shop", "--port", "0"]).spawn().unwrap();
        let mut line = String::new();
        BufReader::new(child.stdout.as_mut().unwrap()).read_line(&mut line).unwrap();
        let (address, secret) = line.trim_end().strip_prefix("panel: http://").unwrap().split_once("/#").unwrap();
        Served(child, address.into(), secret.into())
    }

    fn ask(&self, first: &str, headers: &str) -> String {
        let mut to = TcpStream::connect(&self.1).unwrap();
        to.write_all(format!("{first}\r\n{headers}\r\n").as_bytes()).unwrap();
        let mut said = String::new();
        to.read_to_string(&mut said).unwrap();
        said
    }
}

impl Drop for Served {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

fn text(said: &[u8]) -> &str {
    std::str::from_utf8(said).unwrap()
}

#[test]
fn list_displays_controls_but_keeps_the_real_name() {
    let home = Home::new("visible");
    let name = "code/a\nb\u{202e}";
    fs::rename(home.0.join("code/shop"), home.0.join(name)).unwrap();
    let output = home.run(&["--add", name]);
    assert!(text(&output.stdout).ends_with("  ~/code/a␊b<U+202E>\n"));
    assert!(text(&home.run(&["--find", "code"]).stdout).ends_with("/code/a␊b<U+202E>\n"));
    assert!(text(&home.run(&["--remove", "\u{1b}"]).stderr).contains("␛ is not in the list"));
    assert!(home.run(&["--remove", name]).status.success());
}

#[test]
fn the_list_is_kept_under_the_home_and_never_written_over() {
    let home = Home::new("list");
    let kept = home.0.join(".config/smff/panel.json");
    let done = home.run(&["--add", "code/shop", "code/../code/shop"]);
    assert_eq!(text(&done.stdout), format!("{}: 1 project\n  ~/code/shop\n", kept.display()));
    assert_eq!(fs::read_to_string(&kept).unwrap(), "{\n  \"version\": 1,\n  \"projects\": [\n    \"~/code/shop\"\n  ]\n}\n");
    let done = home.run(&["--add", "code"]);
    assert_eq!(
        (done.status.code(), text(&done.stderr)),
        (Some(1), "[FAIL] panel: SMFF is not installed in code; the list is as it was\n")
    );
    assert_eq!(text(&home.run(&["--find", "."]).stdout), format!("{}\n", home.0.join("code/shop").display()));
    assert_eq!(text(&home.run(&["--remove", "code/shop"]).stdout), format!("{}: 0 projects\n", kept.display()));
    fs::write(&kept, "{").unwrap();
    for args in [&["--add", "code/shop"][..], &["--remove", "code/shop"], &["--port", "0"]] {
        assert_eq!(home.run(args).status.code(), Some(1));
        assert_eq!(fs::read_to_string(&kept).unwrap(), "{");
    }
    assert_eq!(home.run(&["--nothing"]).status.code(), Some(2));
}

#[test]
fn creation_is_checked_even_when_only_worktree_changes_are_refreshed() {
    use smff_panel::{raw::Raw, read::look, refs::Tree};
    let home = Home::new("creating");
    let root = home.0.join("code/shop");
    let log = home.0.join("log");
    fs::create_dir(&log).unwrap();
    let mut raw = Raw::new(root.to_str().unwrap().into(), "shop".into(), 0);
    raw.log = Some(log.to_str().unwrap().into());
    raw.git = Some(true);
    let mut tree = Tree::alone(&raw.root);
    tree.uncommitted = Some(2);
    tree.edited = Some(1);
    tree.listed = true;
    raw.worktrees.push(tree);
    // No repository here: even trying to read changes would add a problem.
    let record = log.join("create.json");
    for contents in ["{}", "{broken", "null", r#"{"own":true}"#] {
        fs::write(&record, contents).unwrap();
        let fresh = look(&raw);
        assert!(fresh.problems.is_empty(), "{contents}: {:?}", fresh.problems);
        let tree = &fresh.worktrees[0];
        assert_eq!((tree.uncommitted, tree.edited, tree.listed), (None, None, false));
    }
    let mut other = Tree::alone(&raw.root);
    other.head = Some("a".repeat(40).into());
    raw.worktrees.push(other);
    assert!(look(&raw).problems.iter().any(|problem| problem.code == "changes"));
}

#[test]
fn only_its_own_page_with_the_secret_is_given_the_data() {
    let home = Home::new("served");
    let panel = Served::new(&home);
    let (host, secret) = (format!("Host: {}\r\n", panel.1), format!("X-Panel-Secret: {}\r\n", panel.2));
    let code = |first: &str, headers: &str| panel.ask(first, headers)[9..12].to_string();
    assert!(panel.ask("GET /data HTTP/1.1", &format!("{host}{secret}")).contains("\"name\": \"shop\""));
    for (first, headers, found) in [
        ("GET / HTTP/1.1", host.clone(), "200"),
        ("GET /act.js HTTP/1.1", host.clone(), "200"),
        ("GET /chart.css HTTP/1.1", host.clone(), "404"),
        ("GET /reports HTTP/1.1", host.clone(), "404"),
        ("GET /reports HTTP/1.1", format!("{host}{secret}"), "404"),
        ("GET /data HTTP/1.1", host.clone(), "403"),
        ("GET /data HTTP/1.1", format!("{host}X-Panel-Secret: x\r\n"), "403"),
        ("GET /data HTTP/1.1", format!("Host: evil.example\r\n{secret}"), "403"),
        ("GET /data HTTP/1.1", secret.clone(), "403"),
        ("GET /data HTTP/1.1", format!("{host}{secret}Origin: http://evil.example\r\n"), "403"),
        ("GET /data HTTP/1.1", format!("{host}{secret}Origin: http://{}\r\n", panel.1), "200"),
        ("POST /data HTTP/1.1", format!("{host}{secret}"), "405"),
        ("GET /../Cargo.toml HTTP/1.1", format!("{host}{secret}"), "404"),
        ("GET /agents?day=x HTTP/1.1", format!("{host}{secret}"), "400"),
    ] {
        assert_eq!(code(first, &headers), found, "{first} {headers}");
    }
}
