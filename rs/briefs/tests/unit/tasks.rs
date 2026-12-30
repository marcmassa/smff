//! R3: what the texts of a spec say, in the forms that `briefs.md` names.
use super::*;

const TASKS: &str = "\
# Tasks
## Phase 1 — Data (light)
- [x] **T1** — Table _(R1)_
> 2. [ ] T1.2: Its limits, R2–R4
* [-] __T2__ - Half made
## Phase 2 — Screens
- [ ] **T3** — Change how ./check.sh reports R9
- [ ] T4 — Run the tests and ./check.sh
- [] T5 — Not a mark of anybody
- [ ] A task without a number
## Closure
- [ ] T6 — Whatever it asks
";

#[test]
fn r3_tasks_are_read_in_every_form_and_none_is_lost() {
    let found = phases(TASKS);
    let said: Vec<_> = found
        .iter()
        .map(|phase| {
            let tasks = phase.tasks.iter().map(|task| (task.id.as_str(), task.done, phase.delivers(task)));
            (phase.title.as_str(), tasks.collect::<Vec<_>>())
        })
        .collect();
    assert_eq!(
        said,
        [
            ("Phase 1 — Data (light)", vec![("T1", true, false), ("T1.2", false, false), ("T2", false, false)]),
            ("Phase 2 — Screens", vec![("T3", false, false), ("T4", false, true), ("T5", false, false)]),
            ("Closure", vec![("T6", false, true)]),
        ]
    );
    assert_eq!(found[0].tasks[1].text, "Its limits, R2–R4");
}

// Work that only names the words of the closing was given to nobody.
#[test]
fn r3_only_the_forms_of_the_templates_are_of_the_closing() {
    let of = |text: &str| {
        let found = phases(&format!("## Phase 1\n- [ ] **T1** — {text}\n"));
        found[0].delivers(&found[0].tasks[0])
    };
    for text in [
        "Document traceability `R<n> ↔ test` in `progress/impl_<feature>.md`",
        "Documentar trazabilidad `R<n> ↔ test` en `progress/impl_x.md`",
        "Hand over to the independent review (`./.agents/bootstrap.sh review-brief`), with the security lens, and resolve its findings",
        "Run `./.agents/bootstrap.sh workflow-transition --feature-id \"F\" --target done`",
        "Log the summary in `progress/progress.md`",
        "Añadir entrada fechada en `progress/progress.md` con: x",
        "Re-render adapters with `./.agents/bootstrap.sh --all` and run `./check.sh` until it exits 0",
    ] {
        assert!(of(text), "{text}");
    }
    for text in [
        "Screen of traceability of a lot _(R1)_",
        "Pantalla de trazabilidad",
        "Document traceability of the lots in the help",
        "Refuse a workflow-transition without a proof",
        "`review-brief` names the lens",
        "Read `progress/progress.md` from the end",
        "A person can run ./check.sh from the panel",
        "Run the migration. The panel shows what ./check.sh said",
    ] {
        assert!(!of(text), "{text}");
    }
}

#[test]
fn r3_requirements_are_cited_and_defined() {
    assert_eq!(cited("R1, R3–R5 and (R9); not XR7, R8b or R").into_iter().collect::<Vec<_>>(), [1, 3, 4, 5, 9]);
    assert_eq!(cited("R1-R99999999999999999999999").len(), 201);
    let found = requirements("### R1 — One\n- text\n## Other\nlost\n- **R2**: two\nR3 is only named\n**A group**\nlost\nR4\n");
    let said: Vec<_> = found.iter().map(|(name, text)| (*name, text.as_str())).collect();
    assert_eq!(said, [(1, "### R1 — One\n- text"), (2, "- **R2**: two\nR3 is only named"), (4, "R4")]);
    assert_eq!(row("| **Q12** | Which? | This |", 'Q'), Some(("Q12".into(), vec!["Which?", "This", ""])));
    assert_eq!(row("| Question | Q1 |", 'Q'), None);
}
