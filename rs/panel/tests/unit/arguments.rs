use super::*;

fn of(said: &str) -> Result<Work, String> {
    let said: Vec<String> = said.split_whitespace().map(str::to_string).collect();
    arguments(&said).map(|found| found.work)
}

#[test]
fn each_form_of_an_option_is_known() {
    let two = || vec!["a".to_string(), "b".to_string()];
    assert_eq!(
        (of(""), of("--port 0"), of("--po=80")),
        (Ok(Work::Serve(None)), Ok(Work::Serve(Some(0))), Ok(Work::Serve(Some(80))))
    );
    assert_eq!((of("--add a b"), of("--rem a b --root x")), (Ok(Work::Add(two())), Ok(Work::Remove(two()))));
    assert_eq!((of("--find=a"), of("-h"), of("--add --help")), (Ok(Work::Find("a".into())), Ok(Work::Help), of("--add")));
}

#[test]
fn panel_actions_keep_spaces_in_attached_folder_values() {
    let path = "/tmp/Fresh shop=1";
    let add = arguments(&["--root=/tmp/My projects".into(), format!("--add={path}")]).unwrap();
    assert_eq!(add.root, "/tmp/My projects");
    assert_eq!(add.work, Work::Add(vec![path.into()]));
    assert_eq!(arguments(&[format!("--remove={path}")]).unwrap().work, Work::Remove(vec![path.into()]));
    assert_eq!(arguments(&["--look".into(), "-my folder".into()]).unwrap().work, Work::Look("-my folder".into()));
}

#[test]
fn what_is_not_known_is_an_error() {
    for (said, why) in [
        ("a", "unrecognized arguments: a"),
        ("--x", "unrecognized arguments: --x"),
        ("--port", "argument --port: expected one argument"),
        ("--add", "argument --add: expected at least one argument"),
        ("--port x", "argument --port: invalid int value: 'x'"),
        ("--port 65536", "--port goes from 0 to 65535"),
        ("--port -1", "--port goes from 0 to 65535"),
        ("--port 1 --add a", "argument --add: not allowed with argument --port"),
        ("--r a", "ambiguous option: --r could match --root, --remove"),
    ] {
        assert_eq!(of(said), Err(why.into()), "{said}");
    }
}
