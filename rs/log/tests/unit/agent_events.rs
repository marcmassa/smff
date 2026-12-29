use std::process::Command;

use super::*;

const CHILD: &str = "agent_events::tests::r8_a_panic_in_a_process_of_its_own";

/// Only the next test runs it: it leaves its process without words for a panic.
#[test]
#[ignore]
fn r8_a_panic_in_a_process_of_its_own() {
    in_time(|_| panic!("a secret of the session"));
}

#[test]
fn r8_a_panic_says_nothing() {
    let mut child = Command::new(std::env::current_exe().unwrap());
    let child = child.args(["--exact", CHILD, "--ignored", "--nocapture"]).output().unwrap();
    let said = String::from_utf8_lossy(&child.stdout).into_owned() + &String::from_utf8_lossy(&child.stderr);
    assert!(child.status.success() && said.contains("1 passed"), "{said}");
    assert!(!said.contains("secret") && !said.contains("panicked"), "{said}");
}
