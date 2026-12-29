use super::*;

#[test]
fn r4_unknown_base_drops_even_a_record_added_after_prepare() {
    let ready = Ready {
        check: base::json::parse(r#"{"id":"one"}"#).unwrap(),
        command: vec!["true".into()],
        env: Environment::new(),
        lines: vec![],
        digest: None,
        selector: Some("{affected:cargo}".into()),
        base: None,
        seen: Mutex::default(),
    };
    let old = base::json::parse(&format!(r#"{{"commit":"{}","command":["true"],"dirty":{{}}}}"#, "a".repeat(40))).unwrap();
    let mut cache = Cache::from([("one#base".into(), old)]);
    remember(Some(&mut cache), &ready).unwrap();
    assert!(cache.is_empty());
}

#[test]
fn r8_what_prepare_read_counts_for_one_second_and_once() {
    let root = crate::test_folder("age");
    std::fs::write(root.join("one"), "new").unwrap();
    let check = base::json::parse(r#"{"id":"a","command":["true"],"paths":["one"]}"#).unwrap();
    // The marks are those of now, with the hash of other bytes: it shows if the file is read.
    let inputs = inputs::Inputs::new(&root);
    let digest = inputs.digest(&check, None).unwrap();
    let mut hashes = inputs.hashes(SystemTime::now() + Duration::from_secs(9));
    hashes.values_mut().for_each(|hash| *hash = "0".repeat(64));
    let ready = |age| Ready {
        check: check.clone(),
        command: vec!["true".into()],
        env: Environment::new(),
        lines: vec![],
        digest: digest.clone(),
        selector: None,
        base: None,
        seen: Mutex::new(Some(Box::new((Instant::now().checked_sub(Duration::from_millis(age)).unwrap(), hashes.clone())))),
    };
    let ran = |ready: &Ready| execute(ready, &root, |_, _| Ok(0)).unwrap().note;
    let (young, old) = (ready(0), ready(1000));
    assert!(ran(&young).contains("could not verify inputs"));
    assert!(young.seen.lock().unwrap().is_none());
    assert_eq!((ran(&young), ran(&old)), (String::new(), String::new()));
    std::fs::remove_dir_all(root).unwrap();
}
