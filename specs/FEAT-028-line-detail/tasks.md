# Tasks — The chain of each feature

> Each `##` heading is a phase, for one fresh sub-agent. *Owns* says the only files that it may change; each one owns the
> `tests/test_rs_*.sh` of its new tests. Phases 1 and 2 go at the same time; then 3; then 4.

## Phase 1 — The chain

*Owns:* `rs/chain/`, `rs/Cargo.*`, `rs/panel/Cargo.toml`, `tests/bun/rust-check.js`, `tests/zones.txt`

- [x] **T1** — The crate and its limit, already declared in `panel`; steps, columns, waits, the time of each one _(R1, R2, R3, R8)_
- [x] **T2** — The branches of a feature; the next step _(R4, R6)_
- [x] **T3** — Tests: a feature whole, one with few records, two phases at once, two rounds of review, branches of a feature and of another, a project without checks of a phase _(R1, R2, R3, R4, R6)_

## Phase 2 — What is recorded

*Owns:* `rs/kernel/src/events.rs`, `rs/briefs/`, `rs/factory/`, `.agents/schemas/activity.json`, `docs/telemetry.md`

- [x] **T4** — `phase checked` with `pass`, once and never with `--no-checks`; `merge finished` with its feature _(R1, R2)_
- [x] **T5** — Tests: a phase that passes, asked for twice; one without checks; a merge of a feature and one of a fix _(R1, R2)_

## Phase 3 — The server

*Owns:* `rs/panel/`, `tests/bun/rs-panel*`. Needs 1 and 2

- [x] **T6** — `/chain`, what it needs and what it keeps _(R1, R2, R7)_
- [x] **T7** — Tests: without the secret; one that has not changed is not worked out again; a feature with its worktree _(R1, R7)_

## Phase 4 — The page, and documents

*Owns:* `.agents/panel/`, `tests/bun/rs-page*`, `docs/panel.md`. Needs 3

- [x] **T8** — The chain, its waits, its phases side by side, now and in the past; the next step _(R1, R2, R3, R6, R7)_
- [x] **T9** — A piece names its features, a phase lights its pieces and opens its agents; the branches of a feature with it _(R4, R5)_
- [x] **T10** — Tests in the browser: by keyboard, at 360 px, in both themes; from a piece to a chain and back; the page within its size _(R5, R7, R8)_
- [x] **T11** — `docs/panel.md` _(R1, R6)_

## Closure

- [x] **T12** — Document traceability `R<n> ↔ test` in `progress/impl_line-detail.md`
- [x] **T13** — Hand over to the independent review and resolve its findings
