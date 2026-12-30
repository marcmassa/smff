use super::*;
use crate::judge;

#[test]
fn r3_only_state_names_are_exempt() {
    assert!(only_state_paths(["progress/", "progress/work/x", "feature_list.json"]));
    for name in ["progress", "progression/x", "progress\n/file", "feature_list.json/child", "feature_list.json\u{200b}"] {
        assert!(!only_state_paths([name]));
    }
}

#[test]
fn r3_object_id_dollar_accepts_one_terminal_lf_only_for_the_match() {
    let check = |text| require_commit(Path::new("/"), &Value::Text(text), "head").unwrap_err().to_string();
    let id = "a".repeat(40);
    assert_eq!(check(format!("{id}\n")), "workflow revision checks require a Git repository");
    assert_eq!(check(format!("{id}\n\n")), "head must be a full Git object id");
}

#[test]
fn r5_only_the_program_that_the_project_asks_for_judges_it() {
    let root = std::env::temp_dir().join(format!("judge of-{}", std::process::id()));
    let (own, put) = ("a".repeat(64), |name: &str, text: &str| {
        let file = root.join(name);
        std::fs::create_dir_all(file.parent().unwrap()).unwrap();
        std::fs::write(file, text).unwrap();
    });
    put(".agents/program/source", &format!("{own}\n"));
    put("rs/smff/Cargo.toml", "");
    let judge = judge::of(&root, &own).unwrap();
    assert_eq!((judge.root(), judge.program(), judge.kind()), (root.as_path(), own.as_str(), judge::Kind::Commit));
    for other in ["b".repeat(64), String::new(), own.to_uppercase(), format!("{own}\n"), own[..63].into()] {
        let why = judge::of(&root, &other).unwrap_err();
        for part in [&format!("needs the program {own}"), "judge of-", "./rs/build.sh"] {
            assert!(why.said().contains(part), "{other:?}: {why}");
        }
    }
    std::fs::remove_dir_all(root).unwrap();
}
