# Tasks — Decide and give orders from the panel

> Each `##` heading is a phase: `next-phase` hands one phase to one fresh sub-agent and runs the `phase`
> checks when it is complete. The `Closure` phase is not built by the loop: `/done` does it. Each phase adds its own
> files to the catalogue, so that the module is whole at the end of every phase.

## Phase 1 — Updates that lose nothing

- [x] **T1** — `update_journal.py`, taken out of `update.py`: a failure restores at once; `--render` with its copy of the generated files; `--id`; the suffix and the folder without a journal _(R4, R5, R6, R7)_
- [x] **T2** — Tests: a write that fails in the middle, a render that fails, a generated file that somebody edited, undoing after accepting and after keeping, an older update, a file edited before undoing, the same change after changing it back, a project without the record of generated files; the present results without the new options, except that a failure now restores (the test that expects the mixture uses a process that is killed) _(R4, R5, R6, R7)_

## Phase 2 — Confirm and run

- [x] **T3** — `panel_actions.py`: the table, the one-use code, the turn as a file; `POST /act`; the event `action finished` _(R1, R2, R3, R19)_
- [x] **T4** — Tests: no action without its code, a code used twice, one older than 10 minutes; no origin, another one, no secret, a form, a large body; names that were not listed; values that look like options; a command that fails; two pages and two panels; the panel that closes while a command runs; a project without the log _(R1, R2, R3, R19)_

## Phase 3 — Updating from the panel

- [x] **T5** — `panel_update.py`: the export of a commit, the plans, applying in turn, the differences, what is open in a project _(R4, R5, R6, R7, R8)_
- [x] **T6** — Tests with small projects: one, several, one that fails, one that changed after its plan, main that moves, files of the checkout without commit; a difference with links, binary, large and with direction characters; each thing that can be open (the order, by a record that the test writes), and a project without the log _(R4, R5, R6, R7, R8)_

## Phase 4 — The page of the update

- [x] **T7** — `act.js`: the sheet of confirmation with its command, the button of each project and the one of the chosen ones, the plan, the result, the differences and undoing _(R1, R2, R4, R5, R6, R7, R8, R20)_
- [x] **T8** — Tests on the files, with the rules of FEAT-013 for texts, contrast and markup; the update of two real projects copied to a temporary folder, from the button to undoing it, in a browser _(R4, R5, R6, R20)_

## Phase 5 — Changing the modules

- [x] **T9** — `--modules` in `update.py` and `update_modules.py`: the list in the digest, the manifest as an action, its undo _(R9)_
- [x] **T10** — Tests: a module that comes, one that leaves, one that a setting needs, a project without a list, the same list, taking, returning and taking again, the commands of the manifest, undoing each one, the digest of another list _(R9)_

## Phase 6 — The modules on the drawing

- [x] **T11** — The view Architecture puts and takes modules, by dragging and with the keyboard, for one project or for the chosen ones _(R9, R20)_
- [x] **T12** — Tests on the files with the same rules, and one change of modules in a browser on a copied project, undone _(R9, R20)_

## Phase 7 — Approve, start, verify

- [x] **T13** — `workflow-approve --spec-digest`, the person's name, the answers to the open questions, start and verify, with their page _(R10, R11, R12)_
- [x] **T14** — Tests: a text that changed after it was read, one read halfway, a team policy, a project that refuses to start, a hook that fails after starting, a commit with and without a result, a repetition that does not hold the turn, a project without `factory` and one with an older version _(R10, R11, R12)_

## Phase 8 — Orders

- [x] **T15** — `orders.py` and the command `order`; first, a small real order of each kind to both CLIs, continued too, that proves its permission _(R13, R14, R15, R16)_
- [x] **T16** — Tests with invented CLIs: the text arrives whole by standard input, the options of each permission and none that skips them, a second order in the same folder, stopping one that ignores `SIGTERM` and left children in other sessions, the time limit, the panel that closes and the one that is killed, a record whose process is gone or has another start, an order that runs while the turn is taken, continuing a session, the files that changed (one that was already modified and one that git ignores), the environment, a CLI that is missing or lacks an option _(R13, R14, R15, R16)_

## Phase 9 — New features and answers

- [x] **T17** — The heading of a new feature, without permission for any command, and its check and move to `spec_ready` when the order ends; `report --wait`, `--answer` and `--read-answer`; the answer of an order _(R16, R17, R18)_
- [x] **T18** — Tests: the person's text is not mixed with the heading, no command is allowed, a spec that does not pass stays `pending` with its reason, an order that changed the code of SMFF does not run it at the end, a feature that the order left approved, a report without a question, an answer before and after the wait, nobody answers, two that wait, waiting inside an order, one that waits among 50 newer ones, an answer that says "approved" changes no feature _(R16, R17, R18)_

## Phase 10 — The page of orders

- [x] **T19** — `orders.js`: write, follow, stop and answer an order; new feature; answering a report; the actions in the history _(R13, R14, R15, R16, R17, R18, R19, R20)_
- [x] **T20** — Tests on the files with the same rules, and the size of the module and of the core _(R20)_

## Phase 11 — Documents (light)

- [x] **T21** — `docs/panel.md` with each action, its command, what each permission allows and what the secret does not stop; `docs/maintenance.md`, `docs/telemetry.md`; tests of the text _(R2, R3, R14)_

## Closure

- [x] **T22** — The panel opened with real projects: one update and several, undone; a module taken and returned; a spec approved; a real order to each CLI, stopped and continued; an answer to an agent in a terminal; in light, dark, phone and only with the keyboard; what is seen is recorded in `progress/impl_panel-actions.md` _(R4, R6, R9, R10, R13, R15, R16, R18)_
- [x] **T23** — Document traceability `R<n> ↔ test` in `progress/impl_panel-actions.md`
- [x] **T24** — Hand over to the independent review (`./.agents/bootstrap.sh review-brief`), with the security lens on phases 1, 2, 3, 8 and 9 and the visual lens on 4, 6 and 10, and resolve its findings

## Requirement ↔ task mapping

| Requirement | Tasks |
|---|---|
| R1 | T3, T4, T7 |
| R2 | T3, T4, T7, T21 |
| R3 | T3, T4, T21 |
| R4 | T1, T2, T5, T6, T7, T8, T22 |
| R5 | T1, T2, T5, T6, T7, T8 |
| R6 | T1, T2, T5, T6, T7, T8, T22 |
| R7 | T1, T2, T5, T6, T7 |
| R8 | T5, T6, T7 |
| R9 | T9, T10, T11, T12, T22 |
| R10 | T13, T14, T22 |
| R11 | T13, T14 |
| R12 | T13, T14 |
| R13 | T15, T16, T19, T22 |
| R14 | T15, T16, T19, T21 |
| R15 | T15, T16, T19, T22 |
| R16 | T15, T16, T17, T18, T19, T22 |
| R17 | T17, T18, T19 |
| R18 | T17, T18, T19, T22 |
| R19 | T3, T4, T19 |
| R20 | T7, T8, T11, T12, T19, T20 |
