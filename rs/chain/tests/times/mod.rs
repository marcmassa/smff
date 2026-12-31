//! The entry in the main line, and where the time of a feature goes.
use crate::story::{Joined, Story, TASKS};
use crate::{COMMITS, PHASES, SPEC, said, step, steps, waits, whole};

#[test]
fn r1_the_merge_of_a_spec_that_the_log_gives_to_the_feature_is_not_its_entry() {
    let of = |merges, spec: &str| {
        let story = Story { status: "done", commits: COMMITS, merges, branches: whole().branches, ..Story::default() };
        said(story.told(&SPEC).told(&PHASES).told(&[spec]).chain().steps.last().unwrap())
    };
    const WORK: Joined = ("m1", 211, "f2", "feat/reader", "F-1");
    const SPECS: [Joined; 2] = [("s1", 95, "s0", "spec/reader", "F-1"), ("s1", 300, "s0", "spec/reader", "F-1")];
    let before = r#"95|merge finished|{"commit": "s1", "result": "merged"}"#;
    assert_eq!(of(const { &[SPECS[0], WORK] }, before), "main done 211-211 git");
    let after = r#"300|merge finished|{"commit": "s1", "result": "merged"}"#;
    assert_eq!(of(const { &[WORK, SPECS[1]] }, after), "main done 211-211 git");
}

#[test]
fn r3_the_time_that_no_record_explains_is_said_apart() {
    let story = Story { status: "done", ..Story::default() }.told(&SPEC).told(&[r#"400|feature transitioned|{"to": "done"}"#]);
    let made = story.marked(&[("T1", 200), ("T2", 200), ("T3", 300)]).chain();
    assert_eq!([made.work, made.waited, made.unknown].map(|one| one / 60), [20, 60, 310]);
}

#[test]
fn r3_a_step_that_goes_on_counts_up_to_the_last_record() {
    let tasks = TASKS.replace("[x] **T3", "[ ] **T3").replace("[x] **T2", "[ ] **T2");
    let story = Story { tasks, agents: vec![(2, 140 * 60)], ..Story::default() }.told(&SPEC).told(&PHASES[..1]);
    let made = story.chain();
    assert_eq!(steps(&made)[2..4], ["phase-1 now 100-? log", "phase-2 now 140-? deduced"]);
    assert_eq!([made.work, made.waited, made.unknown].map(|one| one / 60), [20 + 40, 60 + 10, 0]);
}

#[test]
fn r3_a_wait_begins_when_the_last_of_all_the_earlier_steps_ended() {
    let tasks = TASKS.replace("## Closure", "## Phase 3 — Tells\n- [x] **T5** — five\n\n## Closure");
    let story = Story { tasks, agents: vec![(3, 220 * 60)], ..Story::default() }.told(&PHASES[..1]);
    let made = story.marked(&[("T1", 200), ("T2", 200), ("T3", 150), ("T5", 230)]).chain();
    assert_eq!(
        steps(&made)[2..5],
        ["phase-1 done 100-200 deduced", "phase-2 done ?-150 deduced", "phase-3 done 220-230 deduced"]
    );
    assert_eq!(waits(&made), ["phase-1 Some(20) null"]);
    assert_eq!([made.work, made.waited, made.unknown].map(|one| one / 60), [110, 20, 0]);
}

#[test]
fn r3_work_during_an_approval_is_counted_once() {
    let story = Story { agents: vec![(1, 50 * 60)], ..Story::default() }.told(&SPEC);
    let made = story.marked(&[("T1", 120), ("T2", 120)]).chain();
    assert_eq!(waits(&made), ["spec Some(60) person"]);
    assert_eq!([made.work, made.waited, made.unknown].map(|one| one / 60), [20 + 70, 20, 0]);
}

#[test]
fn r3_what_waited_until_an_approval_waited_for_a_person() {
    let story = Story { agents: vec![(1, 40 * 60), (2, 90 * 60)], ..Story::default() }.told(&SPEC[2..]);
    let made = story.marked(&[("T1", 60), ("T2", 60), ("T3", 100)]).chain();
    assert_eq!(waits(&made), ["phase-1 Some(30) person"]);
}

#[test]
fn r2_a_recorded_pass_is_said_though_the_project_declares_no_check_today() {
    let made = Story { checks: "[]", ..Story::default() }.told(&PHASES[..2]).chain();
    assert_eq!((step(&made, "phase-1").checks, step(&made, "phase-2").checks), (Some("pass"), Some("none")));
}
