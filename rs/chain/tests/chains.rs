//! Chains of invented features, from records that are only in memory.
use base::json::{Json, Value, parse};
use chain::{Chain, Step};

mod story;
mod times;
use story::{CHECKS, Made, Story, TASKS};

/// `id state from-to source`, each time in minutes.
fn said(one: &Step) -> String {
    let at = |at: Option<i64>| at.map_or("?".into(), |at| (at / 60).to_string());
    format!("{} {} {}-{} {}", one.id, one.state, at(one.from), at(one.to), one.source.unwrap_or("none"))
}

fn steps(chain: &Chain) -> Vec<String> {
    chain.steps.iter().map(said).collect()
}

fn waits(chain: &Chain) -> Vec<String> {
    let one = |one: &chain::Wait| format!("{} {:?} {}", one.after, one.seconds.map(|at| at / 60), one.whom.unwrap_or("null"));
    chain.waits.iter().map(one).collect()
}

fn step<'a>(chain: &'a Chain, id: &str) -> &'a Step {
    chain.steps.iter().find(|one| one.id == id).unwrap_or_else(|| panic!("no {id}"))
}

fn next(chain: &Chain) -> String {
    chain.next.as_ref().map_or("none".into(), |one| format!("{} {} {}", one.what, one.who, one.command))
}

const SPEC: [&str; 4] = [
    r#"10|spec started|{}"#,
    r#"30|feature transitioned|{"from": "pending", "to": "spec_ready"}"#,
    r#"90|approval recorded|{}"#,
    r#"90|feature transitioned|{"from": "spec_ready", "to": "in_progress"}"#,
];
const PHASES: [&str; 4] = [
    r#"100|phase checked|{"phase": 1, "phases": 3, "result": "build"}"#,
    r#"130|phase checked|{"phase": 1, "phases": 3, "result": "pass"}"#,
    r#"130|phase checked|{"phase": 2, "phases": 3, "result": "build"}"#,
    r#"150|phase checked|{"phase": 2, "phases": 3, "result": "pass"}"#,
];
const REVIEWS: [&str; 4] = [
    r#"160|review started|{}"#,
    r#"170|review recorded|{"round": 1, "result": "changes"}"#,
    r#"200|review started|{}"#,
    r#"210|review recorded|{"round": 2, "result": "approve"}"#,
];
const COMMITS: &[Made] = &[
    ("m0", &[], 5, "main", None),
    ("f1", &["m0"], 120, "main", Some("m1")),
    ("f2", &["f1"], 205, "main", Some("m1")),
    ("m1", &["m0", "f2"], 211, "main", Some("m1")),
];

/// F-1 from its spec to the main line, with each record.
fn whole() -> Story {
    let story = Story {
        status: "done",
        checks: CHECKS,
        agents: vec![(1, 6060), (1, 6120)],
        commits: COMMITS,
        merges: &[("m1", 211, "f2", "feat/reader", "F-1")],
        branches: &[("main", "m1", None), ("feat/reader", "f2", Some("F-1"))],
        ..Story::default()
    };
    story.told(&SPEC).told(&PHASES).told(&REVIEWS).told(&[
        r#"140|verification started|{"run": "part", "commit": "f1", "feature": null}"#,
        r#"141|verification finished|{"run": "part", "commit": "f1", "result": "pass", "feature": null}"#,
        r#"212|verification started|{"run": "other", "commit": "c9", "feature": null}"#,
        r#"230|verification finished|{"run": "other", "commit": "c9", "result": "pass", "feature": null}"#,
        r#"230|verification started|{"run": "a", "commit": "m1", "feature": null}"#,
        r#"240|verification finished|{"run": "a", "commit": "m1", "result": "unknown", "feature": null}"#,
        r#"240|merge finished|{"commit": "m1", "result": "merged"}"#,
        r#"241|feature transitioned|{"from": "in_progress", "to": "done"}"#,
    ])
}

#[test]
fn r1_r3_a_feature_whole_has_each_step_and_each_wait() {
    let made = whole().chain();
    let all = [
        "spec done 10-30 log",
        "approval done 30-90 log",
        "phase-1 done 100-130 log",
        "phase-2 done 130-150 log",
        "review-1 done 160-170 log",
        "fix-1 done 170-200 log",
        "review-2 done 200-210 log",
        "verify done 230-240 log",
        "main done 240-240 log",
    ];
    assert_eq!(steps(&made), all);
    assert_eq!(made.steps.iter().map(|one| one.column).collect::<Vec<_>>(), (0..9).collect::<Vec<_>>());
    assert_eq!(
        waits(&made),
        ["spec Some(60) person", "approval Some(10) null", "phase-2 Some(10) null", "review-2 Some(20) turn"]
    );
    assert_eq!((made.work / 60, made.waited / 60, next(&made).as_str()), (130, 100, "none"));
    let first = step(&made, "phase-1");
    assert_eq!(
        (first.tasks, first.agents, first.checks, first.pieces[0].id.as_str()),
        (Some([2, 2]), Some(2), Some("pass"), "rs/map")
    );
    assert_eq!(step(&made, "phase-2").agents, None);
}

#[test]
fn r1_the_answer_has_its_shape_and_a_digest_of_what_it_says() {
    let (one, mut other) = (whole().chain().to_json(), whole());
    let said = parse(&one).unwrap();
    let names = |said: &Value| said.dict().unwrap().iter().map(|(name, _)| name.clone()).collect::<Vec<_>>().join(" ");
    assert_eq!(names(&said), "steps waits work waited unknown branches next digest");
    let first = &said.get("steps").unwrap().list().unwrap()[2];
    assert_eq!(names(first), "id kind n title state from to source column tasks pieces agents checks failed");
    assert_eq!(names(&said.get("waits").unwrap().list().unwrap()[0]), "after seconds for");
    assert_eq!(one, whole().chain().to_json());
    other.agents.pop();
    assert_ne!(said.get("digest"), parse(&other.chain().to_json()).unwrap().get("digest"));
}

#[test]
fn r1_without_a_log_all_is_deduced_or_not_recorded() {
    let story = Story { status: "done", spec_at: Some(4), commits: COMMITS, merges: whole().merges, ..Story::default() };
    let made = story.marked(&[("T1", 50), ("T2", 60)]).chain();
    let all = [
        "spec done 4-? deduced",
        "approval done ?-? none",
        "phase-1 done ?-60 deduced",
        "phase-2 done ?-? none",
        "review-1 unknown ?-? none",
        "verify unknown ?-? none",
        "main done 211-211 git",
    ];
    assert_eq!(steps(&made), all);
    assert_eq!((made.waits.len(), made.work, made.waited), (0, 0, 0));
}

#[test]
fn r2_a_phase_never_says_that_checks_passed_without_a_record() {
    let story = |checks| Story { checks, ..Story::default() }.told(&PHASES[..1]).marked(&[("T1", 110), ("T2", 120), ("T3", 95)]);
    let made = story(r#"[{"id": "unit"}, {"id": "all", "when": ["delivery"]}]"#).chain();
    assert_eq!((step(&made, "phase-1").checks, step(&made, "phase-2").checks), (Some("none"), Some("none")));
    let made = story(CHECKS).chain();
    assert_eq!(step(&made, "phase-1").checks, None);
    assert_eq!(said(step(&made, "phase-1")), "phase-1 done 100-120 deduced");

    // It was at work before that order: nobody knows since when.
    let late = Story::default().told(&PHASES[..1]).marked(&[("T1", 95), ("T2", 120)]).chain();
    assert_eq!(said(step(&late, "phase-1")), "phase-1 done ?-120 deduced");

    let fails = r#"125|phase checked|{"phase": 1, "phases": 3, "result": "checks_failed", "failed_checks": ["unit"]}"#;
    let made = story(CHECKS).told(&[fails]).chain();
    let first = step(&made, "phase-1");
    assert_eq!(
        (said(first).as_str(), first.checks, first.failed.as_slice()),
        ("phase-1 failed 100-? log", Some("failed"), &["unit".into()][..])
    );
    assert_eq!(next(&made), "repair agent /implement F-1");
    // Another phase was handed out: they no longer fail, and nobody wrote that they passed.
    let first = story(CHECKS).told(&[fails, PHASES[2]]).chain();
    assert_eq!((step(&first, "phase-1").state, step(&first, "phase-1").checks), ("done", None));
}

#[test]
fn r2_phases_at_the_same_time_share_a_column() {
    let at = |second: i64| {
        let mut story = Story { agents: vec![(2, second * 60)], ..Story::default() }.told(&PHASES[..1]);
        story = story.marked(&[("T1", 110), ("T2", 120), ("T3", 140)]);
        let made = story.chain();
        (step(&made, "phase-1").column, step(&made, "phase-2").column, said(step(&made, "phase-2")))
    };
    assert_eq!(at(110), (2, 2, "phase-2 done 110-140 deduced".into()));
    assert_eq!(at(119), (2, 3, "phase-2 done 119-140 deduced".into()));
}

#[test]
fn r2_a_phase_that_was_opened_again_ends_with_its_last_pass() {
    let again = [PHASES[0].replacen("100", "160", 1), PHASES[1].replacen("130", "175", 1)];
    let story = Story { tasks: TASKS.replacen("[x] **T2", "[ ] **T2", 1), ..Story::default() }.told(&PHASES).told(&[&again[0]]);
    let made = story.chain();
    assert_eq!((said(step(&made, "phase-1")).as_str(), step(&made, "phase-1").checks), ("phase-1 now 100-? log", Some("none")));
    let made = (Story::default().told(&PHASES).told(&[&again[0], &again[1]])).chain();
    assert_eq!(
        (said(step(&made, "phase-1")).as_str(), step(&made, "phase-1").checks),
        ("phase-1 done 100-175 log", Some("pass"))
    );
}

/// The phases were handed out by hand, each one to a branch, and the rounds of review were written down together.
#[test]
fn r1_r2_phases_by_hand_take_their_time_from_their_branches() {
    const LINE: &[Made] = &[
        ("m0", &[], 5, "main", None),
        ("f0", &["m0"], 91, "feat/reader", None),
        ("a1", &["f0"], 105, "feat/reader-p1", None),
        ("b1", &["f0"], 108, "feat/reader-p2a", None),
        ("j1", &["f0", "a1"], 109, "feat/reader", None),
        ("j2", &["j1", "b1"], 110, "feat/reader", None),
        ("c1", &["j2"], 140, "feat/reader-p7", None),
        ("j3", &["j2", "c1"], 141, "feat/reader", None),
        ("d1", &["j3"], 150, "feat/reader-again", None),
        ("j4", &["j3", "d1"], 151, "feat/reader", None),
    ];
    let story = Story {
        commits: LINE,
        branches: &[
            ("feat/reader", "j4", Some("F-1")),
            ("feat/reader-p1", "a1", None),
            ("feat/reader-p2a", "b1", None),
            ("feat/reader-p7", "c1", None),
        ],
        ..Story::default()
    };
    // The order for phase 2 came when its branch had ended, and T3 was marked again after the review began.
    let made = story
        .marked(&[("T1", 105), ("T2", 105), ("T3", 180)])
        .told(&SPEC)
        .told(&[r#"112|phase checked|{"phase": 2, "phases": 3, "result": "build"}"#, REVIEWS[0].replace("160", "120").as_str()])
        .told(&[
            r#"170|review recorded|{"round": 1, "result": "changes"}"#,
            r#"170|review recorded|{"round": 2, "result": "changes"}"#,
            r#"170|review recorded|{"round": 3, "result": "approve"}"#,
        ])
        .chain();
    let all = [
        "phase-1 done 91-105 deduced",
        "phase-2 done 91-108 deduced",
        "review-1 done 120-? log",
        "fix-1 done ?-140 deduced",
        "review-2 done ?-? none",
        "fix-2 done ?-150 deduced",
        "review-3 done ?-170 log",
    ];
    assert_eq!(steps(&made)[2..9], all);
    assert_eq!(made.steps[2].column, made.steps[3].column);
    assert_eq!(waits(&made)[1..], ["phase-2 Some(12) null"]);
}

#[test]
fn r4_the_branches_of_a_feature_are_its_own_and_not_those_of_another() {
    const LINE: &[Made] = &[
        ("m0", &[], 5, "main", None),
        ("f1", &["m0"], 10, "feat/reader", None),
        ("x1", &["f1"], 11, "fix/joined", None),
        ("f2", &["f1", "x1"], 12, "feat/reader", None),
        ("c1", &["f2"], 13, "try", None),
        ("c2", &["c1"], 14, "try-more", None),
        ("z1", &["f2"], 15, "fix/apart", None),
        ("w1", &["f1"], 16, "feat/writer", None),
        ("n1", &["m0"], 17, "idea", None),
    ];
    let story = Story {
        commits: LINE,
        branches: &[
            ("main", "m0", None),
            ("feat/reader", "f2", Some("F-1")),
            ("fix/joined", "x1", None),
            ("try", "c1", None),
            ("try-more", "c2", None),
            ("fix/apart", "z1", None),
            ("feat/writer", "w1", Some("F-2")),
            ("idea", "n1", None),
            ("at-main", "m0", None),
        ],
        ..Story::default()
    };
    assert_eq!(story.chain().branches, ["feat/reader", "fix/joined", "try", "try-more"]);
    // f1 is of two features: what begins there is of neither.
    let shared = Story {
        branches: &[("feat/reader", "f1", Some("F-1")), ("feat/writer", "w1", Some("F-2")), ("both", "x1", None)],
        ..story
    };
    assert_eq!(shared.chain().branches, ["feat/reader"]);
}

#[test]
fn r4_a_merge_of_its_spec_or_of_a_later_fix_is_not_its_entry_in_the_main_line() {
    let mut story = whole();
    story.merges =
        &[("m0", 80, "s1", "spec/reader", "F-1"), ("m1", 211, "f2", "feat/reader", "F-1"), ("m2", 300, "z1", "fix/dense", "F-1")];
    assert_eq!(said(story.chain().steps.last().unwrap()), "main done 240-240 log");
}

#[test]
fn r1_a_merge_whose_text_names_no_feature_is_known_by_the_log() {
    let mut story = whole().told(&[r#"250|merge finished|{"commit": "m3", "result": "merged", "feature": null}"#]);
    story.merges = &[("m1", 211, "f2", "", ""), ("m3", 250, "z1", "", "")];
    assert_eq!(said(story.chain().steps.last().unwrap()), "main done 240-240 log");
}

#[test]
fn r6_what_comes_next_is_the_first_step_without_an_end() {
    let of = |status, approved, tasks: &str, events: &[&str]| {
        let story = Story { status, approved, tasks: tasks.into(), ..Story::default() };
        next(&story.told(&[r#"1|verification started|{"run": "z", "commit": "c9", "feature": null}"#]).told(events).chain())
    };
    let open = TASKS.replacen("[x] **T3", "[ ] **T3", 1);
    let (approved, changes) = ([REVIEWS[2], REVIEWS[3]], &REVIEWS[..2]);
    let all = [
        (of("pending", false, "", &[]), "spec agent /spec F-1"),
        (of("spec_ready", false, &open, &SPEC[..2]), "approve person /approve F-1"),
        (of("spec_ready", true, &open, &SPEC[..3]), "start person /approve F-1"),
        (of("in_progress", true, &open, &SPEC), "build agent /implement F-1"),
        (of("in_progress", true, TASKS, &SPEC), "review agent /done F-1"),
        (of("in_progress", true, TASKS, changes), "correct agent /done F-1"),
        (of("in_progress", true, TASKS, &approved), "verify agent /done F-1"),
        (of("done", true, TASKS, &SPEC), "none"),
        (of("cancelled", true, &open, &SPEC), "none"),
        (of("someday", false, "", &[]), "none"),
    ];
    for (found, wanted) in all {
        assert_eq!(found, wanted);
    }
    assert!(
        of("blocked", true, &open, &SPEC)
            .starts_with("unblock person ./.agents/bootstrap.sh workflow-transition --feature-id F-1")
    );
}

#[test]
fn r3_a_wait_that_goes_on_has_no_seconds() {
    let asks = Story { status: "spec_ready", approved: false, ..Story::default() }.told(&SPEC[..2]);
    assert_eq!(
        (waits(&asks.chain()), said(step(&asks.chain(), "approval")).as_str()),
        (vec!["spec None person".to_owned()], "approval now 30-? log")
    );

    let queued =
        Story { queued: &["feat/reader"], commits: COMMITS, branches: &[("feat/reader", "f2", Some("F-1"))], ..Story::default() };
    assert_eq!(waits(&queued.told(&REVIEWS).chain()), ["review-2 None turn"]);
}

#[test]
fn r3_nobody_worked_only_where_the_log_tells_who_works() {
    let turn =
        |from, to| [format!(r#"{from}|turn started|{{"session": "s"}}"#), format!(r#"{to}|turn finished|{{"session": "s"}}"#)];
    let between = |turns: &[String]| {
        let story = Story::default().told(&turns.iter().map(String::as_str).collect::<Vec<_>>());
        waits(&story.told(&SPEC).told(&PHASES[..1]).chain())[1].clone()
    };
    assert_eq!(between(&turn(1, 90)), "approval Some(10) nobody");
    assert_eq!(between(&turn(1, 95)), "approval Some(10) null");
    assert_eq!(between(&turn(97, 99)), "approval Some(10) null");
}

#[test]
fn r1_a_verification_that_failed_and_one_that_was_cut_are_not_done() {
    let start =
        |run: &str, at: i64| format!(r#"{at}|verification started|{{"run": "{run}", "commit": "refused", "feature": null}}"#);
    let mut story = Story { commits: COMMITS, merges: whole().merges, ..Story::default() }.told(&PHASES).told(&REVIEWS);
    story.commits = &[("m0", &[], 5, "main", None), ("f2", &["m0"], 205, "feat/reader", None)];
    (story.merges, story.branches) = (&[], &[("feat/reader", "f2", Some("F-1"))]);
    let fail = r#"230|verification finished|{"run": "a", "commit": "refused", "result": "fail", "feature": null}"#;
    let mut story = story.told(&[&start("a", 220), fail, &start("b", 240)]);
    assert_eq!(steps(&story.chain())[7..], ["verify-1 failed 220-230 log", "verify-2 unknown 240-? log", "main todo ?-? none"]);
    story.running = &["b"];
    assert_eq!((step(&story.chain(), "verify-2").state, next(&story.chain()).as_str()), ("now", "verify agent /done F-1"));
}

#[test]
fn r1_above_sixty_steps_what_ended_is_one_that_opens() {
    let phase = |n: usize| format!("## Phase {n} — P\n- [{}] **T{n}** — t\n", if n == 70 { ' ' } else { 'x' });
    let tasks: String = (1..=70).map(phase).collect();
    let mut story = Story { tasks, ..Story::default() }.told(&SPEC);
    for n in 1..=70 {
        story = story.told(&[&format!(r#"{}|phase checked|{{"phase": {n}, "phases": 70, "result": "build"}}"#, 100 + 10 * n)]);
        story.marks.insert(format!("T{n}"), (n < 70).then_some((105 + 10 * n as i64) * 60));
    }
    let made = story.chain();
    assert_eq!(steps(&made)[2..4], ["phase-all done 110-795 deduced", "phase-70 now 800-? log"]);
    let all = &made.steps[2];
    assert_eq!((all.inside.len(), all.tasks, all.column, made.steps[3].column), (69, Some([69, 69]), 2, 3));
    assert_eq!(waits(&made), ["spec Some(60) person", "approval Some(20) null", "phase-all Some(5) null"]);
    // What is no longer drawn is still counted.
    assert_eq!((made.work / 60, made.waited / 60), (20 + 69 * 5, 60 + 20 + 69 * 5));
}
