# Tasks — The gates in Rust, built and not switched

> Each `##` heading is a phase, for one fresh sub-agent in its own worktree. *Owns* says the only files that it may change; the coordinator joins, ticks, and writes the ledger, `run-suites.sh` and the list of the twins: he registers the suites, not a phase. Every phase ends with
> `bash tests/test_rust.sh`, and from phase 3 on `bash tests/test_rust_code.sh` too.
>
> **A phase is done after its independent review and its corrections,** and not when it is built. The coordinator writes for each one: sessions to build, to review and to correct. At nine phases, if they pass 3.4 sessions each, which is an estimate, or a phase in three was cut, the figures of `map.md` are corrected and the owner is told.
>
> **In every phase of a unit:** its list of twins with the projects of phase 4, and in it **each protection of `design.md` that its part has, with a case that fails without it**. All those of a unit are there when its last phase ends (10 and 13 for `checks`, 13, 16, 19, 22), which says it in a table; `tests/unseen.py` over it; and the tests of today that call its functions, asked to both languages.
> **At the same time,** with four agents: 1 · 2, 3, 4 · 5, 6, 7, 20 · 8, 11, 12, 14 · 9, 13, 15, 21 · 10, 16, 22 · 17 · 18 · 19 · 23 · 24.

## Phase 1 — The interfaces

*Owns:* `rs/smff/`, `rs/Cargo.*`, `rs/{checks,pace,proofs,flow,factory}/`, `rs/kernel/src/{look,judge}.rs`, `rs/base/src/lib.rs`, `tests/rs_probe.py`

- [x] **T1** — What each unit asks of another, declared whole (`design.md`): then no phase needs what a later one writes. `rustix` where processes are; a probe for each unit; `checks::limits`, written whole, for 6, 7 and 20. The coordinator registers the suites of all the phases, empty _(R2)_
- [x] **T2** — The units are served only in a build for tests; the digest of the source passes from `base` to `smff`. Tests: the program of `build.sh` refuses each command of the five, by `bootstrap.sh program`; the copy with only `base` of `test_rust.py:116` still works _(R1, R10)_

## Phase 2 — Not seen is not absent, and who judges

*Owns:* `rs/kernel/`, `rs/base/`, `rs/log/`, the `clippy.toml` of each unit. Needs 1

- [x] **T3** — `look`, `judge`, the three environments of Git, and `ended` taken out of `base::process::exited`; the 42 lines that answer "no" when they do not know, each one changed or with its reason _(R4, R5)_
- [x] **T4** — Tests: one that ended is still not collected; what is refused, in a unit and not in another; another program, an update cut in each point, an empty store; a setting of Git that comes by the environment, in each of the three ways _(R3, R4, R5)_

## Phase 3 — The check of Rust in two

*Owns:* `tests/test_rust*`, `tests/rust_check.py`. Needs 1

- [x] **T5** — The two suites, the folder that stays, `--fresh` _(R10)_
- [x] **T6** — Tests: each fault of today, the planted wrapper and the missing tools among them, is seen from nothing and after a good run, with an old date too; two runs at once; a file that left; each suite is registered once; the times, alone _(R10)_

## Phase 4 — The projects of the gates

*Owns:* `tests/twins/`, `tests/twins.py`, `tests/unseen.py`, `tests/test_twins.*`, `tests/test_unseen.*`. Needs 1

- [x] **T7** — The projects of the table of `design.md`, each with a test that it is what it says _(R2, R3)_
- [x] **T8** — `unseen.py`, which refuses to run as root, who can read all; tests that see it find a command that takes "may not look" for "is not there", in a file and in a folder, and refuse a list whose failing cases do not say what decides them _(R4)_

## Phase 5 — Checks: one check

*Owns:* `rs/checks/src/{inputs,run,lib}.rs`, `tests/test_rs_checks_run.*`. Needs 2, 4

- [x] **T9** — **The project is read with its own meaning: Git with its filters and settings.** `check_inputs`, `check_run`, the list of files and the stages. The selectors are asked to `Decides`, with a stand-in until phase 13 _(R2, R3, R4)_
- [x] **T10** — Tests: a cache of before, inputs that change while it runs, one that cannot be read twice, output of 50 MB, each selector _(R2, R4, R8)_

## Phase 6 — Checks: turns and limits

*Owns:* `rs/checks/src/turns.rs`, `tests/test_rs_checks_turns.*`. Needs 2, 4

- [x] **T11** — `check_resources`: turns, memory, processor, time, priority, the end of a group _(R7, R8)_
- [x] **T12** — Tests: both languages waiting for each other; without `ps`; each signal; a child that leaves its group _(R7, R8)_

## Phase 7 — Checks: stacks

*Owns:* `rs/checks/src/stacks.rs`, `tests/test_rs_checks_stacks.*`. Needs 2, 4

- [x] **T13** — **The commands of a stack are those of the project, with its environment.** `stacks`, with what a dead run left _(R2, R8)_
- [x] **T14** — Tests, with stand-ins and never Docker: one that does not start, does not stop, or is cut while it starts; one of the other language _(R7, R8)_

## Phase 8 — Checks: the run of a project

*Owns:* `rs/checks/src/quality.rs`, `tests/test_rs_checks_quality.*`. Needs 5, 6, 7

- [x] **T15** — **What a project declares is read as it wrote it.** `quality`: found and declared checks, delivery and full, records, the syntax of Python _(R2, R4)_
- [x] **T16** — Tests: each kind of project of phase 4; declarations that are broken; no `python3` _(R2, R4)_

## Phase 9 — Checks: the end of a phase

*Owns:* `rs/checks/src/phase.rs`, `tests/test_rs_checks_phase.*`. Needs 8

- [x] **T17** — **The tasks and the worktree are those of the feature.** `phase-checks` and `suggest-checks`; what `next-phase` needs of it, in JSON: the worktree, what was found and the checks that failed. A phase with a plan is asked to `Decides`, with a stand-in until 13 _(R2)_
- [x] **T18** — Tests: phases that finish together, a plan; a `tasks.md` that cannot be read, a folder with the old name _(R2, R4)_

## Phase 10 — Checks: the hook of each edit

*Owns:* `rs/checks/src/edit.rs`, `tests/test_rs_checks_edit.*`. Needs 9

- [x] **T19** — **The formatter and the hooks are those of the project.** The half of `continuous` for `on-edit` _(R2, R9)_
- [x] **T20** — Tests: the two forms, each with a failure of each step and with input that is broken; another program, and an update that was cut: nothing runs, `{}` and 0; worktrees; a file with an odd name _(R4, R9)_

## Phase 11 — Pace: the plan

*Owns:* `rs/pace/src/{plan,affected,lib}.rs`, `tests/test_rs_pace_plan.*`. Needs 5

- [x] **T21** — **The packages are those that the tool of the project says.** `check_plan` and `affected` _(R2, R3)_
- [x] **T22** — Tests: circles, names twice, a check that does not fit, a Cargo that fails or is killed: then all runs _(R2, R4)_

## Phase 12 — Pace: what is started, ends

*Owns:* `rs/pace/src/groups.rs`, `tests/test_rs_pace_groups.*`. Needs 6, 7

- [x] **T23** — `check_groups`. It uses `base::process::ended`: the session is cleaned before its leader is collected _(R8)_
- [x] **T24** — Tests: each signal in each moment, twice; the planner killed; the supervisor killed; nothing with the mark is left; a number that now is of another session is not touched _(R8)_

## Phase 13 — Pace: the run

*Owns:* `rs/pace/src/{run,work}.rs`, `tests/test_rs_pace_run.*`. Needs 8, 11, 12

- [x] **T25** — `check_pace` and `check_work`: several at once, each output whole, one group alone. The tests of 5, 8, 9 and 10 again, with `pace` in the place of the stand-ins _(R2, R8)_
- [x] **T26** — Tests: a light one that fails, required and optional; `--full` with a pass kept, with a plan and without it; parts, times kept, two runs that write the cache at once _(R2, R7)_

## Phase 14 — Proofs: which code it is

*Owns:* `rs/proofs/src/{code,lib}.rs`, `tests/test_rs_proofs_code.*`. Needs 5

- [x] **T27** — **Git is asked with the filters, attributes and settings of the project.** `proof_code` _(R2, R3)_
- [x] **T28** — Tests: each way in which work is received; hidden files; a short history; a Git that is killed in each question _(R3, R4)_

## Phase 15 — Proofs: where the work is, and which run passed

*Owns:* `rs/proofs/src/{places,runs}.rs`, `tests/test_rs_proofs_places.*`. Needs 14

- [x] **T29** — **The worktrees and branches are those of the project.** `proof_places` and `proof_runs`; a kept run asks for a `Judge`, and says its kind _(R2, R5, R6)_
- [x] **T30** — Tests: a run that began with another commit; a broken file of runs; both languages writing; another program _(R4, R5, R7)_

## Phase 16 — Proofs: what a feature lacks

*Owns:* `rs/proofs/src/proofs.rs`, `tests/test_rs_proofs.*`. Needs 15

- [x] **T31** — **The records are those that the project keeps.** `proofs`; whether the whole run is needed comes as a value _(R2)_
- [x] **T32** — Tests: each thing that can be missing, alone and together; a review of another code; a record that cannot be read _(R2, R4)_

## Phase 17 — Flow: what may change

*Owns:* `rs/flow/src/{rules,check,lib}.rs`, `tests/test_rs_flow_rules.*`. Needs 16

- [x] **T33** — **The list and the specs are those of the project.** `workflow` and `workflow_check`; `Verified` is asked with a stand-in until 23. A project with a policy of team is refused, by its name _(R2, R4)_
- [x] **T34** — Tests: each edge from each state; a spec edited after its yes; too many at once _(R2)_

## Phase 18 — Flow: to change it

*Owns:* `rs/flow/src/{ops,state}.rs`, `tests/test_rs_flow_ops.*`. Needs 17

- [x] **T35** — **The hooks are those of the project, with its environment.** `workflow_ops` and `workflow_state` _(R2, R7)_
- [x] **T36** — Tests: killed after each write; a hook that fails, hangs or edits the list; both languages at once _(R4, R7, R8)_

## Phase 19 — Flow: its commands

*Owns:* `rs/flow/src/cli.rs`, `tests/test_rs_flow.*`. Needs 18

- [x] **T37** — `workflow-*` and `spec-digest`; the events, also with two listeners _(R2)_
- [x] **T38** — Tests: today's tests of `workflow-*` with the program in their place; bad arguments; a decision that only a person gives _(R2)_

## Phase 20 — Verify: one commit

*Owns:* `rs/factory/src/{tree,verify,candidate,lib}.rs`, `tests/test_rs_verify.*`. Needs 2, 4

- [x] **T39** — **The tree is written with the filters and attributes of the project.** The verification tree, what is copied to it, the program of the candidate, one run, its record _(R2, R3, R6, R7)_
- [x] **T40** — Tests: each row of the table of the candidate. A calls and B is of the candidate, both in the store: B runs the checks, and leaves it said; without B, exit 2. The caller's `source`, `run.sh`, inventory and `ROOT_DIR` lie; so do those that a run of before left in the tree. With SMFF ignored, the installation judges with its own program, and the output and the record say it; with a part of it, exit 2; a tree that is of somebody else, or busy; killed in the middle: no result _(R4, R6, R7, R8)_

## Phase 21 — Verify: the queue

*Owns:* `rs/factory/src/queue.rs`, `tests/test_rs_verify_queue.*`. Needs 20

- [x] **T41** — The queue, the drain that outlives who asked for it, the hooks of Git, the state; the program of each commit before its result is read; the words of its process, written in the document _(R2, R6, R7)_
- [x] **T42** — Tests: `--status`, `--drain` and a commit in a later one, each with a pass kept and without its program: exit 2; a commit queued at the end; two drains, one of each language; commits that are gone _(R4, R6, R7, R8)_

## Phase 22 — Integrate

*Owns:* `rs/factory/src/integrate.rs`, `tests/test_rs_integrate.*`. Needs 15, 21

- [x] **T43** — **The merge is made with the settings and drivers of the project.** `integrate` and its queue; the program of the candidate, before any proof _(R2, R3, R6)_
- [x] **T44** — Tests: condition [1], with a pass kept for the same tree; only one of the two proofs that it needs; a proof of the other kind, in each of the two files, does not count; the line that moves; what is not saved in the way; killed in each step: `main` is where it was, or at a merge that passed _(R4, R6, R8)_

## Phase 23 — Every way in

*Owns:* `rs/smff/`, `tests/test_rs_gates.*`, `only_base` in `tests/test_rust.py`. Needs all

- [x] **T45** — The table of classes and groups, compared with the entries of `design.md` and with what `bootstrap.sh`, `check.sh` and its sections call today; `--version` before it; the copy with only `base` gets an empty table; the units joined in `smff`, and the tests of 17 again with the true `Verified` _(R11)_
- [x] **T46** — Tests: the four faults of the table; each gate of the five units with another program, with an update that was cut, and with a result of before; and each one by `bootstrap.sh program` with the real program: it does not serve it _(R1, R5, R11)_

## Phase 24 — As if it were switched

*Owns:* `tests/test_rs_story.*`. Needs 23

- [x] **T47** — In a copy where every entry of the table calls the program, and each of the 22 Python files is one that leaves a mark and fails: a feature from `pending` to `done`, `verify` and `integrate`. The same in a clone of SMFF whose commit has another `tests/run-suites.sh`, of one small suite: `check.sh` and all its sections are the true ones, and neither the suites of SMFF nor this story run inside it. No mark is there. Apart, with the true Python, half of the steps in each language _(R2, R6, R7)_
- [x] **T48** — A project of today, before and after this feature: the same files and the same answers, with the program and without it _(R1)_

## Closure

- [ ] **T49** — In `progress/impl_<feature>.md`: sessions, bytes and times of each phase, and the map corrected with them; `test_rust_code --fresh` _(R10)_
- [ ] **T50** — The table `R<n> ↔ test`, and the independent review, with the security lens on 1, 2, 12, 22 and 23; the suites once in a Linux, or that it was not possible

## Requirement ↔ task mapping

| Requirement | Tasks |
|---|---|
| R1 | T2, T46, T48 |
| R2 | T1, T7, T9, T10, T13, T15 to T19, T21, T22, T25 to T27, T29, T31 to T35, T37 to T39, T41, T43, T47 |
| R3 | T4, T7, T9, T21, T27, T28, T39, T43 |
| R4 | T3, T4, T8 to T10, T15, T16, T18, T20, T22, T28, T30, T32, T33, T36, T40, T42, T44 |
| R5 | T3, T4, T29, T30, T46 |
| R6 | T29, T39 to T44, T47 |
| R7 | T11, T12, T14, T26, T30, T35, T36, T39 to T42, T47 |
| R8 | T10 to T14, T23 to T25, T36, T40, T42, T44 |
| R9 | T19, T20 |
| R10 | T2, T5, T6, T49 |
| R11 | T45, T46 |
