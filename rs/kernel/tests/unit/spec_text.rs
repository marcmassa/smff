use super::*;

#[test]
fn r3_boxes_and_quotes() {
    validate_tasks(">> 2) [X] **T1.2**\r\n[x]T3\u{85}[X]T١٤\n[z](a)<!-- note -->").unwrap();
    validate_tasks("T1.\n[x] T<!-- ok -->1").unwrap();
    for (text, why) in [
        ("# Tasks", "no required tasks found"),
        ("- [ ] T3\n>[] T2.1\n+[~] T1", "unfinished required tasks: T3, T2.1, T1"),
        ("[x] T2\n[x] T2.4z", "duplicate task identifier: T2"),
        ("[x] T2\n[x] T2.4", ""),
        ("   > + __T٣.2__–bad", "task declaration has no checkbox: + __T٣.2__–bad"),
        ("[x] T9_label", "malformed task declaration: [x] T9_label"),
        ("[x] __T1__", "malformed task declaration: [x] __T1__"),
        ("[x] broken\n<!-- T2", "task declarations must not be hidden in HTML comments"),
        ("<!--\n[] -->", "task declarations must not be hidden in HTML comments"),
    ] {
        assert_eq!(validate_tasks(text).err().map(|e| e.to_string()).unwrap_or_default(), why, "{text}");
    }
}
