# Tasks — Checks in two stages, side by side

> Each `##` heading is a phase for one fresh worker. The failing test comes first.

## Phase 1 — A result that is returned, not printed

- [x] **T1** — `run_check` returns its lines, its result and its seconds; the loops of `quality.py` and `continuous.py` print them as today _(R1, R9)_
- [x] **T2** — Tests: the output of a run without the setting is the same as before, line by line and by exit code _(R1, R9)_

## Phase 2 — The plan

- [x] **T3** — The module `pace` in the catalogue, and in it validation, stages, parts, needs, groups and order, without processes _(R1, R2, R5, R6, R7, R10, R13)_
- [x] **T4** — Tests, also with random plans: no circle passes, each check appears once, no light check waits for a heavy one; a project without the module works, and its `parts` run once _(R1, R2, R5, R6, R7, R13)_

## Phase 3 — Running it

- [x] **T5** — The run: cores, memory, resources, failures, stacks, times and totals _(R3, R4, R5, R7, R8, R9)_
- [x] **T6** — Tests that record what runs together: never over the cores or the memory, never two with one resource, no heavy check after a light failure, outputs not mixed _(R3, R4, R5, R8, R9)_

## Phase 4 — Stopping it

- [x] **T7** — One group for each check, and the supervisor that measures and stops them all _(R4, R12)_
- [x] **T14** — Tests: a grandchild after a time limit, a stack that is slow to stop, an interruption, a limit passed, a lock that nobody inherits, four busy checks that are not stopped, results kept _(R4, R12)_

## Phase 5 — Along the work

- [x] **T8** — The end of a phase, the delivery, the full verification and `--group` use it _(R1, R10, R11)_
- [x] **T9** — Tests: what passed in a phase is not repeated, a change repeats it, `--full` reuses nothing, a partial run says so _(R10, R11)_

## Phase 6 — A real project and the documents

- [x] **T10** — Measure a copy of a real project, before and after, with the time of each check and the most it uses of cores and memory _(R4, R8)_
- [x] **T11** — `docs/check-plan.md`, `docs/quality-checks.md`, the installation page and the example of the manifest, with their tests _(R1, R13)_

## Closure

- [x] **T12** — Document traceability `R<n> ↔ test` in `progress/impl_staged-checks.md`
- [x] **T13** — Hand over to the independent review (`./.agents/bootstrap.sh review-brief`) and resolve its findings

> Delivery is not a task: `/done` runs `./check.sh`, changes the status through
> `workflow-transition` and logs the summary. Never edit `status` by hand.
