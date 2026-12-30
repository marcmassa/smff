use super::*;
use crate::place::tests::Folder;

#[test]
fn r12_only_who_verifies_is_taken_as_a_verification_by_its_words() {
    let at = Folder::new("words ñ");
    let digest = "a".repeat(64);
    for name in [".agents/lib/verify.py", ".agents/lib/orders.py", &format!("a store/{digest}")] {
        std::fs::create_dir_all(at.0.join(name).parent().unwrap()).unwrap();
        std::fs::write(at.0.join(name), "").unwrap();
    }
    let home = at.0.to_str().unwrap();
    let program = format!("{home}/a store/{digest}");
    let launched = format!("/bin/bash -pc \nfor file{LAUNCHED}");
    for said in [
        format!("/usr/bin/python3.9 {home}/.agents/lib/verify.py --root {home} --drain"),
        format!("{program} verify --root {home} --drain"),
        format!("{program} verify --root {home} --queue --start"),
        format!("{launched} {program} {home}"),
        format!("{launched}0a1b {program} {home}"),
        format!("{program} check-worker setsid {launched} {program} {home}"),
    ] {
        assert_eq!(verifies(&said).and_then(|found| found.last().cloned()), Some(at.0.clone()), "{said}");
    }
    for said in [
        format!("/bin/sh /usr/bin/python3 {home}/.agents/lib/verify.py --root {home} --drain more"),
        format!("/bin/sh {home}/.agents/lib/verify.py --root {home} --drain"),
        format!("/usr/bin/python3 {home}/lib/verify.py --root {home} --drain"),
        format!("/usr/bin/python3 /gone/.agents/lib/verify.py --root {home} --drain"),
        format!("/gone/{digest} verify --root {home} --drain"),
        format!("{home}/.agents/lib/orders.py verify --root {home} --drain"),
        format!("{program} verify --root {home} --queue 0a1b"),
        format!("/bin/bash -pc \nsleep 60\n verify  {program} {home}"),
        format!("{launched}more {program} {home}"),
        format!("{launched} /gone/{digest} {home}"),
    ] {
        assert_eq!(verifies(&said), None, "{said}");
    }
}
