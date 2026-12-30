use super::*;

#[test]
fn a_full_input_pipe_does_not_cancel_the_deadline() {
    let mut command = Command::new("sleep");
    command.arg("10");
    let found = execute_with_input(&Commands::new(1), command, "busy", 1, Some(vec![0; 2_000_000]));
    assert!(matches!(found, Err(Trouble::Late(_))));
}

#[test]
fn a_command_reads_all_its_input_or_it_is_an_error() {
    let data = vec![b'x'; 2_000_000];
    let found = execute_with_input(&Commands::new(1), Command::new("cat"), "cat", 5, Some(data.clone())).unwrap();
    assert_eq!((found.0, found.1), (true, data.clone()));
    assert!(execute_with_input(&Commands::new(1), Command::new("true"), "true", 5, Some(data)).is_err());
}
