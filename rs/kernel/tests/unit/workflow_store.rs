use super::*;

#[test]
fn r3_exact_json_and_diagnostics() {
    let text = "{\"b\":0,\"a\":[\"é\",true,{}],\"b\":2.0}";
    let value = parse_json(text, "state").unwrap();
    assert_eq!(render_json(&value).unwrap(), "{\n  \"b\": 2.0,\n  \"a\": [\n    \"é\",\n    true,\n    {}\n  ]\n}\n");
    assert_eq!(
        parse_json("[1,", "work").unwrap_err().said(),
        "work is not valid JSON: Expecting value: line 1 column 4 (char 3)"
    );
    let dir = Path::new(env!("CARGO_MANIFEST_DIR"));
    assert!(load_json(&dir.join("absent")).unwrap_err().said().contains("absent"));
    let place = |s: &str| repository_path(dir, &Value::Text(s.into()), "record");
    assert_eq!(place("./absent/../a").unwrap(), dir.canonicalize().unwrap().join("a"));
    assert_eq!(place("../kernel-sibling").unwrap_err().said(), "record must stay inside the repository");
    assert_eq!(place(" \u{1c}").unwrap_err().said(), "record must be a path");
}

#[test]
fn r3_guarded_writes_and_journal() {
    let dir = std::env::temp_dir().join(format!("store-{}", std::process::id()));
    std::fs::create_dir(&dir).unwrap();
    let result = std::panic::catch_unwind(|| {
        let record = Name::new(FEATURE_LIST).unwrap();
        locked(&dir, || {
            refuse_incomplete(&dir)?;
            assert_eq!(read_state_json(&dir, &record)?, None);
            write_state_json(&dir, &record, None, &Value::Null)?;
            assert_eq!(read_state_json(&dir, &record)?, Some(("null\n".into(), Value::Null)));
            write_state_json(&dir, &Name::new(JOURNAL)?, None, &Value::Null)?;
            assert!(refuse_incomplete(&dir).unwrap_err().said().contains("take the journal away"));
            Ok(())
        })
        .unwrap();
    });
    std::fs::remove_dir_all(dir).unwrap();
    if let Err(error) = result {
        std::panic::resume_unwind(error)
    }
}

#[test]
fn r3_state_is_not_truncated_at_the_panel_display_limit() {
    let count = base::files::LIST as usize + 1;
    let value = Value::List(vec![Value::Text("x".repeat(count))]);
    let rendered = render_json(&value).unwrap();
    assert_eq!(rendered.len(), count + "[\n  \"\"\n]\n".len());
}
