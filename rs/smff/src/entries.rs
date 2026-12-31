//! Classification is independent of the routes in main. Validate the entire
//! catalogue before looking up even an unrelated command.
use super::UNITS;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Class {
    Gate,
    Hook,
    Other,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Group {
    Checks,
    Proof,
    States,
    Merges,
    Log,
    Changes,
    Gates,
    // The pieces of FEAT-025, each with the name of its crate.
    Render,
    Update,
    Insight,
    Briefs,
    Orders,
    Room,
    Talk,
    Create,
    Panel,
    Shell,
}

use Class::*;
use Group::*;
type Entry = (&'static str, Class, Group);

// The reduced checkout in rust_support.only_base has no handlers at all.
// A normal build still checks the complete contract, including disabled routes.
const fn catalogue(units: usize) -> &'static [Entry] {
    if units == 0 {
        return &[];
    }
    &[
        ("check-turn", Gate, Checks),
        ("project-checks", Gate, Checks),
        ("phase-checks", Gate, Checks),
        ("suggest-checks", Other, Checks),
        ("on-edit", Hook, Checks),
        ("proof-run", Gate, Proof),
        ("spec-digest", Gate, States),
        ("workflow-validate", Gate, States),
        ("workflow-transition", Gate, States),
        ("workflow-approve", Gate, States),
        ("workflow-review", Gate, States),
        ("workflow-run-hook", Gate, States),
        ("workflow-recover", Gate, States),
        ("workflow-check", Gate, States),
        ("verify", Gate, Merges),
        ("integrate", Gate, Merges),
        ("on-agent", Hook, Log),
        // Also account for the changes command and the private worker. None is a new public entry.
        ("changes", Other, Changes),
        // Which suites of SMFF a change needs. Only tests/run-suites.sh asks.
        ("zones", Other, Gates),
        ("check-worker", Gate, Checks),
        // FEAT-025.
        ("opencode", Other, Render),
        ("gemini-cli", Other, Render),
        ("claude-code", Other, Render),
        ("cursor", Other, Render),
        ("codex", Other, Render),
        ("antigravity", Other, Render),
        ("--all", Other, Render),
        ("--check", Other, Render),
        ("init", Other, Render),
        ("detect", Other, Render),
        ("--detect", Other, Render),
        ("clean", Other, Render),
        ("prune", Other, Render),
        ("--list-orphans", Other, Render),
        ("export", Other, Update),
        ("update-plan", Other, Update),
        ("update-apply", Other, Update),
        ("update-restore", Other, Update),
        ("update-keep", Other, Update),
        ("update-accept", Other, Update),
        ("update-remove", Other, Update),
        ("update-adopt", Other, Update),
        ("inventory-adopt", Other, Update),
        ("check", Gate, Gates),
        ("pre-commit", Gate, Gates),
        ("run-hooks", Gate, Gates),
        ("sync-skills", Other, Gates),
        ("report", Other, Insight),
        ("emit", Other, Insight),
        ("digest", Other, Insight),
        ("on-run-end", Hook, Insight),
        ("brief", Other, Briefs),
        ("archive-log", Other, Briefs),
        ("next-phase", Other, Briefs),
        ("phase-brief", Other, Briefs),
        ("review-brief", Other, Briefs),
        ("review-copy", Other, Briefs),
        ("spec-check", Other, Briefs),
        ("approvals", Other, Briefs),
        ("trace", Other, Briefs),
        ("order", Other, Orders),
        ("room", Other, Room),
        ("talk", Other, Talk),
        ("create", Other, Create),
        ("panel", Other, Panel),
        ("help", Other, Shell),
        ("--help", Other, Shell),
        ("-h", Other, Shell),
        ("version", Other, Shell),
    ]
}

pub const CLASSES: &[Entry] = catalogue(UNITS.len());

pub fn complete(classes: &[Entry]) -> bool {
    let mut remaining = classes.to_vec();
    for (families, _) in UNITS.iter() {
        for &(class, group, names) in *families {
            for &name in names {
                let Some(i) = remaining.iter().position(|row| row.0 == name) else { return false };
                if remaining.swap_remove(i) != (name, class, group) || remaining.iter().any(|row| row.0 == name) {
                    return false;
                }
            }
        }
    }
    remaining.is_empty()
}

#[test]
fn r11_each_route_has_its_own_class_and_group() {
    assert!(complete(CLASSES));
    assert_eq!(CLASSES.is_empty(), UNITS.is_empty());
    assert!(!CLASSES.iter().any(|row| row.0 == "--version"));
}
