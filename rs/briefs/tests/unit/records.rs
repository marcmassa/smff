use std::sync::mpsc::channel;
use std::time::Duration;

use base::error::Trouble;

use super::timely;

#[test]
fn r7_a_git_that_does_not_answer_is_an_error() {
    let (open, wait) = channel::<()>();
    let late = timely(Duration::from_millis(20), move || Ok(wait.recv().is_ok()));
    assert!(matches!(late, Err(Trouble::Late(_))));
    drop(open);
    assert_eq!(timely(Duration::from_secs(60), || Ok(1)), Ok(1));
}
