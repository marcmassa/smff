# Tasks — All of SMFF in Rust: the frame and the first switch

> Each `##` heading is a phase, for one session of one fresh sub-agent, in its own worktree. *Owns* says the only files that it may change. No test uses the store, the home nor the settings of the person. Every phase ends with
> `bash tests/test_rust.sh`.
>
> **Who gives them:** one coordinator, with `phase-brief --feature-id FEAT-023 --phase N`, and not with `next-phase`, which always gives the first that is open. The coordinator joins, ticks the tasks and the lines of the ledger.
> **At the same time:** 1 alone; then 2 to 7 and 9; 8 after 4 and 6; 10 at the end, alone. With four agents, four steps: 1 · 2, 3, 4, 6 · 5, 7, 8, 9 · 10. Phase 1 waits for phase 6 of FEAT-021, which also writes in `rs/Cargo.toml`.

## Phase 1 — The frame

*Owns:* `rs/Cargo.toml`, `rs/Cargo.lock`, `rs/crates.txt`, `rs/smff/`, each new `rs/<unit>/`, `rs/ported.txt`, `tests/test_ported.*`, `tests/test_rust.sh`, `tests/run-suites.sh`

- [x] **T1** — The crates of the map, empty, `changes` too, and `orders` around what FEAT-022 left there; the interfaces of `kernel` and its `probe`, declared whole; the suites of phases 2 to 9, registered and empty _(R1, R3)_
- [x] **T2** — The ledger against the export of each choice of modules, the ceiling, the digests; limits for each crate _(R1, R2)_
- [x] **T3** — Tests that see each rule fail: a file too many, one missing, Python inside a new script of shell, a `ported` one that changed, a line more _(R1, R2)_

## Phase 2 — A computer without Rust

*Owns:* `rs/build.sh`, `rs/targets.txt`, `.agents/program/run.sh`, the line of `program` in `.agents/bootstrap.sh`, `tests/test_take.*`

- [x] **T4** — `--pack` and `--take`; `program` works with no `python3`; one name for each Linux _(R4, R5)_
- [x] **T5** — Tests with neither `cargo` nor `python3` in the PATH: each of the three data wrong or missing; a file that is cut, changes while it is read, a link, a fifo, with the mark of a download; a program that lies, hangs or does not start; the store as it was after each one; one taken before its update _(R4, R5)_

## Phase 3 — Kernel: files and records

*Owns:* `rs/kernel/src/{safe_fs,workflow_store,approval,spec_text}.rs`, `tests/test_rs_records.py`

- [x] **T6** — The four, with their cases in Rust; each call of the tests of today asked to both languages; the locks of one respected by the other; the writes that are cut _(R3)_

## Phase 4 — Kernel: modules and places

*Owns:* `rs/kernel/src/{optional,spec_paths}.rs`, `tests/test_rs_modules.py`

- [x] **T7** — The two, the same way: catalogues and manifests that are broken, too deep or of another version; modules in part _(R3)_

## Phase 5 — Kernel: what is installed

*Owns:* `rs/kernel/src/{inventory,pending,candidate}.rs`, `tests/test_rs_inventory.py`

- [x] **T8** — The three, the same way; `candidate` is `git_candidate.py`, which `release` needs without `team` _(R3)_

## Phase 6 — Kernel: events and Git

*Owns:* `rs/kernel/src/{events,git_state,impl_log}.rs`, `tests/test_rs_events.py`

- [x] **T9** — The three, the same way: worktrees, no Git, a verification tree, names that are not UTF-8 _(R3)_
- [x] **T10** — A test that the table of events is that of `events.py`, field by field _(R2, R3)_

## Phase 7 — Twins

*Owns:* `tests/twins.py`, `tests/twins/`, `tests/test_twins.*`

- [x] **T11** — A command in two copies, with exit code, outputs, files, rights and Git; the list of cases, the differences with their reason, the answers that are kept _(R3)_
- [x] **T12** — Projects that are odd, broken and hostile, from those of `parity/`; tests that see it find each kind of difference, and refuse a list without one of the three kinds of case _(R3)_

## Phase 8 — `on-agent`, in the dark

*Owns:* `rs/log/`, `tests/test_rs_log.py`

- [x] **T13** — What a hook receives, the line, the lock, the cut at the limit, the verification tree, the limit of 2 seconds for all _(R3, R8)_
- [x] **T14** — Tests: input without an end, broken, of 10 MB; the lock held by another; a full disk; both languages writing at once _(R3, R8)_

## Phase 9 — The update

*Owns:* `.agents/lib/update*.py`, `tests/test_switch.*`

- [x] **T15** — The note, the refusal, and `update-accept` of one that was kept _(R6, R7)_
- [x] **T16** — Tests, with two versions of SMFF made for them: each file of the set changed, kept, accepted; the store with and without the program; the updater killed after each write, going and coming back, with `on-agent` after each one; back by `update-restore`, and by Git in another clone without Rust _(R6, R7, R8, R9)_

## Phase 10 — The switch

*Owns:* the shared places, while it lasts: `bootstrap.sh`, `modules.json`, `panel_hooks.py`, `panel-rs/src/hooks.rs`, `docs/`, the ledger, the tests that name `agent_events`

- [x] **T17** — `on-agent` by the launcher; `agent_events.py` deleted, and the ceiling lowered; the panel in both languages; the documents _(R1, R10)_
- [x] **T18** — Tests: its twins; 40 runs in pairs, each with its line, and the median at half or less; no program, a wrong one that would leave a trace, and one that hangs _(R3, R8, R10)_
- [x] **T19** — Tests: a project of today updated, with and without `insight`; its panel with the program, without it, and with a project of before; and without the program, a feature from `pending` to `done`, `verify` and `integrate`, as before _(R6, R10, R11)_

## Closure

- [x] **T20** — In `progress/impl_<feature>.md`: the sessions and bytes of each phase against the map, and the map corrected; each offered target run in a computer of that kind _(R4)_
- [x] **T21** — The table `R<n> ↔ test`, and the independent review (`./.agents/bootstrap.sh review-brief`); security lens on 2, 8, 9 and 10

## Requirement ↔ task mapping

| Requirement | Tasks |
|---|---|
| R1 | T1, T2, T3, T17 |
| R2 | T2, T3, T10 |
| R3 | T1, T6 to T14, T18 |
| R4, R5 | T4, T5, T20 |
| R6, R7 | T15, T16, T19 |
| R8 | T13, T14, T16, T18 |
| R9 | T16 |
| R10 | T17, T18, T19 |
| R11 | T19 |
