use super::*;

#[test]
fn private_characters_and_non_utf8_bytes_are_distinct() {
    let literal = "\u{10f7ff}\u{10fcff}";
    let name = crate::text::from_system(literal.as_bytes());
    let raw = crate::text::from_system(&[0xff]);
    assert_ne!(raw, crate::text::from_system("\u{10fcff}".as_bytes()));
    assert_eq!(crate::text::path(&name), std::path::Path::new(literal));
    assert_eq!(raw.to_json(), r#""\udcff""#);
    let quoted = format!("\"{literal}\"");
    let escaped = r#""\udbfd\udfff\udbff\udcff""#;
    for data in [
        quoted.as_bytes().to_vec(),
        quoted.encode_utf16().flat_map(u16::to_le_bytes).collect(),
        quoted.chars().flat_map(|c| (c as u32).to_le_bytes()).collect(),
        escaped.as_bytes().to_vec(),
    ] {
        assert_eq!(parse_bytes(&data).unwrap().to_json(), escaped);
    }
}

fn again(said: &str) -> Option<String> {
    parse(said).map(|value| value.to_json())
}

#[test]
fn it_takes_and_refuses_what_python_does() {
    for (said, found) in [
        ("[1, 2.0, -0, 1e3, 1E400]", Some("[1, 2.0, 0, 1000.0, Infinity]")),
        ("[NaN, -Infinity]", Some("[NaN, -Infinity]")),
        ("{\"a\": 1, \"b\": 2, \"a\": 3}", Some("{\"a\": 3, \"b\": 2}")),
        (" [ ] ", Some("[]")),
        ("123456789012345678901234567890", Some("123456789012345678901234567890")),
        (r#""\ud83d\ude00 \ud800 \u00f1/\/""#, Some(r#""\ud83d\ude00 \ud800 \u00f1//""#)),
        ("\"\u{7f}ñ\"", Some(r#""\u007f\u00f1""#)),
        ("01", None),
        ("1.", None),
        ("-", None),
        ("+1", None),
        ("[1,]", None),
        ("{\"a\":1,}", None),
        ("{a: 1}", None),
        ("\"a\tb\"", None),
        (r#""\x41""#, None),
        (r#""\u12g4""#, None),
        ("", None),
        ("[] x", None),
        ("nul", None),
        ("\u{feff}[]", None),
    ] {
        assert_eq!(again(said).as_deref(), found, "{said}");
    }
}

#[test]
fn a_number_or_a_list_without_end_is_refused_and_takes_no_stack() {
    assert!(parse(&"9".repeat(4300)).is_some());
    assert!(parse(&"9".repeat(4301)).is_none());
    assert!(parse(&"[".repeat(200_000)).is_none());
    assert!(parse(&format!("{}{}", "[".repeat(1000), "]".repeat(1000))).is_some());
}

#[test]
fn bytes_are_read_by_their_encoding() {
    let sixteen: Vec<u8> = "[\"ñ\"]".encode_utf16().flat_map(u16::to_le_bytes).collect();
    let found = Some(Value::List(vec![Value::Text("ñ".into())]));
    assert_eq!(parse_bytes(&sixteen), found);
    assert_eq!(parse_bytes("\u{feff}[\"ñ\"]".as_bytes()), found);
    assert_eq!(parse_bytes(b"\"\xed\xa0\x80\"").map(|one| one.to_json()).as_deref(), Some("\"\\ud800\""));
    for wrong in [&b"\xff\xfe{"[..], b"\"\xff\"", b"\"\xed\xa0\"", b""] {
        assert_eq!(parse_bytes(wrong), None);
    }
}

#[test]
fn floats_are_written_as_python_does() {
    for (value, said) in [
        (0.1 + 0.2, "0.30000000000000004"),
        (1e16, "1e+16"),
        (1.5e-5, "1.5e-05"),
        (0.0001, "0.0001"),
        (123456789012345680.0, "1.2345678901234568e+17"),
        (1e15, "1000000000000000.0"),
        (-0.0, "-0.0"),
        (1e100, "1e+100"),
    ] {
        assert_eq!(value.to_json(), said);
    }
}

#[test]
fn a_list_of_the_person_is_written_to_be_read() {
    let mut out = String::new();
    pretty(&parse(r#"{"a": ["ñ", []], "b": {}, "c\n": {"d": 1.0}}"#).unwrap(), 0, &mut out).unwrap();
    assert_eq!(out, "{\n  \"a\": [\n    \"ñ\",\n    []\n  ],\n  \"b\": {},\n  \"c\\n\": {\n    \"d\": 1.0\n  }\n}");
}

#[test]
fn pretty_refuses_expansion_without_leaving_partial_json() {
    // Small input with a long indentation before each of many leaves.
    let nested = format!("{}{}0{}", "[".repeat(500), "0,".repeat(9000), "]".repeat(500));
    let value = parse(&nested).unwrap();
    let mut out = String::from("before");
    assert!(pretty(&value, 0, &mut out).is_err());
    assert_eq!(out, "before");
}

#[test]
fn pretty_counts_utf8_and_escapes_in_object_keys() {
    let name = "ñ\n".repeat(2_000_000);
    let mut out = String::new();
    assert!(pretty(&Value::Dict(vec![(name, Value::Null)]), 0, &mut out).is_err());
    assert!(out.is_empty());
}

#[test]
fn pretty_checks_the_initial_indent_before_multiplication() {
    let mut out = String::new();
    assert!(pretty(&Value::List(vec![Value::Null]), usize::MAX, &mut out).is_err());
    assert!(out.is_empty());
}

#[test]
fn deepest_supported_list_can_still_be_printed() {
    let list = format!("{}0{}", "[".repeat(1000), "]".repeat(1000));
    let mut out = String::new();
    pretty(&parse(&list).unwrap(), 0, &mut out).unwrap();
    assert_eq!(out.chars().filter(|c| !c.is_whitespace()).collect::<String>(), list);
}
