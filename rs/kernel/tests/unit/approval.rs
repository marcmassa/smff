use super::*;

#[test]
fn r3_framed_bytes_and_task_marks() {
    assert_eq!(spec_digest(b"ab", b"c\n"), "74572bd14bf730e85bbaed8fcefcd3cc38c4654c0d64d8f4e971f35abafbb1f5");
    assert_ne!(spec_digest(b"a", b"bc\n"), spec_digest(b"ab", b"c\n"));
    let digest = task_structure_digest(b"1. [x] T2\r\n[] T3\n[a](url)\n");
    assert_eq!(digest, "0a9fe621ebbfeb14cbd15596a55021878469fcbf2e0f7ca49cb2802cbc6bdadd");
    assert_eq!(digest, task_structure_digest(b"1. [\xff] T2\r\n[ ] T3\n[a](url)\n"));
    assert_ne!(digest, task_structure_digest(b"1. [ ] T2\r\n[ ] T3\n[b](url)\n"));
    assert_ne!(task_structure_digest(b"[\xc2\xa3]"), task_structure_digest(b"[x]"));
}

#[test]
fn r3_reads_spec_in_order() {
    let dir = std::env::temp_dir().join(format!("spec-{}", std::process::id()));
    std::fs::create_dir(&dir).unwrap();
    std::fs::write(dir.join("requirements.md"), b"r").unwrap();
    std::fs::write(dir.join("design.md"), b"d").unwrap();
    let digest = digest_from_spec_dir(&dir);
    std::fs::remove_dir_all(&dir).unwrap();
    assert_eq!(digest.unwrap(), spec_digest(b"r", b"d"));
    assert!(digest_from_spec_dir(&dir).unwrap_err().said().contains("requirements.md"));
}
