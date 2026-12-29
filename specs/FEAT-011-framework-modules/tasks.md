# Tasks — Framework modules

> Each `##` heading is a phase: `next-phase` hands one phase to one fresh sub-agent and runs the `phase`
> checks when it is complete. The `Closure` phase is not built by the loop: `/done` does it.

## Phase 1 — Catalogue, the one way in, and the modules without a policy

- [x] **T1** — `.agents/schemas/modules.json` and `optional.py` (`catalogue`, `selection`, `owner`, `installed`, `report`, `gate`) _(R1, R3)_
- [x] **T2** — Tests: every exported file has one owner; a malformed selection names the valid modules; a module with a missing file is not installed _(R1, R3, R6)_
- [x] **T3** — `build_loop`, `session_brief`, `work_brief`, `workflow_cli`, `checks/result.sh`, `hook-runner.sh` and its copy reach `insight` through `report`; `workflow` reaches `factory` through `gate` _(R2, R7)_
- [x] **T4** — Test on the import graph, with the pending `team` imports listed by name; test that core commands give the same result without `insight` _(R2, R7)_

## Phase 2 — What the core needs from the team files

- [x] **T5** — Test, before moving anything, that records for each transition, approval and recovery the output and exit status with and without a team policy _(R11)_
- [x] **T6** — Move `requirement_ids` and `validate_tasks` to `spec_text.py`, and state reading plus the approval and recovery without a policy to `workflow_state.py`; T5 gives the same results _(R2, R11)_

## Phase 3 — The managed path leaves the core

- [x] **T7** — Move the managed path of `workflow`, `workflow_ops` and `workflow_check` to `workflow_managed.py`, and take `team` out of `approval` and `workflow_cli` _(R2, R11)_
- [x] **T8** — Empty the list of T4; T5 and the present suites pass with changes to imports only; an approval recorded before the change still verifies _(R2, R11)_

## Phase 4 — Settings and commands of a missing module

- [x] **T9** — `require_configured` in `check.sh` and in every transition _(R6)_
- [x] **T10** — Guard of the bootstrap commands, and `render_core.py` skips commands of missing modules _(R8)_
- [x] **T11** — Tests: each setting without its module fails in both places and names it; each command of each missing module exits 2, and `emit` 0; no adapter gets a command without a body _(R6, R8)_

## Phase 5 — Install and update by selection

- [x] **T12** — `export --modules`, the selection in the new manifest, the inventory of what is present _(R4)_
- [x] **T13** — `plan_update` follows the project's selection _(R5)_
- [x] **T14** — Tests: export of none, one and all; a plan that removes, conflicts and adds back; apply and restore _(R4, R5)_

## Phase 6 — The core alone and its limit

- [x] **T15** — End-to-end test: a core-only export passes `check.sh`, `brief` and rendering, takes a feature from `pending` to `done`, and its command texts name no module command outside a condition; the text changes it needs _(R9)_
- [x] **T16** — Test of the 5,900-line limit _(R10)_

## Phase 7 — Documentation (light)

- [x] **T17** — `docs/factory.md` with the text on `verify` and `integrate`; the overview, customization and README pages; the module choice in `/init` _(R1, R3)_

## Closure

- [x] **T18** — Document traceability `R<n> ↔ test` in `progress/impl_framework-modules.md`
- [x] **T19** — Hand over to the independent review (`./.agents/bootstrap.sh review-brief`, security lens on phases 2 to 4) and resolve its findings

## Requirement ↔ task mapping

| Requirement | Tasks |
|---|---|
| R1 | T1, T2, T17 |
| R2 | T3, T4, T6, T7, T8 |
| R3 | T1, T2, T17 |
| R4 | T12, T14 |
| R5 | T13, T14 |
| R6 | T2, T9, T11 |
| R7 | T3, T4 |
| R8 | T10, T11 |
| R9 | T15 |
| R10 | T16 |
| R11 | T5, T6, T7, T8 |
