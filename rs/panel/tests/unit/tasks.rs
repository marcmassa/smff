use super::*;

#[test]
fn a_task_is_known_in_each_form_that_a_person_writes() {
    for (said, found) in [
        ("- [x] **T1** — Store it", Some((true, "Store it"))),
        ("> > 1. [ ] T1.2: read", Some((false, "read"))),
        ("[] __T3__", Some((false, ""))),
        ("- [X] T4 - ", Some((true, ""))),
        ("- [xx] T1", None),
        ("- [x] Tx", None),
        ("[]] T1 a", Some((false, "a"))),
        ("- T1", None),
    ] {
        assert_eq!(task(said), found.map(|(done, text)| (done, text.to_string())), "{said}");
    }
}

#[test]
fn the_phases_tell_what_builds_from_what_closes() {
    let found = phases(
        "- [ ] T0 loose\n# A\n- [x] T1 a\n- [ ] T2 run it, ./check.sh\n## Phase 3 — Closure\n- [ ] T3 b\n## Closures\n- [ ] T4 b\n## Delivery of mail\n- [ ] T5 c\n## Delivery\n- [ ] T6 d",
    );
    let counts: Vec<_> = found.iter().map(|one| (one.title.as_str(), one.tasks, one.done, one.open, one.closing)).collect();
    let last = [("Closures", 1, 0, 1, 0), ("Delivery of mail", 1, 0, 1, 0), ("Delivery", 1, 0, 0, 1)];
    assert_eq!(counts[..3], [("Tasks", 1, 0, 1, 0), ("A", 2, 1, 0, 1), ("Phase 3 — Closure", 1, 0, 0, 1)]);
    assert_eq!(counts[3..], last);
    assert!(asks_to_close("Ejecuta ./check.sh") && !asks_to_close("run. ./check.sh") && !asks_to_close("prune ./check.sh"));
}

#[test]
fn requirements_begin_a_line() {
    let found = requirements("### R1 — a\n- **R2**: b\n**R3** **c\n R4\nR5 x\n#R6\n####### R7\nR10000 —\n* R8.\nR1");
    assert_eq!(found, [1, 2, 3, 4, 8]);
}

#[test]
fn a_requirement_is_tested_when_its_item_names_a_test() {
    for (said, found) in [
        ("- R1, R2 → `test_a`", vec![1, 2]),
        ("- R1–R3: x::y; R5 → words", vec![1, 2, 3]),
        ("- R1 → words\n  that go on in tests/a.sh", vec![1]),
        ("- R1 → latest_x", vec![]),
        ("| R1 | ReadTests |", vec![1]),
        ("| R1 | Tests |", vec![]),
        ("R1 / R4 ReadTests", vec![1, 4]),
        ("R1a test_a", vec![]),
        ("- a R1 test_a", vec![]),
        ("- R1-R3-R9 a.test.ts", vec![1, 2, 3, 9]),
    ] {
        assert_eq!(tested(said).into_iter().collect::<Vec<_>>(), found, "{said}");
    }
    assert_eq!(tested("R1–R99999999999999999999999 test_a").len(), 201);
}
