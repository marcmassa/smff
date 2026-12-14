# Tasks — {Feature Name}

> Discrete steps in order. The implementer marks `[x]` upon completing each one. Each task references the R<n> it covers.
> Each `##` heading is a phase: `next-phase` hands one phase to one fresh sub-agent and runs the `phase`
> checks when it is complete. Size a phase so one worker finishes it in one sitting (about 120–150k tokens:
> at most six tasks over a bounded set of files), and keep a phase's tests in that phase. Add `(light)` to the title of a mechanical phase (wiring, fixtures, documentation):
> it may go to a cheaper model. The `Closure` phase is not built by the loop: `/done` does it.

## Phase 1 — {first slice of behaviour}

- [ ] **T1** — {brief description of the first implementation task} _(R1, R2)_
- [ ] **T2** — {unit or infrastructure test of T1} _(R1, R2)_
- [ ] **T3** — {error/edge case test} _(R2)_

## Phase 2 — {next slice}

- [ ] **T4** — {brief description} _(R3, R4)_
- [ ] **T5** — {integration test} _(R3, R4)_

## Phase 3 — {wiring or configuration} (light)

- [ ] **T6** — {brief description} _(R5)_
- [ ] **T7** — {test} _(R5)_

## Closure

- [ ] **T8** — Document traceability `R<n> ↔ test` in `progress/impl_<feature>.md`
- [ ] **T9** — Hand over to the independent review (`./.agents/bootstrap.sh review-brief`) and resolve its findings

> Delivery is not a task: `/done` runs `./check.sh`, changes the status through
> `workflow-transition` and logs the summary. Never edit `status` by hand.
