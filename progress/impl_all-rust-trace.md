# FEAT-025 — Requirements and tests

By hand: `trace` reads names with `r<n>`, and the suites here share those numbers with other features. Files are of `tests/bun/`.

| R | Tests |
|---|---|
| R1 | `rs-story`: `a_feature_goes_from_pending_to_done…`; `docs`: `each command that a document names exists`; `rs-program`, `rs-take` |
| R2 | `no-python`: `t51 this checkout has no Python…`, `t51 an exported project has no Python of SMFF…` |
| R3 | `going`: `r9 r11 it goes with a feature in progress…`; `panel-functions`: `t52 the functions of the panel are those of the contract…`; the suites of each piece |
| R4 | Looked at in review: `contracts/*.md`, each with its `*.refusals.md` |
| R5 | Until the switch, by hand: `main` got only the faults of phase 2 |
| R6 | Each piece on copies of two or three projects, in its log. No comparison stays: `no-python` |
| R7 | `rs-story`: `each_entry_refuses_before_it_does_anything_…`, `a_run_that_fails_takes_the_pass_away…`; `rs-factory-verify`: `without_the_program_of_the_commit_nothing_is_judged…` |
| R8 | `rs-story`: the same four cases, `the_hook_before_a_commit_refuses…`; `rs-hooks`: `R8 …` |
| R9 | `going`: `r9 what cannot end does not begin…`, `r9 the plan names…`; `update`: `r9 …`; `update-answers`: `r9 …` |
| R10 | `going`: `r10 d10 cut while it goes…`, `…comes back`; `update-undo`: `r10 …`; `rs/update/tests/unit/write.rs`: `r10_…` |
| R11 | `going`: `r9 r11 …`; `update-undo`: `r11 c6 …`; `write.rs`: `r10_r11_…`, `r11_…` |
| R12 | `rs-orders-follow`, `rs-orders-command`, `rs-orders-stop`: `r12 …`; `rs-flow-asked`: `an_order_never_decides…` |
| R13 | `rs-story`: `a_signal_to_the_number_that_the_person_started…`; `rs-integrate-cuts` |
| R14 | `zones`: `r14 …` (four) |
| R15 | `rs-integrate`: `a_merge_that_ran_only_its_zones_is_never_a_whole_pass`, `a_pass_…` |
| R16 | Measured: the suites, 5 min 30 s in four lanes on the owner's computer (2026-12-30). The owner saw each list before a test was deleted |
| R17 | `no-python`; `docs/quality-checks.md` asks no project for bun |
| R18 | `update`: `r9 r18 a plan names…`; `rs-flow-asked`: `a_project_with_a_team_policy_is_refused…`; `panel-functions`: `t52 nothing of the card of team…` |

Since the last version in Python that was published (`5c2d7fd`): 1,460 files, 51,811 lines in and 141,853 out.

## Final review (2026-12-30), by two who built nothing

No lost work, false pass, approval that nobody gave, or update without a way out. Corrected: a CLI that did not answer the panel once was out
until it was opened again; an update that left many files for the person could not be committed; `team` in the list of modules stopped every
change of state. Left as it is: after going back to the Python, it can take an order that the program began for a cut one: orders are
stopped before going back (`docs/maintenance.md`).

## Tasks closed in another way than they say

- T7, T10 to T14: by D11 (the owner, 2026-12-30) the tests of the Python were not filtered, but deleted with it; what no test looks at any more was
  listed and approved by the owner. Those of the Rust are of bun. All of them, measured on the owner's computer: 35 suites, 330 s (T56).
- T57 is this file, and not `impl_all-rust.md`, which has no room.
- T50: the tag `gates-python-last` names `5c2d7fd`. Main received the switch in `62a3fcd`, verified in 362 s.
- T55: the eighth trial in GitHub Actions passed whole on Ubuntu and macOS (`ea726e2`). `rs/build.sh --pack` makes the program for a Mac of Apple and for
  Linux of both kinds; the two of Linux answered in a container. An Intel Mac was not tried, so it is not offered.

## Left for after, from the last review

- With `LC_ALL` exported, the Git of Homebrew can still translate, and crash on macOS (`rs/base/src/process.rs`); two calls of
  `rs/gates/src/pre_commit.rs` do not go by there. A failed Git is refused, so no check passes by it.
- A `ps` that hangs is waited for twice, 20 s and not 10 (`rs/checks/src/turns.rs`).
- `.git/HEAD` as a pipe makes `workflow-validate` wait without a limit.
