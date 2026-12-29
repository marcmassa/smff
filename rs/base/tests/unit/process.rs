use super::*;
#[cfg(unix)]
#[test]
fn closing_stdout_does_not_cancel_the_deadline() {
    let mut command = Command::new("sh");
    command.args(["-c", "exec 1>&- 2>&-; sleep 2"]);
    let found = Commands::new(1).execute(command, "silent", 1);
    assert!(matches!(found, Err(Trouble::Late(_))));
}

#[test]
fn stops_are_independent() {
    let first = Commands::new(1);
    let second = Commands::new(1);
    first.stop();
    assert!(first.execute(Command::new("git"), "git", 2).is_err());
    let mut cmd = Command::new("git");
    cmd.arg("--version");
    assert!(second.execute(cmd, "git", 2).unwrap().0);
}
#[cfg(unix)]
#[test]
fn a_command_that_lasts_too_long_is_ended_with_all_that_it_started() {
    let mut command = Command::new("sh");
    command.args(["-c", "sleep 30 & sleep 30"]);
    let began = std::time::Instant::now();
    let found = Commands::new(1).execute(command, "a sleep", 1);
    assert_eq!(found, Err(Trouble::Late("a sleep took more than 1 seconds".into())));
    assert!(began.elapsed() < Duration::from_secs(5));
}
