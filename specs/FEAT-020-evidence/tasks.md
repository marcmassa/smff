# Tasks — Closing with evidence by default

> Each `##` heading is a phase: `next-phase` hands one phase to one fresh sub-agent and runs the `phase` checks when it is complete. The
> `Closure` phase is not built by the loop: `/done` does it. At the end of each phase the repository works and its tests pass: the start is
> asked for from phase 3, the end from phase 4. Tests make their own repositories, in temporary folders.

## Phase 1 — Room in the core, and what passed

- [x] **T1** — `spec_links.py` and `spec_scope.py` go to `fleet`; what only `team` uses, to that module: the functions of Git (`git_candidate.py`), the commands (`workflow_commands.py`), the rollback (`workflow_updates.py`) and `requirement_ids` (`evidence.py`); `modules.json` and the sizes in `docs/framework-overview.md`. Tests: an export without modules has none of them and passes `./check.sh`; a command of `team` says which module it needs, also straight from `workflow_cli.py`; those of the core work with a broken catalogue; the core with 25 free lines or more, FEAT-014 counted; `team` and `spec-dirs` as today _(R4)_
- [x] **T2** — `proof_code.py`: `settings`, `code`, `alike`, `begin`, `end`; the calls in `options.sh` and `result.sh` _(R4, R5, R18)_
- [x] **T3** — Tests, `test_proofs_runs.py`, with its suite `test_proofs.sh`: a run that passes, fails, and fails after a pass; a worktree and its main folder; records changed and nothing else; a plain run after a `--full` one; no Git; a folder of a larger repository; two runs at once; the 51st run; a broken file _(R4)_
- [x] **T4** — Tests: each reason for which a run does not count, with and without `--quiet`: something without commit, a new file, no commit yet, a check that changes a file, a commit meanwhile, `--spec-only`, a language; an error in `proof_code.py` changes no result _(R5)_

## Phase 2 — Where the work is, and what the main line received

- [x] **T5** — `proof_code.py`: `main_line`, `elsewhere`, `work`, `joined`, `received`, `updated`, `unseen`, `left_at`, `waiting` _(R6, R7, R9, R11, R18)_
- [x] **T6** — Tests, `test_proofs_work.py`: a branch with the name, none, several, one that is named, one that does not exist; work in a detached worktree, only in `origin`, or without commit in another folder; a verification tree is not listed; worktrees before branches, the newest first; the setting, the variable, `master`, two candidates, one of them only in `origin`, and none _(R6, R18)_
- [x] **T7** — Tests, `test_proofs_received.py`. Received: fast-forward, merge, squash, rebase of several commits and cherry-picks, with `main` moved and not; `origin` ahead; the same file changed elsewhere, or renamed; a conflict only in records or in another folder of the repository; a merge queue; line endings; LFS pointers. **Not received, because `main` lost a colleague's work: `--theirs`, `-X theirs`, the branch copied over `main`, a binary in conflict.** Nor with a later commit, a colleague's push, a conflict solved by hand, a squash with more, a rebase without one commit _(R9)_
- [x] **T8** — Tests: the branch after the review with a record, a commit, a rebase, `main` brought in with and without a conflict, another branch brought in, a change without commit, a push in `origin`; the branch gone after a fast-forward, with later commits and without them _(R11)_

## Phase 3 — The start and the review

- [x] **T9** — `start` in the transition, the mark and the proof file; to note a start that was not; `building` in the two places that count `maxConcurrent` _(R1, R2, R3, R12, R17, R18)_
- [x] **T10** — `workflow-review` without a policy, under the lock; under one, as it is, with `--role` _(R6, R7, R8)_
- [x] **T11** — Tests, `test_proofs_start.py`: no approval, one that SMFF noted without a person, one of another text, the gate off; from `pending`, `spec_ready`, `done`, `blocked` and `in_progress` without the mark, which runs no hook; two main lines; no change after a refusal; one feature waits and the next one starts, and a third does not; changes are asked for, and `./check.sh` passes _(R1, R2, R3, R12, R17, R18)_
- [x] **T12** — Tests: the code of the start, a commit from before it, code written before the start; only records, with `main` brought in and with `since` unknown, and `--only-records` with code; **`main` while the branch of the feature has work that it lacks**; each field empty; a waiver without a reason; an unknown decision; a feature that is not in progress; under a team policy, with its results of today _(R6, R7, R8)_

## Phase 4 — The end

- [x] **T13** — `judge` in the transition to `done`, with `require_full_before_done`; the refusal and the proof file; `integrate` with the main line of the project, and the tree that `verify` had passed _(R2, R9, R10, R11, R12, R13, R17)_
- [x] **T14** — Tests, `test_proofs_end.py`: each proof missing, alone and together, each with its way out; a run on the branch that is enough and one that is not; a later commit of the main line that passed; `changes_requested`; `workflow-validate` changes nothing; the transition starts no check; **the advice of each refusal, followed as it is written, never closes a feature that is not merged**; stopped between the file and the status _(R2, R9, R10, R11, R13)_
- [x] **T15** — Tests: each gate off; a Git without `merge-tree`, which with `"merged": false` is never asked to merge; a shallow clone and one without the reviewed commit; a plain run when `--full` is asked for; `integrate` on `master`, on `develop` and with a reused verification; a server that merges; no Git; a folder of a larger repository; two features in one branch; a check that is not required; a start by hand; 8,000 files and 200 commits in less than ten seconds _(R9, R10, R12, R13, R17)_
- [x] **T16** — The tests of today that start without approval or finish without proofs; what must not change: a team policy, a feature without a spec from `pending` to `done`, `/fix` with a branch and `integrate`, and the whole path with the core alone _(R1, R10, R11, R17)_

## Phase 5 — What is seen, and the instructions

- [x] **T17** — The line of `workflow-check`, its failure for a `done` without its proofs, and the line of `brief` _(R14, R15, R16, R18)_
- [x] **T18** — Tests, `test_proofs_shown.py`: a waiver, a gate off, a start by hand, also in `./check.sh --quiet`; a `done` by hand, a lost and a broken file, one that closed before this version; `brief` with tasks to build, without them, with everything, under a team policy and with a slow Git, which takes about one second; a check that is not required; each wrong setting in `./check.sh` _(R14, R15, R16, R18)_
- [x] **T19** — `/approve`, `/implement`, `/done`, `/status`, `AGENTS.md` (with the fast path without `factory`), `INSTALL.md` and the help of `bootstrap.sh`; `workflow-contract.md` with the rule, the settings, the ways out, pull requests and what this cannot prevent; `/done` merges with `--no-ff` and deletes the branch last; the other documents of `design.md`; the entry of the backlog _(R19)_
- [x] **T20** — Tests on the text: the order of the steps of `/done`, each command and option exists, only the owner waives, `/fix` names no proof, no document says that a start needs no approval _(R19)_

## Closure

- [x] **T21** — Two installed projects in a temporary folder. One of the version before, with a feature in progress, is updated: that feature is noted and ends, and the next one goes from start to end following only `/approve`, `/implement` and `/done`. The other has a bare repository as its server, which merges a pull request. What is seen is recorded in `progress/impl_evidence.md` _(R1, R2, R9, R12, R19)_
- [x] **T22** — Document traceability `R<n> ↔ test` in `progress/impl_evidence.md`
- [x] **T23** — Hand over to the independent review (`./.agents/bootstrap.sh review-brief`), with the security lens on phases 1 to 4, and resolve its findings

## Requirement ↔ task mapping

| Requirement | Tasks |
|---|---|
| R1 | T9, T11, T16, T21 |
| R2 | T9, T11, T13, T14, T21 |
| R3 | T9, T11 |
| R4 | T1, T2, T3 |
| R5 | T2, T4 |
| R6 | T5, T6, T10, T12 |
| R7 | T5, T10, T12 |
| R8 | T10, T12 |
| R9 | T5, T7, T13, T14, T15, T21 |
| R10 | T13, T14, T15, T16 |
| R11 | T5, T8, T13, T14, T16 |
| R12 | T9, T11, T13, T15, T21 |
| R13 | T13, T14, T15 |
| R14 | T17, T18 |
| R15 | T17, T18 |
| R16 | T17, T18 |
| R17 | T9, T11, T13, T15, T16 |
| R18 | T2, T5, T6, T9, T11, T17, T18 |
| R19 | T19, T20, T21 |
