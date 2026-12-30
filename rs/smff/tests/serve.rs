use std::process::{Command, Output};

fn smff(args: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_smff")).args(args).output().unwrap()
}

#[test]
fn a_command_that_no_unit_serves_is_refused() {
    // rust_support.only_base has no entry unit.
    let entry = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../shell").is_dir();
    for (args, why) in [
        (&["no-such-command", "--version"][..], "smff does not serve 'no-such-command'\n"),
        (&["--version", "more"], "smff does not serve '--version'\n"),
        (&[], "Usage: smff --version | <command> [...]\n"),
    ] {
        let said = smff(args);
        if entry && args.is_empty() {
            assert!(said.status.success() && said.stderr.is_empty());
            assert!(said.stdout.starts_with(b"Usage:"));
            continue;
        }
        if entry && args.first() == Some(&"no-such-command") {
            assert_eq!(said.status.code(), Some(1));
            assert!(String::from_utf8_lossy(&said.stderr).contains("no CLI"));
            assert!(said.stdout.is_empty());
            continue;
        }
        assert_eq!((said.status.code(), String::from_utf8_lossy(&said.stderr).as_ref()), (Some(2), why));
        assert!(said.stdout.is_empty());
    }
}
