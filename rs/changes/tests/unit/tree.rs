use super::*;

#[test]
fn r9_the_names_of_secrets() {
    let is = |name: &str| secret(&Name::new(name).unwrap());
    let yes =
        [".env", "web/.env.local", ".ENV", "a.pem", "k/id_rsa", "id_ed25519_work", "credentials.json", ".npmrc", "x.keystore"];
    let no = [".env.example", "id_rsa.pub", "id_generator.py", ".env/x", "environment", ".key", "credentials.py", "a.pem.sample"];
    assert_eq!(yes.map(is), [true; 9]);
    assert_eq!(no.map(is), [false; 8]);
}

#[test]
fn r3_the_index_is_read_whole_or_it_is_said() {
    let one =
        b"H 100644 aa 0\ta\n\tb\0  ctime: 1:2\n  mtime: 3:4\n  dev: 5\tino: 6\n  uid: 7\tgid: 8\n  size: 9\tflags: 20004000\n";
    let two =
        [&one[..], b"S 100755 bb 2\tc\0  ctime: 0:0\n  mtime: 0:0\n  dev: 0\tino: 0\n  uid: 0\tgid: 0\n  size: 0\tflags: 0\n"]
            .concat();
    let found = noted(&two).unwrap();
    assert_eq!(found[&Name::new("a\n\tb").unwrap()].marks, [1, 2, 3, 4, 9]);
    assert!(found[&Name::new("a\n\tb").unwrap()].empty);
    let other = &found[&Name::new("c").unwrap()];
    assert!(other.left_out() && !other.is(Some(&("100755".into(), "bb".into()))));
    for cut in [&two[..one.len() + 9], &two[..two.len() - 1], &two[1..]] {
        assert!(noted(cut).is_err());
    }
}

#[test]
fn a_folder_has_only_what_begins_with_its_whole_name() {
    assert!(within("a/b", "a") && within("a", "a") && !within("ab", "a"));
}

#[test]
fn r3_each_mark_of_a_file_counts() {
    let (folder, name) = (Path::new(env!("CARGO_MANIFEST_DIR")), Name::new("Cargo.toml").unwrap());
    let said = std::fs::metadata(folder.join("Cargo.toml")).unwrap();
    let marks = [said.ctime(), said.ctime_nsec(), said.mtime(), said.mtime_nsec(), said.size() as i64].map(|one| one as u32);
    let differs = |marks| {
        let (blob, stage) = (("100644".into(), "a".into()), "0".into());
        super::differs(folder, &[(name.clone(), Noted { tag: 'H', blob, stage, marks, empty: false })].into(), &name).unwrap()
    };
    assert!(!differs(marks));
    for at in 0..5 {
        let mut other = marks;
        other[at] ^= 1;
        assert!(differs(other));
    }
}

#[test]
fn r3_each_file_has_its_answer_or_it_is_said() {
    let names = ["a", "b"].map(|name| Name::new(name).unwrap()).into();
    let found = attributes(b"a\0filter\0x\0b\0filter\0unset\0", &names).unwrap();
    assert_eq!(found.into_values().collect::<Vec<_>>(), ["x", "unset"]);
    for said in [&b"a\0filter\0x\0"[..], b"a\0filter\0x\0c\0filter\0y\0"] {
        assert!(attributes(said, &names).is_err());
    }
}
