# Tasks — The panel shows what a project is, who does what, and moves

> Each `##` heading is a phase, for one fresh sub-agent. *Owns* says the only files that it may change. Phases 1, 2 and 4 go at
> the same time, then 3 and then 5. Each phase also owns the `tests/test_rs_*.sh` that runs its new tests. No test starts an agent CLI. Tests stay with the rules of the owner: the normal path, loss of
> data, permissions and faults that happened.

## Phase 1 — The reader of maps

*Owns:* `rs/map/`, `rs/Cargo.*`, `rs/panel/Cargo.toml`, `tests/bun/rust-check.js`, `tests/bun/rs-map*`

- [x] **T1** — The crate with its limit, already declared in `panel`; the readers of the table of `design.md`; kinds, groups, columns and what is deduced _(R1, R2, R10)_
- [x] **T2** — `map` of `agentic.json`, with what is not valid named _(R4)_
- [x] **T3** — Tests: a project of each language and one with several; a broken file; none; above 24 pieces; a project that tries to have something run; 5,000 files in 2 seconds _(R1, R2, R4, R9)_

## Phase 2 — The title of a sub-agent

*Owns:* `rs/log/`, `rs/render/`, `.agents/adapters/claude-code/`, `docs/telemetry.md`, `tests/bun/rs-titles*`

- [x] **T4** — What the hook of the tool `Agent` really gives, recorded; the event, `titles.jsonl`, its 14 days and its switch _(R7)_
- [x] **T5** — Tests: only the title is kept, never the instructions; not in the log nor in telemetry; permissions; switched off, and with the log off; a line of 15 days ago; a long title with a line break _(R7)_

## Phase 3 — What the server gives

*Owns:* `rs/panel/`, `tests/bun/rs-panel*`. Needs 1 and 2

- [x] **T6** — `/map` with its cache; the tasks, the pieces and the title in `/agents` _(R1, R3, R6, R7, R9)_
- [x] **T7** — Tests: without the secret; a project that has not changed is not read again; an agent with a phase, with only a title and with nothing; a past moment _(R3, R6, R7, R9)_

## Phase 4 — The movement

*Owns:* `.agents/panel/{app,move,projects}.js`, `style.css`

- [x] **T8** — Views that slide, the mark of the bar _(R8, R9)_
- [x] **T9** — Tests in the browser: at most 450 ms; with less movement; a click in the middle; focus and position kept; nothing running at rest _(R8, R9)_

## Phase 5 — The map and the agents on the page

*Owns:* the rest of `.agents/panel/`, `tests/bun/rs-page*`. Needs 3 and 4

- [x] **T10** — Architecture: the map, and the small one of Projects that grows into it; a piece from near, the stages, the compact list of modules, the moments folded _(R1, R2, R3, R5, R8)_
- [x] **T11** — Agents: the card with its tasks, the ring, the way to the map, now and in the past _(R6, R7)_
- [x] **T12** — Tests in the browser: both views by keyboard, at 360 and 1920 px, in both themes; a module put and taken from the list, with a drag and without it; the moments folded; no icon larger than its circle; the small map that grows; the page within its size _(R3, R5, R6, R8, R10)_

## Phase 6 — Documents (light)

*Owns:* `docs/`, `README.md`

- [x] **T13** — `docs/panel.md` with `map` and `titles`, `docs/compatibility.md` _(R4, R7)_

## Closure

- [x] **T14** — Document traceability `R<n> ↔ test` in `progress/impl_panel-map.md`
- [x] **T15** — Hand over to the independent review and resolve its findings
