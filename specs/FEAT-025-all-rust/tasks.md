# Tasks — All of SMFF in Rust, with one switch

> 51 phases of 45 minutes at most for its builder; one that does not fit is delivered as it is and cut in two.
> **Files.** A phase of a piece writes only in the crate of the piece and in `tests/bun/<piece>*`. `run-suites.sh`, `zones.txt`, `ported.txt` and `rs/smff` are written by the coordinator, or by the phase that names them.
> **Tests.** From phase 1 on, a phase ends with the tests of its zones. 5 to 15 for each, in bun, never more lines than the program.
> **Reviews.** One for each piece when its last phase ends; one more for update, orders, create, actions of the panel, and gate sections. A review adds a test only for a serious fault or one that was reproduced.
> **Brake.** When 17 phases are closed, sessions are counted: over 33, the work stops and the owner is told. Again after the third turn of stage B: over 20 for its 12 phases, the same.
> **Turns of stage B,** four agents: 17, 33, 27, 39 · 18, 34, 28, 40 · 19, 35, 29, 41 · 20, 36, 30, 42 · 21, 25, 31 · 22, 26, 32, 37 · 23, 38, 44 · 24, 43.

# Stage A — What makes the rest faster

## Phase 1 — Tests by zone, by hand
- [ ] **T1** — The function, the command `zones`, the list, and `SMFF_ZONES` in `run-suites.sh` _(R14)_
- [ ] **T2** — Tests: one zone, two; a file without a line, one that all use, one moved, a broken list, no program: these run everything _(R14)_

## Phase 2 — A merge by zones
*After 1. `integrate.py`, `verify.py`, `result.sh`, `rs/{factory,proofs}`.*
- [ ] **T3** — In both languages: `integrate` gives the tip; the result says `zones` or `whole` _(R14, R15)_
- [ ] **T4** — Tests: `zones` is never taken as whole, by `verify --status`, a later merge, or an old reader; its commit is not queued again _(R15)_

## Phase 3 — bun in the suites
*After 1. `run-suites.sh`, CI, `tests/bun/`.*
- [ ] **T5** — The branch with the helpers is joined; suites of bun are registered, run in the lanes and stop with them; without bun, a failure that says so _(R17)_

## Phase 4 — The list: gates in Rust, program, update, changes
- [ ] **T6** — Each test that goes, and why; each that stays, and its rule. Nothing is deleted _(R16)_

## Phase 5 — The list: all the others
- [ ] **T7** — The same _(R16)_

**The owner sees both lists.** Then each of these deletes what goes and passes to bun what stays and calls commands. *After 3.*

## Phase 6 — Filter: checks and pace
- [ ] **T8** — At most 3 minutes of work stay _(R16, R17)_

## Phase 7 — Filter: proofs, states, merges and the whole story
- [ ] **T9** — At most 5. A feature from `pending` to `done` stays _(R16, R17)_

## Phase 8 — Filter: program, take, switch and changes
- [ ] **T10** — At most 9 _(R16, R17)_

## Phase 9 — Filter: panel
- [ ] **T11** — From 20 to 10 _(R16, R17)_

## Phase 10 — Filter: orders, create and modules
- [ ] **T12** — At most 7 _(R16, R17)_

## Phase 11 — Filter: install, update, init and telemetry
- [ ] **T13** — At most 13 _(R16, R17)_

## Phase 12 — Filter: the rest; and the time
- [ ] **T14** — At most 9. Then all, measured alone, and each zone _(R14, R16, R17)_

# Stage B — What is missing, in the dark

Phases 13 to 15 write no code: they can go during stage A.

## Phase 13 — Contracts: setup, entry, gate sections, insight
- [x] **T15** — The contracts, with their tables of refusals and lists of changes _(R3, R4)_

## Phase 14 — Contracts: update, orders
- [x] **T16** — The same; a second agent looks in the Python for what they lack, also in the gate sections _(R3, R4)_

## Phase 15 — Contracts: create, panel, briefs
- [x] **T17** — The same, with the functions of the panel one by one; the second agent, for create and the actions of the panel _(R3, R4)_

## Phase 16 — The frame and the copies
*After 1, 3, 13. `rs/smff`, `ported.txt`, `tests/bun/`.*
- [ ] **T18** — Every command has its name and its crate, served only in the build for tests; digests of the Python that was read _(R4, R5)_
- [ ] **T19** — The tool of the copies, tried with a command of the gates and with a difference put on purpose _(R6)_

## Phase 17 — Setup: what the six agent CLIs read
- [ ] **T20** — One render for each, and the same again _(R3)_

## Phase 18 — Setup: what is yours
- [ ] **T21** — `--check`, `prune`, `clean`. Tests: an edited file; a link that leaves the project _(R3)_

## Phase 19 — Setup: install in a project
- [ ] **T22** — `init --plan`, `--apply`, `--pending`, `--validate`. Test: nothing of the template is left _(R3)_

## Phase 20 — Setup: the first steps
- [ ] **T23** — `detect`, `--all`, first use; the copies _(R3, R6)_

## Phase 21 — Update: export and plan
- [ ] **T24** — `export`, inventory, `update-plan`, with R9 and the lines for the person. Tests: the plan writes nothing; it names a check of the project that calls a command that goes _(R9, R18)_

## Phase 22 — Update: apply and undo
- [ ] **T25** — Journal, backup, `update-apply`, `update-restore`. Tests: killed after each write, both ways; a file that the person changed _(R9, R10, R11)_

## Phase 23 — Update: generated files, and to take SMFF away
- [ ] **T26** — `--render`, `update-remove`. Test: a render in between _(R10, R11)_

## Phase 24 — Update: conflicts and modules
- [ ] **T27** — `update-keep`, `-accept`, `-adopt`, `--modules`; the set sealed whole; a project of 0.9.0; the copies _(R6, R9)_

## Phase 25 — Gate sections: `check.sh`
- [ ] **T28** — All its sections. Tests: one that fails and one that cannot run stop the closing _(R3, R7)_

## Phase 26 — Gate sections: Git and hooks
- [ ] **T29** — Size of files, the runner of hooks, skills; the copies _(R6, R8)_

## Phase 27 — Insight: events, measures and results of tests
- [ ] **T30** — `emit`, telemetry only if it was asked _(R3)_

## Phase 28 — Insight: reports
- [ ] **T31** — `report`, with question and answer _(R3)_

## Phase 29 — Insight: digests
- [ ] **T32** — `digest`, `on-run-end`, always 0; the copies _(R6, R8)_

## Phase 30 — Briefs: the beginning
- [ ] **T33** — `brief`, `approvals`, `archive-log`. Test: a cut record is named _(R3, R7)_

## Phase 31 — Briefs: phases
- [ ] **T34** — `next-phase`, `phase-brief`. Test: a check that fails, or that gives no answer, gives no phase _(R7)_

## Phase 32 — Briefs: review
- [ ] **T35** — `review-brief`, `review-copy`, `spec-check`, `trace`; the copies _(R3, R6)_

## Phase 33 — Orders: the record and whose an approval is
- [ ] **T36** — Tests: an order that approves, and one that waives _(R12)_

## Phase 34 — Orders: agent CLIs and permissions
- [ ] **T37** — Test: one that may only read does not write _(R12)_

## Phase 35 — Orders: watch and stop
- [ ] **T38** — The output read in one place. Tests: the limit; stop takes all; a verification of either language goes on; hooks inside an order _(R12)_

## Phase 36 — Orders: the whole command
- [ ] **T39** — Continue, a new spec by an order, the end; the copies, with a stand-in for the CLI _(R3, R6, R12)_

## Phase 37 — Create: make and follow
*After 21, 36.*
- [ ] **T40** — Test: a folder in use is not touched _(R3)_

## Phase 38 — Create: agree and repair
- [ ] **T41** — Test: what is signed is what was seen; the copies _(R3, R6)_

## Phase 39 — Panel: into the program
- [ ] **T42** — `panel-rs` passes to the workspace, with its unit tests, and nothing else changes _(R1, R3)_

## Phase 40 — Panel: look at folders and find projects
- [ ] **T43** — Without its helper in Python; limits of time _(R2, R3)_

## Phase 41 — Panel: the list
- [ ] **T44** — Add, take away; two at once _(R3)_

## Phase 42 — Panel: the queue of actions
- [ ] **T45** — Tests: nobody from outside presses a button; what is confirmed is what was shown _(R3)_

## Phase 43 — Panel: the buttons
*After 24, 38.*
- [ ] **T46** — Orders, create, update, decisions. Tests: a project of now and of before; the copies _(R6, R18)_

## Phase 44 — Entry: modules, help and versions
- [ ] **T47** — Modules without Python files, whole, in part and left out; an unknown format; the copies _(R1, R3, R6)_

# Stage C — One switch

One branch, joined once after 51. *In order; 49 can go with 48.*

## Phase 45 — The entries
- [ ] **T48** — The shell that stays, the hooks, the pass that is taken away. Tests: each entry without program, with another, in a cut update; a signal to `integrate` _(R1, R7, R8, R13)_

## Phase 46 — Going, cut and back
- [ ] **T49** — From a real version of before: goes, is cut, comes back by both doors, after a feature was approved, merged and closed _(R9, R10, R11)_

## Phase 47 — The Python goes
- [ ] **T50** — The tag. All of it is deleted: product, helpers of the panel, comparisons, tests, tool of the copies _(R2, R6)_
- [ ] **T51** — One test looks in what is exported for a name of what was deleted, and for Python _(R2)_

## Phase 48 — `team` and `release` are retired
- [ ] **T52** — Card, commands, refusals. Test: the functions of the panel are those of the contract _(R3, R18)_

## Phase 49 — The texts
- [ ] **T53** — Documents, commands, guides of installation; the written list for a stable version _(R15, R18)_

## Phase 50 — The whole, in copies
- [ ] **T54** — The merge that crosses, and one that fails; projects that go, work, come back and go again; one where Git ignores SMFF; a new clone; an order with real hooks _(R3 to R13)_

## Phase 51 — Two systems and 15 minutes
- [ ] **T55** — All on macOS and Linux, in GitHub Actions; the program for each system, ready to download _(R1)_
- [ ] **T56** — All in 15 minutes on the owner's computer _(R16)_

## Closure

- [ ] **T57** — `R<n> ↔ test`, lines before and after, and sessions, in `progress/impl_all-rust.md`
- [ ] **T58** — A final review by who built nothing: the false pass, lost work, the way back
