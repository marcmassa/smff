use super::*;
#[test]
fn an_action_invalidates_completed_and_in_flight_comparisons_only_here() {
    let mut states = Comparisons::default();
    let turn = states.turn("A");
    states.publish("A".into(), turn, "old".into());
    states.changed("A");
    states.publish("A".into(), turn, "late".into());
    states.publish("B".into(), 0, "other".into());
    assert!(!states.results.contains_key("A"));
    assert_eq!(states.results["B"], "other");
    states.publish("A".into(), states.turn("A"), "new".into());
    assert_eq!(states.results["A"], "new");
}
