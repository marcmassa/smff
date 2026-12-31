use super::*;

const TEXT_OF: &str = "# Tasks\n\n## Phase 1 — One\n\n*Owns:* `rs/a/`, `docs`, `/etc/x`, the rest of `rs/{b,c}*`,\n`../out`\n\n\
    - [x] **T1** — **Reads** `a_*b` in snake_case _(R1, R2)_\n- [ ] T2 — more\n\n## Closure\n\n- [x] **T3** — ends\n- [x] **T3** — twice\n";

#[test]
fn r6_a_phase_gives_its_tasks_as_text_and_the_time_of_the_marks_that_have_one() {
    let times = ["T1", "T2", "T3"].map(|id| (id.to_string(), Some(5)));
    let spec = Spec { text: TEXT_OF.into(), times: Arc::new(times.into()) };
    let tasks = spec.tasks(1, "deduced").unwrap();
    assert_eq!((tasks.phase, tasks.of, tasks.title.as_str()), (1, 1, "Phase 1 — One"));
    let of = |text: &str, done, at| Todo { text: text.into(), done, at };
    assert_eq!(tasks.list, [of("Reads a_*b in snake_case (R1, R2)", true, Some(5)), of("more", false, None)]);
    assert_eq!(spec.tasks(2, "deduced").unwrap().list[0].at, None); // two have its name
    assert!(spec.tasks(0, "deduced").is_none() && spec.tasks(3, "deduced").is_none());
    assert_eq!(spec.owns("/none", &tasks.title), ["rs/a/", "rs/{b,c}*", "../out"]);
    assert_eq!(spec.owns("/none", "Closure"), [""; 0]);
}

#[test]
fn r6_the_newest_change_of_a_mark_says_its_time() {
    let said = "\u{0}40\n\ndiff\n--- a\n+++ b\n-- [x] T1 — a\n+- [x] T1 — said better\n-- [x] T2 — b\n+- [ ] T2 — b\n\
        \u{0}30\n\n-- [ ] T1 — a\n+- [x] T1 — a\n-- [ ] T2 — b\n+- [x] T2 — b\n\u{0}20\n\n+- [ ] T1 — a\n+- [ ] T2 — b\n+- [x] T3 — c\n";
    let expected = [("T1", Some(30)), ("T2", None), ("T3", Some(20)), (FIRST, Some(20))].map(|(id, at)| (id.to_string(), at));
    assert_eq!(times(said), Times::from(expected));
}

#[test]
fn r6_the_phase_that_a_title_says() {
    let of = |title: &str| {
        said(
            title,
            "FEAT-27",
            Some("panel-map"),
            ["FEAT-24", "FEAT-27", "M2", "checkout"].into_iter(),
            &["panel-map", "panel-read", "server"],
        )
    };
    let gives = [
        ("Phase 5a, the map", 5),
        ("FEAT-027 phase 3: the server", 3),
        ("feat-27/phase-3", 3),
        ("Fase 4: el movimiento", 4),
        ("Haz la FASE 4", 4),
        ("phase #12", 12),
        ("Implement phase 2 of panel-map in UTF-8", 2),
        ("panel-map: phase 6", 6),
        ("Phase 2: the server", 2),
    ];
    gives.iter().for_each(|(title, phase)| assert_eq!(of(title), Some(*phase), "{title}"));
    [
        "Phases 3 and 5",
        "interfase 3",
        "phase",
        "Phase one",
        "Look at 3 files",
        "",
        "Explore why phase 1 failed",
        "Review phase 2",
    ]
    .iter()
    .for_each(|title| assert_eq!(of(title), None, "{title}"));
    [
        "FEAT-024 fase 8: el fin",
        "Phase 2 of FEAT-9",
        "M3 phase 1",
        "FEAT-027 phase 3, after FEAT-024",
        "Phase 2 of panel-read",
        "Phase 2 of checkout",
        "Fase 2 de server",
    ]
    .iter()
    .for_each(|title| assert_eq!(of(title), None, "{title}"));
    assert_eq!(said("FEAT-024 fase 8: el fin", "FEAT-024", None, ["FEAT-024"].into_iter(), &[]), Some(8));
}

fn agent(session: &str, from: i64, to: Option<i64>) -> Worked {
    let task = Task { feature: Some("F-1".into()), ..Task::default() };
    let kind = Kind::Agent { task, source: Some("log"), id: from.to_string(), r#type: None };
    let span = crate::agents::Span { from, to, ended: to.map(|_| "log") };
    Worked { kind, session: session.into(), cli: "claude-code".into(), span, working: Some(to.is_none()), home: None, last: from }
}

#[test]
fn r6_a_review_has_no_phase_and_an_event_that_says_one_wins_over_the_title() {
    let log = Raw::new("/none".into(), "none".into(), 0);
    let of = |work, phase_of, from| {
        let mut one = agent("a", 10, None);
        if let Kind::Agent { task, source, .. } = &mut one.kind {
            (task.work, task.phase, *source) = (work, phase_of, from);
        }
        phase(&one, Some("Phase 2"), &log, &Named::new(&log.features))
    };
    assert_eq!(of(Some("review"), Some(1), Some("log")), None);
    assert_eq!(of(Some("spec"), None, Some("log")), None);
    assert_eq!(of(Some("build"), Some(1), Some("log")), Some((1, true)));
    assert_eq!(of(Some("fix"), Some(1), Some("deduced")), Some((1, false))); // its feature is not known, nor what the title is of
}

#[test]
fn r6_a_deduced_phase_that_two_would_have_at_once_is_of_none() {
    let two = [agent("a", 10, None), agent("a", 20, None)];
    assert_eq!(alone(&two, vec![Some((2, false)); 2]), [None, None]);
    // What a title says stays, and the other one is not known to have it. With another number, each has its own.
    assert_eq!(alone(&two, vec![Some((2, true)), Some((2, false))]), [Some((2, true)), None]);
    assert_eq!(alone(&two, vec![Some((3, true)), Some((2, false))]), [Some((3, true)), Some((2, false))]);
    // One after the other, or in another session, is not at once.
    for other in [agent("a", 5, Some(10)), agent("b", 10, None)] {
        let all = [two[0].clone(), other];
        assert_eq!(alone(&all, vec![Some((2, false)); 2]), [Some((2, false)); 2]);
    }
}
