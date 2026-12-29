//! What the system answers late is asked again, once.
use super::*;

#[test]
fn late_getconf() {
    let late = Trouble::Late("getconf took too long".into());
    let mut replies = [Err(late.clone()), Ok(12)].into_iter();
    assert_eq!(machine(|_| replies.next().unwrap()), Ok(Some(12)));
    assert_eq!(machine::<u64>(|_| Err(late.clone())), wrong(late.said()));
}
