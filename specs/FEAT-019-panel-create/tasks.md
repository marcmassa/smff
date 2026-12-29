# Tasks — Create a project from the panel

> Each `##` heading is a phase: `next-phase` hands one phase to one fresh sub-agent and runs the `phase` checks when it is
> complete. The `Closure` phase is not built by the loop: `/done` does it. No test uses a real agent program, the person's
> configuration, their cache or their check locks: `orders_support.py` and `isolated.sh` serve.

## Phase 1 — The folder

- [x] **T1** — `create.py` with `--look` and `--folder`: the table of places, iCloud and network, `left` and `begun`, the folder made beside and put in its place, the record, the list _(R1, R2, R3, R4, R13)_
- [x] **T2** — The module in `modules.json` and `bootstrap.sh`, with its limit (Q1) in the tests of the size, and the lists of modules in the tests _(R14)_
- [x] **T3** — Tests: each row of the table, with nothing written; quotes, `$`, spaces and accents; an empty folder; two at once; a cut at several moments, with the hidden folder named after it, and one between the folder and the list, which says `begun`; a full disk and an `export` that fails (invented); an iCloud folder and a network one (invented); no commit, no remote _(R1, R2, R3, R4, R13)_

## Phase 2 — The step and the agreement

- [x] **T4** — `create_files.py`: what is there and what can be, with what Git would run; `--mend` _(R8, R13)_
- [x] **T5** — `--step`, with the page and its digest from one read and the texts of the orders, of a change and of the own agent; `--agree`; `--own` _(R5, R6, R7, R10, R11)_
- [x] **T6** — Tests of what can be there: each kind that is named, in the root, in a folder and hidden, with a link and the execute bit; `json.py`, `tests/run-suites.sh`, `CLAUDE.md`, roles that an order wrote; a hook and a setting that run a program; what stops nothing, also an order that writes `progress/current.md` and `progress/history.md`; `--mend` with the same SMFF and with another _(R8, R11, R13)_
- [x] **T7** — Tests of the steps: each one, and after an order that failed half way; a page that changed after it was read, after it was agreed, and after `rest`, when nothing is named and `--mend` leaves the four documents; a comment and a character without width in the page; an agreement by somebody else; a change that begins with `/`; each fault of the list of features; one handed over, also at `finish`, which has not ended until the roles are there and is never `done` _(R5, R6, R7, R10, R11)_

## Phase 3 — The setting up

- [x] **T8** — `--finish`: the lock of the orders, the copy, `will`, and what the copy has put in the project _(R8, R9, R10, R13)_
- [x] **T9** — Tests: from the form to `done` with an invented agent program, by both orders; nothing of the template left; a check that fails, a program that `init` does not know and a turn that does not come, with the project as it was; cuts before and after `will`, with the same files in the end; a file planted between a cut and the repeat, and one planted after the look, which are not run; an order that begins in the middle _(R8, R9, R10, R12, R13)_

## Phase 4 — The server

- [x] **T10** — `panel_create.py`: `/create` and `/place`, the four actions, what is allowed at each step, and the two orders in `apart` _(R1, R2, R5, R7, R8, R10, R11, R12)_
- [x] **T11** — Tests: without the secret; a place that was not looked at, or changed since; a place and a project that do not answer, with the panel and the other creations answering meanwhile; every action of `ACTIONS` at each step, so that a new one is refused until somebody decides; an order confirmed before a file was planted, and one before `--finish`; a panel that starts again in the middle; the panel without the module _(R1, R2, R5, R7, R8, R10, R12, R14)_

## Phase 5 — The page

- [x] **T12** — `create.js`, `text-create.js` and the button in Projects: the form, the step, the page of the project, the change, the agreement, the programs, what is named and its way out, the own agent, the end _(R1, R2, R3, R4, R5, R6, R7, R8, R9, R10, R11, R13)_
- [x] **T13** — Tests on the files with the rules of FEAT-013; with the real server, a whole creation, one with a change and one without an agent program; the size of each module, of `bootstrap.sh` and of the core; a look in a browser at the four widths _(R4, R5, R6, R9, R11, R13, R14)_

## Phase 6 — Documents (light)

- [x] **T14** — `docs/create.md`, the rows of `docs/panel.md`, the lists of modules in `README.md`, `docs/framework-overview.md` and `.agents/commands/init.md`, the actions in `docs/telemetry.md`; tests of the texts and of their commands _(R5, R11, R13, R14)_

## Closure

- [x] **T15** — With the yes of the owner, because it spends quota: one small project created with Claude Code and another with Codex, in folders of the test, and one handed to an own agent. What each wrote out of its documents and in the Git folder, what it cost and how long it took are recorded in `progress/impl_<feature>.md` _(R5, R6, R8, R9, R11)_
- [x] **T16** — Document traceability `R<n> ↔ test` in `progress/impl_<feature>.md`
- [x] **T17** — Hand over to the independent review (`./.agents/bootstrap.sh review-brief`), with the security lens on phases 1 to 4 and the visual lens on 5, and resolve its findings

## Requirement ↔ task mapping

| Requirement | Tasks |
|---|---|
| R1 | T1, T3, T10, T11, T12 |
| R2 | T1, T3, T10, T11, T12 |
| R3 | T1, T3, T12 |
| R4 | T1, T3, T12, T13 |
| R5 | T5, T7, T10, T11, T12, T13, T14, T15 |
| R6 | T5, T7, T12, T13, T15 |
| R7 | T5, T7, T10, T11, T12 |
| R8 | T4, T6, T8, T9, T10, T11, T12, T15 |
| R9 | T8, T9, T12, T13, T15 |
| R10 | T5, T7, T8, T9, T10, T11, T12 |
| R11 | T5, T6, T7, T10, T12, T13, T14, T15 |
| R12 | T9, T10, T11 |
| R13 | T1, T3, T4, T6, T8, T9, T12, T13, T14 |
| R14 | T2, T11, T13, T14 |
