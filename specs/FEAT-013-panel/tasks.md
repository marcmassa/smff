# Tasks — A panel over every project

> Each `##` heading is a phase: `next-phase` hands one phase to one fresh sub-agent and runs the `phase`
> checks when it is complete. The `Closure` phase is not built by the loop: `/done` does it. Each phase adds its own
> files to the catalogue, so that the module is whole at the end of every phase.

## Phase 1 — One way to tell an event

- [x] **T1** — `events.py`, the `listeners` of the catalogue, `emit` as a core command, and `telemetry.py` as a listener; the present call sites use it _(R10, R12)_
- [x] **T2** — Tests: the requests that telemetry sends are the same, byte by byte except the time, also for a custom event; a listener that fails changes no result; without `insight`, `emit` is silent and the size limit of the core holds _(R10, R12, R21)_

## Phase 2 — The activity log

- [x] **T3** — `activity.py`, its schema and setting, the new call sites and the two `emit` lines of `/spec` and `/done`; the repository, the verification place and its mark move to `git_state.py` _(R10, R11)_
- [x] **T4** — Tests: each event of the table once, with only its fields; several writers at the same time; the 2 MB limit; a log that cannot be written; one log for two worktrees; only the test results written from the verification tree; a verification that raises ends as `unknown`; no `log` field reaches telemetry, nor an event that is for the log only; the schema and the table of `events.py` agree _(R10, R11, R12)_

## Phase 3 — Sub-agents

- [x] **T5** — `agent_events.py`, `on-agent`, the hooks of Claude Code and Codex and the capability table; first, the names and fields of the events are checked again in the documents of both CLIs, and Codex is rendered only if they confirm it _(R13)_
- [x] **T6** — Tests with recorded inputs of both CLIs: what is written, that no text of the input is, exit 0 and no answer with a broken input and without `insight`, no hook rendered without it, a repeated start, the time it takes, an existing `.codex/hooks.json` of the project, drift and `clean` of the new file, a level for each adapter _(R13)_

## Phase 4 — Test results

- [x] **T7** — `test_reports.py` and its place in `check.sh` _(R17)_
- [x] **T8** — Tests with reports of several tools: counts, slowest, failures, an old file, one too large, one that is not JUnit, a hostile XML, uncommitted changes, a run in the verification tree; the result of `check.sh` never changes _(R17)_

## Phase 5 — Reading the projects

- [x] **T9** — `panel_read.py`: features of every worktree, git, verifications and log; `panel_framework.py`: the state of the framework _(R4, R5, R7, R15)_
- [x] **T10** — Tests with small repositories: no git, no specs, other identifiers, a broken list of features, an open branch, a feature that is only in a worktree, a log with unknown lines; a framework equal (just updated, with a file that the export rewrites), behind, changed by the project, both, and without a record; no file of the project changes and a hook left there as a trap does not run; an unchanged project is not read twice _(R4, R5, R7, R11, R15)_

## Phase 6 — Where each thing is

- [x] **T11** — `panel_model.py`: stages now and before with their source, what waits, the swarm of a day _(R6, R8, R9, R14)_
- [x] **T12** — Tests: each row of the table of stages, work without a spec, each source and their order, a gap that stays as not recorded, an amendment after closing, a blocked feature, an interrupted verification; a sub-agent without an end, two that fit one phase, one whose feature is written _(R6, R8, R9, R14, R15)_
- [x] **T27** — The turns of a session in `on-agent`, the hooks of both CLIs and the schema, and the CLIs that a project uses and are not recorded; tests with recorded inputs: nothing of the prompt or the answer is written, an interrupted turn, a session without its start, a turn without its end, a project with its own `.codex/hooks.json`, one without `insight` _(R25)_

## Phase 7 — The measures

- [x] **T13** — `panel_measures.py`: each measure of the table, with its record and since when there is one _(R16, R17)_
- [x] **T14** — Tests: each measure with its record and with none; an unstable test and three runs that only look like one _(R9, R16, R17)_

## Phase 8 — The command and the server

- [x] **T15** — `panel.py`, the list, the module in the catalogue with its command, its row in `INSTALL.md` and its line in `/init` _(R1, R2, R3, R19, R21)_
- [x] **T16** — Tests: only `127.0.0.1` listens; the secret, host and origin; a path outside the table; a taken port; stopping leaves no process; the list, `--find`, a home that is another one and an absent project _(R1, R2, R3, R19)_

## Phase 9 — The page and the projects

- [x] **T17** — The bar, the two languages, light and dark, the drawing helpers and the view Projects _(R6, R7, R15, R20)_
- [x] **T18** — Tests on the files: no address outside, no way to insert markup, every text in both languages, every file within its size, the contrast of each pair of text and background computed _(R1, R19, R20)_

## Phase 10 — Reports and documents

- [x] **T28** — `reports.py` with the command `report`, the three addresses of the server, and the closing report in `/done` _(R22, R23)_
- [x] **T29** — `read.js`: the tray, the Markdown drawn with elements, the index, the marks of read and answered _(R23, R20)_
- [x] **T30** — Tests: a report larger than the limit, the 51st, two worktrees, a title with a path in it, an identifier that is not in the listing, a header that is broken; nothing sent; the rules of T18 for the new file, and no `img` nor `innerHTML` with a text of a project _(R19, R22, R23)_

## Phase 11 — Line and agents

- [x] **T19** — The views Line and Agents, each with its history to play _(R8, R9, R14, R20, R24, R25)_
- [x] **T20** — Tests: the rules of T18 for the new files; each stage and each state of a sub-agent has its icon and its word _(R9, R14, R20, R24, R25)_

## Phase 12 — Measures and architecture

- [x] **T21** — The charts with their table, the drawing of core and modules from the catalogue, and the five moments _(R16, R17, R18, R20)_
- [x] **T22** — Tests: sizes and presence of each module from a catalogue with an invented one; each measure of the table has its chart, its record and its table; the rules of T18 for the new files _(R16, R17, R18)_

## Phase 13 — Documents (light)

- [x] **T23** — `docs/telemetry.md` with the format of the log for other programs, `docs/panel.md`, the overview and `README.md`; tests of the text and of the size of the module _(R11, R21)_

## Closure

- [x] **T24** — The page opened in a browser with the real projects: the five views and the reports, light and dark, at 360, 768, 1440 and 1920 px, only with the keyboard, with less movement and in both languages; a sub-agent started and finished while it is open; what is seen is recorded in `progress/impl_panel.md` _(R6, R8, R14, R15, R18, R20, R23)_
- [x] **T25** — One project that builds with its own driver writes the log and appears in the panel _(R11)_
- [x] **T26** — Document traceability `R<n> ↔ test` in `progress/impl_panel.md`
- [x] **T31** — Hand over to the independent review (`./.agents/bootstrap.sh review-brief`), with the security lens on phases 2, 3, 4, 8 and 10, and resolve its findings

## Requirement ↔ task mapping

| Requirement | Tasks |
|---|---|
| R1 | T15, T16, T18 |
| R2 | T15, T16 |
| R3 | T15, T16 |
| R4 | T9, T10 |
| R5 | T9, T10 |
| R6 | T11, T12, T17, T24 |
| R7 | T9, T10, T17 |
| R8 | T11, T12, T19, T24 |
| R9 | T11, T12, T14, T19, T20 |
| R10 | T1, T2, T3, T4 |
| R11 | T3, T4, T10, T23, T25 |
| R12 | T1, T2, T4 |
| R13 | T5, T6 |
| R14 | T11, T12, T19, T20, T24 |
| R15 | T9, T10, T12, T17, T24 |
| R16 | T13, T14, T21, T22 |
| R17 | T7, T8, T13, T14, T21, T22 |
| R18 | T21, T22, T24 |
| R19 | T15, T16, T18, T30 |
| R20 | T17, T18, T19, T20, T21, T24, T29 |
| R21 | T2, T15, T23 |
| R22 | T28, T30 |
| R23 | T24, T28, T29, T30 |
| R24 | T19, T20 |
| R25 | T19, T20, T27 |
