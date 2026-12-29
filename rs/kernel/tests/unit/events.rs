use super::*;

#[test]
fn the_table_keeps_input_order_and_only_fields_of_this_event() {
    let log = [
        ("tree".into(), Value::Null),
        ("feature".into(), Value::Text("F-1".into())),
        ("tests".into(), Value::Bool(true)),
        ("seconds".into(), Value::Float(f64::NAN)),
        ("result".into(), Value::Text("pass".into())),
    ];
    assert_eq!(known("tests finished", &log).unwrap(), log[..2]);
    assert_eq!(known("spec checked", &[]), Some(vec![]));
    assert_eq!(known("unknown", &log), None);
}

#[test]
fn moments_check_spelling_and_not_the_calendar() {
    for (text, valid) in [("0000-99-42T90:90:90Z", true), ("2025-12-01T10:20:30Z\n", false), ("٢٠٢٥-12-01T10:20:30Z", false)]
    {
        assert_eq!(Kind::Moment.holds(&Value::Text(text.into())), valid);
    }
}

#[test]
fn broken_listeners_do_not_keep_the_next_one_from_hearing() {
    use crate::optional::{Catalogue, Module};
    use std::cell::RefCell;

    struct Recorder<'a>(&'static str, &'a RefCell<Vec<String>>);
    impl Listener for Recorder<'_> {
        fn place(&self) -> (&'static str, &'static str) {
            ("installed", self.0)
        }

        fn receive(&self, _: &Path, _: &str, properties: Option<&Fields>, log: Option<&Fields>) -> Found<()> {
            self.1.borrow_mut().push(format!("{} {:?} {:?}", self.0, properties, log));
            match self.0 {
                "panic" => panic!("a bad listener"),
                "error" => base::error::wrong("no"),
                _ => Ok(()),
            }
        }
    }

    let heard = RefCell::new(Vec::new());
    let listeners: &[&dyn Listener] =
        &[&Recorder("later", &heard), &Recorder("panic", &heard), &Recorder("error", &heard), &Recorder("extra", &heard)];
    let catalogue = Catalogue {
        modules: vec![
            Module {
                name: "installed".into(),
                listeners: ["error", "missing", "panic", "later"].map(String::from).to_vec(),
                ..Module::default()
            },
            Module { name: "absent".into(), listeners: vec!["later".into()], ..Module::default() },
        ],
        ..Catalogue::default()
    };
    let root = Path::new(".");
    let details = [("ignored".to_owned(), Value::Int(3))];
    tell(root, "spec started", Some(&details), Some(&details), listeners, &catalogue, |_, name| Ok(name == "installed"));
    assert_eq!(heard.take(), ["error", "panic", "later"].map(|name| format!(r#"{name} Some([("ignored", Int(3))]) Some([])"#)));
    tell(root, "else", None, Some(&details), listeners, &catalogue, |_, _| Ok(false));
    assert!(heard.take().is_empty());
    tell(root, "else", None, Some(&details), listeners, &catalogue, |_, name| {
        if name == "absent" { base::error::wrong("broken") } else { Ok(true) }
    });
    assert!(heard.take().is_empty());
}
