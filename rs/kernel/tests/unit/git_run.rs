use super::*;

fn script(text: &str) -> Command {
    let mut command = Command::new("sh");
    command.args(["-c", text]);
    command
}

#[test]
fn r4_a_killed_git_is_an_error_and_a_code_is_an_answer() {
    let said = collected(&mut script("echo part; kill -9 $$"), "git x", None, None);
    assert_eq!(said, Err(Trouble::Other("git x was killed by signal 9".into())));
    let said = collected(&mut script("echo part; echo why >&2; exit 3"), "git x", None, None).unwrap();
    assert_eq!((said.code, said.out, said.errors), (3, b"part\n".to_vec(), b"why\n".to_vec()));
    assert!(matches!(collected(&mut Command::new("/no/git"), "git x", None, None), Err(Trouble::Missing(_))));
}

#[test]
fn r4_nothing_waits_for_ever_on_a_pipe() {
    let began = Instant::now();
    let late = collected(&mut script("exec sleep 30"), "git x", None, Some(Duration::from_secs(1)));
    assert_eq!(late, Err(Trouble::Late("git x took more than 1 seconds".into())));
    // It closes its output and goes on.
    let late = collected(&mut script("exec >&- 2>&-; exec sleep 30"), "git x", None, Some(Duration::from_secs(1)));
    assert!(matches!(late, Err(Trouble::Late(_))));
    // It ends, and what it started has its output.
    let held = collected(&mut script("sleep 9 & echo part"), "git x", None, None);
    assert_eq!(held, Err(Trouble::Other("git x ended, and what it started holds its output".into())));
    assert!(began.elapsed() < Duration::from_secs(15));
}

#[test]
fn r4_more_than_a_pipe_holds_goes_in_and_comes_out() {
    let much = vec![b'x'; 1 << 20];
    assert_eq!(collected(&mut script("cat"), "git x", Some(&much), None).unwrap().out, much);
    // One that does not read its input has ended well.
    assert!(collected(&mut script("exit 0"), "git x", Some(&much), None).unwrap().well());
}

#[test]
fn r5_one_that_is_stopped_for_a_while_gives_its_whole_answer() {
    let mut stopped = script("(sleep 0.3; kill -CONT $$) & kill -STOP $$; wait; echo whole");
    assert_eq!(collected(&mut stopped, "git x", None, None).unwrap().out, b"whole\n");
}
