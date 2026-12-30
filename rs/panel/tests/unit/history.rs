use super::*;

#[test]
fn a_digest_is_found_in_the_line_that_adds_it() {
    let one = "a".repeat(64);
    let found = |line: String| digests(line.as_bytes()).collect::<Vec<_>>();
    assert_eq!(found(format!("+ \"spec_digest\" : \"{one}\", \"spec_digest\":\"{one}\"")), [one.clone(), one.clone()]);
    assert!(found(format!("+\"spec_digest\": \"{one}b\"")).is_empty());
    assert!(found(format!("+\"spec_digest\": \"{}\"", &one[1..])).is_empty());
    assert!(found("+\"spec_digest\"".into()).is_empty());
}

#[test]
fn a_time_has_an_end() {
    assert_eq!((time_of(b"12"), time_of(b""), time_of(b"-1"), time_of(b"253402300800")), (Some(12), None, None, None));
}
