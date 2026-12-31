# Tasks — Do each step from the feature chain

FEAT-030. Seven build phases of about 45 minutes each and Closure. Each worker tests its change,
names the tests run and reports deviations in `progress/impl_chain-actions.md`. Assemble notes and marks
in order. Use Rust unit tests beside their owners and Bun for the page. No real CLI, network or live data.
Use one normal journey plus focused tests of safety and observed failures. Avoid a matrix of combinations.

| May run together in separate worktrees | Wait for |
|---|---|
| 1 | FEAT-029 interfaces on the main line |
| 2, 3, 4 | 1 |
| 5, 6 | 2–4 |
| 7 | 5, 6 |
| Closure | 7 |

| Requirement | Principal tests |
|---|---|
| R1 | T20, T21 |
| R2 | T3, T20 |
| R3 | T3, T9, T16 |
| R4 | T3, T6, T9, T12, T16, T20 |
| R5 | T6, T21 |
| R6 | T9, T21 |
| R7 | T9, T21 |
| R8 | T9, T21 |
| R9 | T12, T21 |
| R10 | T12, T21 |
| R11 | T6, T21 |
| R12 | T16, T21 |
| R13 | T16, T21 |
| R14 | T16, T21 |
| R15 | T16, T21 |
| R16 | T3, T6, T9, T12 |
| R17 | T20, T21 |
| R18 | T3, T22 |

## Phase 1 — Plan and authorise

*Owns:* `rs/steps/` (setup, types, plan and guards), `rs/Cargo.*`, `rs/panel/Cargo.toml`, `rs/flow/`, `rs/factory/src/integrate.rs`, `.agents/schemas/modules.json`, `tests/bun/{rust-check,panel-functions.test}.js`.

- [ ] **T1** — Check FEAT-029 contracts, freeze sizes, declare the optional module, limits, service interfaces and compilable module slots for parallel workers _(R1, R2, R18)_
- [ ] **T2** — Bind previews to live inputs under existing locks, recover from existing evidence and guard direct workflow and integration decisions _(R3, R4, R16)_
- [ ] **T3** — Test absent capability, direct and nested agent decisions, stale or reused preview, lost reply, uncertain restart and byte caps _(R2, R3, R4, R16, R18)_

## Phase 2 — Start and verify

*Owns:* `rs/steps/src/{start,verify}.rs`.

- [ ] **T4** — Use approval and start gates, hooks, manual records commit and a confirmed worktree preview with exact resume _(R3, R4, R5, R16)_
- [ ] **T5** — Verify any displayed local commit independently, with queue, exclusions, proof and logs _(R11)_
- [ ] **T6** — Test stale approval, occupied or substituted path, partial start, moved branch and superseded verification _(R4, R5, R11, R16)_

## Phase 3 — One phase and its repair

*Owns:* `rs/steps/src/{phase,marks}.rs`, `rs/briefs/src/{phase,next,lib,review}.rs`.

- [ ] **T7** — Adapt existing renderers for a phase returning a note and a read-only review. Keep normal command output. Start one confirmed phase talk _(R6, R12)_
- [ ] **T8** — Check before marking, return failures to the same talk and apply the one confirmed note and marks patch in the records root _(R3, R4, R7, R8, R16)_
- [ ] **T9** — Test permission and check drift, missing or failed results, no declared checks, same-ID repair, lost session, unrelated marks, interrupted patch and no automatic advance _(R3, R4, R6, R7, R8, R16)_

## Phase 4 — Inspect and save

*Owns:* `rs/changes/`, `rs/steps/src/changes.rs`, `.agents/steps/files*`.

- [ ] **T10** — Reuse the change reader, prioritised text hunks, exclusions and bounded file selection _(R9, R17)_
- [ ] **T11** — Bind the feature save to the exact tree and message and reconcile the post-hook Git result _(R4, R10, R16)_
- [ ] **T12** — Test incomplete content, equal-size edits, changed index, main-line save refusal, blank message and interrupted or differing commit _(R4, R9, R10, R16)_

## Phase 5 — Review and integrate

*Owns:* `rs/steps/src/{review,deliver}.rs`.

- [ ] **T13** — Check delivery evidence and prepare a clean detached worktree, read-only brief, diff, results and independent session _(R12)_
- [ ] **T14** — Record only confirmed rounds with durable evidence, corrections, delta and final checks _(R3, R13)_
- [ ] **T15** — Integrate the pinned revision locally, report proof and refusals and return the remaining closure commands _(R14, R15)_
- [ ] **T16** — Test missing proof, builder reuse, changed copy, unconfirmed verdict, changed revision, conflict, zones-only receipt and PR-only handoff _(R3, R4, R12, R13, R14, R15)_

## Phase 6 — Connect the panel

*Owns:* `rs/steps/src/service.rs`, `rs/panel/src/` (route and dispatch only), `rs/panel/tests/`, `rs/inputs`, `rs/update/src/build.rs`, `.agents/steps/{steps,actions,text,style}*`, `.agents/panel/chain.js`, `tests/bun/rs-page-steps.test.js`.

- [ ] **T17** — Wire optional assets and typed actions to the authenticated queue and existing talk service without changing FEAT-029 files _(R2, R3, R4, R16, R18)_
- [ ] **T18** — Block review escalation at dispatch including resume and refresh Git worktree discovery before a talk _(R3, R12)_
- [ ] **T19** — Share the next action, fallback, progress and accessible controls across Line and Talks, including after receipt _(R1, R2, R11, R15, R17)_
- [ ] **T20** — Test unauthorised access, foreign folder, playback, writable reviewer resume, missing module, absent next step, text safety and privacy _(R1, R2, R3, R4, R12, R17)_

## Phase 7 — Journey and handoff

*Owns:* `tests/bun/rs-page-journey.test.js`, `tests/test_rs_*.sh`, `tests/zones.txt`, `docs/{steps,framework-map,workflow-contract}.md`.

- [ ] **T21** — Exercise one approved-feature journey through phase repair, inspection, save, Verify, review, local receipt and closure instructions in a disposable repo with fake CLIs. Include keyboard, ES/EN, themes, desktop and 360 px in that journey _(R1, R5, R6, R7, R8, R9, R10, R11, R12, R13, R14, R15, R17)_
- [ ] **T22** — Register focused suites once, verify selection and growth limits, document permissions, recovery and manual commands _(R2, R16, R18)_

## Closure

- [ ] **T23** — Record evidence for each requirement and verify scope in `progress/impl_chain-actions.md` _(R12, R15)_
- [ ] **T24** — Hand the feature to an independent reviewer and resolve findings through `/done` _(R12, R13)_
