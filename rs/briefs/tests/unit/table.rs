use std::collections::BTreeSet;

use super::*;

fn found(all: &[(u64, &str)]) -> BTreeMap<u64, Vec<String>> {
    all.iter().map(|(one, test)| (*one, vec![test.to_string()])).collect()
}

fn again(log: &str, numbers: &[u64], tests: &[(u64, &str)]) -> String {
    let old = Old::of(log);
    old.replaced(log, &new(numbers, &found(tests), &old, &BTreeSet::new()))
}

// B6 of its contract: what a person wrote is not lost, wherever it is in the section, and a second time changes nothing.
#[test]
fn r3_what_a_person_wrote_in_the_section_stays() {
    let log = format!(
        "# Log\nmine\n\n{SECTION}\n\n{}\n{}\n\n| R | Tests |\n|---|---|\n| R1 | `a::old`<br>`a::R1 `x` y` |\n| R2 | by hand |\n| **R3** | `a::r3_x`<br>and seen on a phone |\n| R9 | gone, but seen |\n\nA note.\n\n| Case | Seen |\n|---|---|\n| night | yes |\n\n## After\nkept\n",
        ABOUT[0], ABOUT[1]
    );
    let said = again(&log, &[1, 2, 3, 4], &[(1, "a::R1 'x' y"), (3, "a::r3_y")]);
    // `a::old` has no number, so a person wrote it.
    let rows = "| R1 | `a::R1 'x' y`<br>`a::old` |\n| R2 | by hand |\n| R3 | `a::r3_y`<br>and seen on a phone |\n| R4 | — |\n| R9 | gone, but seen |\n";
    assert!(said.contains(rows), "{said}");
    assert!(said.starts_with("# Log\nmine\n\n## Trace"));
    assert!(said.ends_with("\n\nA note.\n\n| Case | Seen |\n|---|---|\n| night | yes |\n\n## After\nkept\n"), "{said}");
    assert_eq!(again(&said, &[1, 2, 3, 4], &[(1, "a::R1 'x' y"), (3, "a::r3_y")]), said);
}

#[test]
fn r3_a_table_of_a_person_in_another_section_is_seen() {
    assert_eq!(
        elsewhere("# Log\n## Mine\n| R | T |\n|---|---|\n| R1 | `a::b`, `c` |\n| R2 | seen |\n"),
        Some(("Mine".into(), 3))
    );
    assert_eq!(elsewhere("# Log\n| Case | T |\n"), None);
}
