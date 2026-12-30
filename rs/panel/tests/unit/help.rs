use super::*;

#[test]
fn a_cli_that_did_not_answer_is_asked_again() {
    let print = Print::of(&std::env::current_exe().unwrap()).ok();
    let now = Instant::now();
    let known = |silent| Known { print: print.clone(), said: Value::Null, silent };
    assert!(known(None).holds(&print, now + PAUSE * 9));
    assert!(known(Some(now)).holds(&print, now + PAUSE / 2));
    assert!(!known(Some(now)).holds(&print, now + PAUSE));
    assert!(!known(None).holds(&None, now));
}
