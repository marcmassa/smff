use super::*;

/// A module comes and goes, and all that is not of it stays byte by byte, however it is written.
#[test]
fn c9_only_the_list_and_the_commands_change() {
    let spaces = "{\r\n\t\"a\" :  \"\\u00e9 é ] }\",\r\n\t\"modules\": [\"one\"],\r\n\t\"commands\": [\r\n\t\t{\"name\": \"x\"},\r\n\t\t{\"name\": \"y\"}\r\n\t],\r\n\t\"b\":[1,-2.5e3 , null]\r\n}\r\n";
    let small = r#"{"commands":[{"name":"y"}],"modules":["one"],"b":{"modules":[]}}"#;
    let shipped = parse(r#"[{"name": "x"}, {"name": "fix", "of": "é"}, {"name": "y"}]"#).unwrap();
    let shipped: Vec<&Value> = shipped.list().unwrap().iter().collect();
    let edit = |list: &[&str], take: &[&Value], add: &[&Value], text: &str| {
        let list: Vec<String> = list.iter().map(|one| one.to_string()).collect();
        Edit { list: Some(&list), take: take.to_vec(), add: add.to_vec(), shipped: shipped.clone() }.text(text).unwrap()
    };
    for (text, comes) in [
        (spaces, [r#""modules": ["one", "two"]"#, "{\"name\": \"x\"},\r\n\t\t{\"name\": \"fix\", \"of\": \"é\"},\r\n\t\t{"]),
        (small, [r#""modules":["one", "two"]"#, r#"[{"name": "fix", "of": "é"}, {"name":"y"}]"#]),
    ] {
        let with = edit(&["one", "two"], &[], &shipped[1..2], text);
        assert!(comes.iter().all(|one| with.contains(one)), "{with}");
        assert_eq!(edit(&["one"], &shipped[1..2], &[], &with), text);
    }
    let twice = r#"{"modules": [], "modules": []}"#;
    assert!(Edit { list: None, take: vec![], add: vec![], shipped }.text(twice).unwrap_err().to_string().contains("twice"));
}
