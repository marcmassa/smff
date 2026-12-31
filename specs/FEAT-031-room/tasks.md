# Tasks — What the agents take up, and how to free it

> Each `##` heading is a phase, for one fresh sub-agent. *Owns* says the only files that it may change; each one owns the
> `tests/test_rs_*.sh` of its new tests. Phases 1 and 3 go at the same time; then 2; then 4; then 5. No test touches a copy that it did not make.

## Phase 1 — The command that looks

*Owns:* `rs/room/`, `rs/Cargo.*`, `rs/smff/`, `tests/bun/rust-check.js`, `tests/zones.txt`

- [x] **T1** — The copies, their size, what is of builds, what is ignored, and why each one stays; it deletes nothing _(R3, R5)_
- [x] **T2** — Tests, one for each reason to stay: hidden changes, a commit only in the reflog, a copy and a repository inside `target`, a recent one, the place of verifications, one in its queue, a process inside, two of one name _(R5)_

## Phase 2 — The command that frees

*Owns:* `rs/room/`. Needs 1

- [x] **T3** — To free a copy, or only its builds, with its digest; refused inside an order _(R4, R5, R7)_
- [x] **T4** — Tests: a file that appears after the list, and one while the builds go; a link in the place of a copy or of a build; a `build` made by hand; ignored files; one that fails in the middle; stashes and branches that stay _(R4, R5, R7)_

## Phase 3 — The process of a session

*Owns:* `rs/log/`, `.agents/bootstrap.sh`, `docs/telemetry.md`

- [x] **T5** — `processes.jsonl`, with its days and the switch of the log _(R2)_
- [x] **T6** — Tests: a number of process that is used again, two sessions in a folder, one that is resumed, the log off _(R2)_

## Phase 4 — The server

*Owns:* `rs/panel/`, `rs/update/src/build.rs`, `.agents/schemas/modules.json`, `.agents/room/`, `docs/room.md`, `tests/bun/rs-panel*`. Needs 2 and 3

- [x] **T7** — `/room` and its actions; the module, with its page and its document begun _(R2, R3, R4, R8)_
- [x] **T8** — Tests: without the secret; nothing measured while nobody asks; what changed after it was shown _(R4, R5, R8)_

## Phase 5 — The page, and documents

*Owns:* `.agents/room/`, `.agents/panel/`, `tests/bun/rs-page*`, `tests/bun/panel-functions.test.js`, `docs/room.md`, `docs/panel.md`. Needs 4

- [x] **T9** — The states with their number; the resources of sessions and copies; to free them _(R1, R2, R3, R4, R6)_
- [x] **T10** — Tests in the browser: from the list to the space that was freed; a session of a terminal without a stop; by keyboard, at 360 px, in both themes; the folders within their size _(R1, R4, R6, R8)_
- [x] **T11** — `docs/room.md`, `docs/panel.md` _(R4, R5)_

## Closure

- [x] **T12** — Document traceability `R<n> ↔ test` in `progress/impl_room.md`
- [x] **T13** — Hand over to the independent review and resolve its findings
