use super::*;

fn why(text: &str) -> String {
    match loads(text) {
        Err(Broken::Said(said)) => said,
        other => panic!("{text:?}: {other:?}"),
    }
}

#[test]
fn a_broken_json_is_said_with_the_words_of_python() {
    for (text, said) in [
        ("", "Expecting value: line 1 column 1 (char 0)"),
        ("[1,\n 2,\n x]", "Expecting value: line 3 column 2 (char 9)"),
        ("{\"é\" 1}", "Expecting ':' delimiter: line 1 column 6 (char 5)"),
        ("{\"a\":1,}", "Illegal trailing comma before end of object: line 1 column 7 (char 6)"),
        ("\u{feff}{}", "Unexpected UTF-8 BOM (decode using utf-8-sig): line 1 column 1 (char 0)"),
        ("1 2", "Extra data: line 1 column 3 (char 2)"),
    ] {
        assert_eq!(why(text), said);
    }
    assert!(why(&"9".repeat(4301)).starts_with("Exceeds the limit (4300 digits)"));
    assert_eq!(loads(&"[".repeat(1001)), Err(Broken::Deep));
    assert_eq!(loads("[1]"), Ok(Value::List(vec![Value::Int(1)])));
}

#[test]
fn a_value_is_written_as_repr() {
    let value = loads(r#"{"a": [null, true, 1.0, 1e30, NaN, "it's"], "b": {}}"#).unwrap();
    assert_eq!(repr(&value), r#"{'a': [None, True, 1.0, 1e+30, nan, "it's"], 'b': {}}"#);
    assert_eq!(str_of(&Value::Text("a".into())), "a");
}

#[test]
fn only_a_regular_file_with_a_limit_is_read() {
    let said = |place: &str| read_text(Path::new(place)).unwrap_err();
    assert_eq!(said("/dev/zero"), Trouble::Refused("'/dev/zero' is not a regular file".into()));
    assert!(said("/").said().starts_with("[Errno 21] "));
    assert!(matches!(said("/nothing is here"), Trouble::Missing(_)));
    let place = std::env::temp_dir().join(format!("read-{}", std::process::id()));
    std::fs::write(&place, vec![b' '; LIST as usize]).unwrap();
    assert_eq!(read_text(&place).unwrap().len() as u64, LIST);
    std::fs::write(&place, vec![b' '; LIST as usize + 1]).unwrap();
    let large = read_text(&place);
    std::fs::remove_file(&place).unwrap();
    assert_eq!(large, Err(Trouble::Refused(format!("'{}' is larger than 8000000 bytes", place.display()))));
}
