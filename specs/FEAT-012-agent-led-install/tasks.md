# Tasks — Installation led by an agent

> Each `##` heading is a phase: `next-phase` hands one phase to one fresh sub-agent and runs the `phase`
> checks when it is complete. The `Closure` phase is not built by the loop: `/done` does it.

## Phase 1 — Places to write

- [x] **T1** — `pending.py`, `init --pending`, the three skeletons and the markers of `steering/`; the new files in the module catalogue _(R3, R5, R6)_
- [x] **T2** — `tests/install_support.py`, which fills markers and adds a feature, and the tests that initialise an export use it; they still pass with the present export _(R7)_
- [x] **T3** — Tests: each kind of place with file and line, a heading followed by a deeper one, text about markers in other files, a deleted steering file _(R6)_

## Phase 2 — A new project starts clean

- [x] **T4** — `export` writes skeletons, an empty feature list, `progress/` without example work (the lines `init --apply` replaces stay) and `.agents/LICENSE`, and none of SMFF's own documents; `PROJECT.md` in the inventory _(R5, R11)_
- [x] **T5** — Tests of the new content, and `test_portable_template.sh` changed only where the design says that FEAT-006 is superseded; an update adds no `PROJECT.md` and removes nothing _(R5, R11)_

## Phase 3 — Complete or not

- [x] **T6** — `init --apply` needs a finished brief; the messages `ADAPTING` and `COMPLETE`; `./check.sh` and `brief` show what is left _(R3, R7)_
- [x] **T7** — Tests: each refusal changes no file; a project that is not new gives the same results as before _(R3, R7, R11)_

## Phase 4 — Existing repositories

- [x] **T8** — `export` through the temporary folder: taken files, `.gitignore`, `README.md`, the inventory, a copy that stops halfway _(R8)_
- [x] **T9** — Tests: a repository with its own `docs/`, `.githooks/`, `.agents/skills/`, `.agents/subagents/implementer/` and `/specs/` line in `.gitignore` keeps every byte, on success and on refusal; the inventory lists none of them _(R8)_

## Phase 5 — The settings of the team's agents

- [x] **T10** — The record of generated files, `clean`, and the refusal of `init --apply` and of each render _(R9)_
- [x] **T11** — Tests: a repository with its own `CLAUDE.md`, `.claude/`, `.gemini/`, `.cursor/` and `opencode.json` keeps every byte, with and without a record; a generated file that someone edited is not deleted; the files of a CLI no longer selected are. The three suites that write files by hand for `clean` use a render _(R9)_

## Phase 6 — The page for the agent

- [x] **T12** — `.agents/INSTALL.md`, the sentence in `README.md` and `/init` _(R1, R2, R4, R10)_
- [x] **T13** — Tests on the text: the block of questions and its forbidden words, the order of the steps, every module of the catalogue, each command exists _(R1, R2, R4, R10)_

## Phase 7 — From start to end

- [x] **T14** — End-to-end test that runs the commands of `INSTALL.md` in order, from an empty folder and from a repository with code and a `.claude/settings.json`, and searches for the names of the framework _(R12)_
- [x] **T15** — `docs/framework-workflow.md` and `docs/framework-customization.md` (light) _(R1)_

## Closure

- [x] **T16** — Installation by a new agent with only `INSTALL.md` and a person's answers, twice; corrections recorded in `progress/impl_agent-led-install.md` _(R12)_
- [x] **T17** — Document traceability `R<n> ↔ test` in `progress/impl_agent-led-install.md`
- [x] **T18** — Hand over to the independent review (`./.agents/bootstrap.sh review-brief`), with the security lens on phases 4 and 5, and resolve its findings

## Requirement ↔ task mapping

| Requirement | Tasks |
|---|---|
| R1 | T12, T13, T15 |
| R2 | T12, T13 |
| R3 | T1, T6, T7 |
| R4 | T12, T13 |
| R5 | T1, T4, T5 |
| R6 | T1, T3 |
| R7 | T2, T6, T7 |
| R8 | T8, T9 |
| R9 | T10, T11 |
| R10 | T12, T13 |
| R11 | T4, T5, T7 |
| R12 | T14, T16 |
