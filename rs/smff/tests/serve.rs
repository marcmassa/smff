use std::process::{Command, Output};

fn smff(args: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_smff")).args(args).output().unwrap()
}

#[test]
fn a_command_that_no_unit_serves_is_refused() {
    for (args, why) in [
        (&["no-such-command", "--version"][..], "smff does not serve 'no-such-command'\n"),
        (&["--version", "more"], "smff does not serve '--version'\n"),
        (&[], "Usage: smff --version | <command> [...]\n"),
    ] {
        let said = smff(args);
        assert_eq!((said.status.code(), String::from_utf8_lossy(&said.stderr).as_ref()), (Some(2), why));
        assert!(said.stdout.is_empty());
    }
}
