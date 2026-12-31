use std::{env, fs, process::Command};

#[test]
fn room_recognises_only_the_embedded_panel_source() {
    let root = env::temp_dir().join(format!("room-pages-{}", std::process::id()));
    fs::create_dir(&root).unwrap();
    let root = root.canonicalize().unwrap();
    for args in [["init", "-q", "-b", "main"], ["commit", "--allow-empty", "-qm", "base"]] {
        let mut git = Command::new("git");
        base::git::quiet(&mut git);
        assert!(
            git.current_dir(&root)
                .env("GIT_CONFIG_GLOBAL", "/dev/null")
                .env("GIT_CONFIG_NOSYSTEM", "1")
                .args(["-c", "user.name=Room", "-c", "user.email=room@example.invalid", "-c", "core.hooksPath=/dev/null"])
                .args(args)
                .status()
                .unwrap()
                .success()
        );
    }
    let file = root.join("target/debug/build/panel/fe5034cc9b84a865/out/pages.rs");
    fs::create_dir_all(file.parent().unwrap()).unwrap();
    fs::write(root.join(".gitignore"), "target/\n").unwrap();
    fs::write(root.join("target/CACHEDIR.TAG"), "cache").unwrap();
    let builds = || {
        let output = Command::new(env!("CARGO_BIN_EXE_smff")).args(["room", "--json", "--root"]).arg(&root).output().unwrap();
        assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
        let data = base::json::parse_bytes(&output.stdout).unwrap();
        data.get("copies").unwrap().list().unwrap()[0].get("builds").unwrap().clone()
    };
    let source = panel::pages::SOURCE;
    fs::write(&file, source).unwrap();
    let accepted = builds();
    fs::write(&file, vec![b'x'; source.len()]).unwrap();
    let changed = builds();
    fs::remove_dir_all(root).unwrap();
    assert_eq!(accepted, base::json::Value::Int(source.len() as i64 + 5));
    assert_eq!(changed, base::json::Value::Int(0));
}
