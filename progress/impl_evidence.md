# Implementation log — evidence (FEAT-020)

## Phase 1 — Room in the core, and what passed

519 lines left the core (5,850 to 5,331); with the two new files it has 5,504 of 5,900. Tests: `tests/test_proofs_runs.py` (with `tests/proofs_support.py`,
for all the files of this feature) and `ApartTests` in `tests/test_modules_core.py`.

### What each function gives
- `proof_code.settings(root)`: `{approval, checks, merged, review: bool, main_line: name or None}`; ValueError for wrong settings. The one
  contradiction is `"checks": false` with `verification.require_full_before_done`
- `proof_code.code(root, commit)`: the digest of the code of a commit; without `commit`, of the files that are there, for a project without Git
- `changed(root, a, b)`, `alike(root, a, b)`: the files of code that differ between two commits or trees, relative to the project
- `waiting(root)`: the files of code of that folder that are not committed. `listed(names)`: some of them in one safe line
- `shared(root)`: the Git folder of all the worktrees; None without Git; ValueError when there is one that Git does not read
- `proof_runs.runs(root)`: `{digest: {commit, at, full}}`. Whether a code passed is `runs(root).get(code(root, commit))`

### Decisions
- A record that is not committed does not stop a run from counting: records are not code
- A whole run that fails takes the pass away also when a check changed files meanwhile; one that began with something not committed says nothing of the commit
- A run with `--group` says already that it is partial and delivers nothing: it gets no second line
- `specs/templates/` is code: those are not the files of a spec
- A run of the suites in the tree of `verify` writes in the same list as the others, because they share the Git folder

### Differences from the design
- `begin` and `end` are in a file of their own, `proof_runs.py`, with the list of what passed: with phase 2 one file would pass 20,000 bytes
- `safe_fs.workflow_lock` takes the name of its lock, and tries twice to create it: on macOS two processes that create it at once can get "no such file"
- `workflow-review` stays a command of `team` until phase 3 gives the core its own
- The export of all the modules said 2,000 KB and had grown before this feature: the table has the sizes of today
- The 25 free lines of T1 are measured, not a test: a test would be a second limit

## Phase 2 — Where the work is, and what the main line received

All in `proof_code.py`. Tests: `tests/test_proofs_work.py` (R6, R7, R11, R18) and `tests/test_proofs_received.py` (R9).

### What each function gives
- `main_line(root)`: the name of the branch: of the settings, then of `HARNESS_MAIN_BRANCH`, then the only one that exists. ValueError says what to write
- `work(root, name, named=None)`: `(branch or None, commit)`. ValueError for none or several, with the places. A commit that is named gets the
  branch with the name of the feature that has it, so that `unseen` sees what comes later in it
- `elsewhere(root)`: `[words]`, at most ten; a worktree goes by the name of its folder, never its path: the text can go to a proof file
- `received(root, commit)`: `{commit, into, commits_after_it}` or None. ValueError for a commit that is not here, a shallow clone and a Git before 2.38
- `left_at(root, commit)`: where the work left the main line; None when it is itself in that line (after a fast-forward): then use `since`
- `unseen(root, seen, branch)`: `[words]`, empty when nobody has to look again. For `branch` give what `work` gave when it was reviewed, None too
- `updated(root, seen, commit)`: whether `commit` is the reviewed code with nothing else than the main line. `joined(root, result, onto, commit)`:
  whether `result` has exactly the code of `onto` with `commit` merged into it
- With `"merged": false` nothing asks Git to merge: phase 4 must not call `received` then
- None of these looks for the case without Git: ask `shared(root)` first

### Decisions, all towards "not received"
- A fast-forward: each merge after the reviewed commit in the main line that brings something from before it must be an exact merge too. The main line brought into
  the branch by a merge that lost work, and then a fast-forward, looks in Git the same as a fast-forward and then the merge of another feature. So that
  other merge, when a person solved a conflict in it, stops this feature too, until the main line is reviewed
- Commits of a rebase count as one from the first; with other code between them, only when all of them come together again. One by one, the last
  would hide a conflict that was solved wrong in the first. Cherry-picks with a commit of a colleague in between are refused
- A merge that brings no code looks for the squash or the picks that brought it, and judges those
- A conflict that Git tells only in words, without a file (a folder parted in two), counts as a conflict

### Differences from the design
- `joined` answers yes or no; it does not give the merged files
- The branch gone after a fast-forward counts any later code of the main line, of another feature too, as R11 says

### Limits
- When a part of the work came before in another commit of the main line that lost something of a colleague (a file copied, one commit picked with
  `-X theirs`), and the whole then comes exactly, it is received: the rule looks at one commit. It was seen 4 times in 1,200 invented histories
- `git reset` of the main line to the branch looks the same as a fast-forward

### Measured
- 8,000 files and 200 commits of the main line in a file of the work: 3.8 s when it is not received, the worst case; `elsewhere` 0.1 s
- Invented histories, compared with what each side wrote, by a script that is not in the repository: 1,430 with merges, squashes, picks and copies, 4 wrong,
  all of the first limit above; 1,200 where the branch took the main line in and was merged, none wrong, and none refused that was right
- The core has 5,715 lines of 5,900: 185 are left for phases 3 to 5. If they are not enough, `commit_transition`, `_begin` and
  `_allowed_journal_path` in `workflow_store.py` (about 45 lines) are used only with a work record, and could go to `team`

### Tests of before that phase 1 broke, repaired with phase 2
- `test_docs_contract.py` asked for the commands after it took `.agents/lib` out of the path: the commands of `team` are loaded then
- `test_activity_reports_check.py` took "there is no `.git/smff`" for "there is no log": what passed is in that folder too, so it looks for a log

## Phase 3 — The start and the review

`proofs.py` is new. Tests: `tests/test_proofs_start.py` (R1, R2, R3, R12, R17, R18), `tests/test_proofs_review.py` (R6, R7, R8, R11), in a suite of
their own, `test_proofs_flow.sh`. `FeatureTest` of `proofs_support.py` has the repository with features for them.

### What each function gives
- `proofs.noted(root, feature)`: whether its start was noted and its file is there. `decision(root, feature)`: the one of its last review
- `proofs.check_start(root, feature, approval)`: ValueError when it cannot start. `start(root, feature)` writes the file and gives the mark
- `proofs.review(root, feature, decision, reviewer, ...)`: writes the last review; `workflow_ops.review_unmanaged` calls it under the lock
- `proof_code.behind(root, feature, commit, before)`: the branch with work that the main line lacks, while `commit` is in that line (R7)
- `proof_code.uncommitted(root, seen, branch)`, `exists(root, commit)`: parts of `unseen` and `received` that others ask too

### Decisions
- R7 also looks at the branch, or the commit without a branch, of the last review: a refusal says "review main", and with the work in `wip`,
  reviewed and not merged, that would have closed it
- A commit from before the start is nothing new, whatever its code
- `workflow-validate --target in_progress` asks for the approval too: `/implement` runs it first, so a start by hand is seen there
- Noting a start of before is no event in the activity log: the status does not change
- `workflow-check` leaves out of `maxConcurrent` a feature with any review, not only those that wait: with changes asked for, both go on
- A feature that starts again after `done` has a new file, without its review. One that comes back from `blocked` keeps the one it had

### Room in the core
- To `team` (`workflow_io.py`): the journal of two files, `validate_record` and `create_exclusive`. The core reads what a work record says only
  under a policy; without one, that there is one is already a refusal
- To `fleet`: `export.py`, the two steps of `export` that were in `optional.py`, which calls it with the same options and messages

### Differences from the design
- `workflow-review` without `--role` under a policy ends with 1 and says it, not with 2 and the usage: the option is of the core now
- In a repository without a commit nothing starts: there is no main line yet, and it says to make the first one

### Limits
- `feat/total` made from a main line that moved after the start, with nothing in it, looks as one that came in with a fast-forward: a review of it is recorded

## Phase 4 — The end

Tests: `tests/test_proofs_end.py` and `tests/test_proofs_gates.py` (R2, R6, R9, R10, R11, R12, R13, R17, R18), with `end_support.py`, in the suite `test_proofs_end.sh`.

### What each function gives
- `proofs.judge(root, feature, full, named)`: (what is missing, each with its way out; what closes the feature). Exactly one of the two has something
- `proofs.close(root, feature, closed)`: writes `closed` in the proof file, before the status: stopped in between, it can be repeated
- `closed` has `off`, `merged` (`commit`, `into`, `commits_after_it`), `checks` (`commit`, `at`, `full`), `not_in_the_main_line`, `project_checks` and `not_required`: what the
  lines of phase 5 need. `mutate_transition` and `validate_transition` give it too
- `proof_runs.note(root, commit)`: a full run that passed on this code, for `integrate`

### Decisions
- With `"review": false` the work is the branch with the name, or `workflow-transition --revision`
- Without a policy `require_full_before_done` is one more proof: a run of `./check.sh --full`, `verify` or `integrate`, on the main line. It no longer asks for
  HEAD to be verified, and it comes after the unfinished tasks. With a policy nothing changes
- `integrate`, `--drain` and `--status` use the main line of the project; `HARNESS_MAIN_BRANCH` and `--into` still name another
- The commands of a refusal are between backticks. `AdviceTests` runs each one as it is written, in every order, up to four in a row, from three
  beginnings: some orders end, and all those that end have the work in the main line

### Tests of today
- `test_modules_core` and `test_modules_policy` go to `done` with real proofs, with Git and without it. Those of the structural gates turn the other gates off

### Limits
- In a clone without the reviewed commit, a review of `main` is recorded: nobody can compare it there
- When Git cannot answer a question (an old Git, a shallow clone) that is said, and what depends on it is not judged until it is solved

## Phase 5 — What is seen, and the instructions

Tests: `tests/test_proofs_shown.py` (R14, R15, R16, R18), in the suite `test_proofs_end.sh`, and `tests/test_proofs_texts.py` (R19), in `test_proofs_flow.sh`.

### What each function gives
- `proofs.exceptions(root, features)`: the line `[WARN] not as usual: …` of `workflow-check`, empty when there is nothing; ValueError for a wrong setting and for a `done`
  that its proof file does not explain. It is a warning so that `./check.sh --quiet` shows it
- `proofs.to_finish(root, feature, building, ticked)`: the line `to finish:` of `brief`: the first words of each thing that is missing. Git has one second; then the command
  that says it

### Decisions
- A feature without a spec has nothing left to build from its start, so its line is always there. With only tasks of `Closure` left, nobody has to build more
- `workflow-check` looks only at the settings: which branch is the main line is asked by a start and an end. A clone for a check may not have that branch
- `brief` and `workflow-check` say nothing of this under a team policy
- The review of an agent that did not build the feature closes it, as the design says. The roles `reviewer` and `architect-qa`, and `/done`, said that only a human gives it: that stays for a team policy only

### Differences from the design
- Changed too, because they said the opposite: the three roles, the description of `reviewer` in the manifest and a row of `docs/framework-workflow.md`
- In the order of `/done`, the run on the main line is not guessed: the transition says whether it is missing
- With pull requests, the next feature starts from the branch that waits, not from the main line (the trial says why)
- Under a team policy, the tasks of `Closure` are ticked before the evidence and not after it: a change in `tasks.md` made the candidate another one

### The core
5,895 lines of 5,900. `INSTALL.md` has 17,486 bytes of 17,500 and `bootstrap.sh` less than before.

## Trial — two projects, following the texts to the letter (T21)

| Project | What was done | Result |
|---|---|---|
| With `factory`, installed from the version before, with a feature in progress without an approval | updated with `--render`; noted with `/approve`; changes asked for once; `integrate` | `done`; its file has `since` unknown |
| The same, next feature | in a worktree, with a commit of a colleague in `main` meanwhile | `done`, with one run of `./check.sh` and the one of `integrate` |
| The core alone | `git merge --no-ff`, with `main` moved before the merge | refused once, for the run on `main`; then `done` |
| The same, with a bare repository as its server | a squash and a merge made there, each after a commit of a colleague; the second feature built while the first one waited | both `done` |
| Both, a feature that conflicts with `main` | the conflict solved in the branch | asked for another review; then `done` |

Where the texts made the agent stop or guess, and what they say now:
- `/done` said to leave the last records for the next branch. With the next branch already open, Git refused to change to it. Now the transition runs in that next branch
- `/done` sent the agent back to `main` to start the next feature. There the one that waits still looks `pending`, so `/spec` would take it again. Now it starts from the branch that waits
- `/approve` said "on the main line", also for a feature that was in progress, whose records are in its branch
- The update was made in the branch of the feature, and 33 files of SMFF were code for its review. `docs/maintenance.md` says now to do it on the main line

Seen and left: an update from the version before notes that "the module 'fleet' leaves" in a project that never had it, for two files of the core that are of `fleet` now.

## Traceability R<n> ↔ test (T22)

Each test has its requirement in its name (`test_r14_…`). `trace --feature-id FEAT-020 --base 78390ea` prints the whole table: 19 requirements, all with tests. It is too long for this file.

## Corrections of the independent review (phases 1 to 4)

| Finding | Now |
|---|---|
| 1. `done` with code that no run passed | A run counts from the first code that the main line itself had with the work: a merge made in a branch is not one. A code that passed and failed later counts no more, and `integrate` runs it again |
| 2. A merge that left the work out | When a merge in the main line left out the whole work, no review of that line is recorded; the way out puts the work on it again with a rebase. What was left out in part, or in the branch, is told to the reviewer (`left_out`) |
| 3. Files hidden from Git | `skip-worktree`, `assume-unchanged` and a sparse checkout: the run does not count, and says which file |
| 4. A Git folder in another place | The first worktree is asked of Git |
| 5. Several merge bases | All of them are looked at; `left_at` prefers the one in the first-parent line |
| 6. A build inside a submodule | Its new files do not matter; its modified files and its commits do |
| 7, 12. Worktrees | One without its `.git` is not one; a line break in its folder is read, or refused by a Git before 2.36 |
| 8, 9. Names | Shown with `listed`, quoted in commands; a name that cannot be shown is given by its commit |
| 10. An old Git | It is asked first for what it cannot do, so the refusal has its way out |
| 11. Two features with one name | The second one cannot start, nor touch the proofs of the first one |

### Decisions
- For 1, "the newest merge" alone would ask for a new run after each merge of a colleague: the log of the main line says which commits it had. Without that log, the newest merge
- For 2, a partial loss looks the same as a squash with a conflict solved by hand: to refuse it would stop a correct project. No waiver: it would close a feature that is not merged
- After such a merge, when all the files of the work changed again in the main line, the loss is only told: to refuse it would stop who put the work back with changes
- Room: `install_record.py` and what release asks of a candidate went to `fleet` and `team`; `proof_places.py` comes from `proof_code.py`
- An order cannot waive a review (R8, approved later): the same check as for the approval of a spec, before the policy is looked at
- An update says that a module leaves only when the project had it, by its own catalogue. A core file that went to a module that is not there is
  removed with this reason: a project from `78390ea` without `fleet` was told that it leaves

### Limits
- A fast-forward to a branch whose own merge left the work out, when nobody had reviewed the work before, is not seen
- `git branch -M` gives the main line the log of another branch, so its commits count as had by the main line
- New files without commit inside a submodule are not seen. A hidden file never counts, even with the same content
- From another worktree of a repository with its Git folder in another place, Git does not say where the first one is

### Second round of the review

- What the log of the main line says counts only back to the first commit that this line no longer has: after a `reset`, an `amend` or a rebase,
  the earlier entries are of code that it lost. In doubt a run is asked for, and one on the main line is enough
- `integrate` reuses a verified tree only when a whole run of that code is kept as a proof; if not, it verifies again. It writes no proof of its own
- Folders are compared with `samefile`, so other capitals on a Mac are the same folder
- `done` also looks at the merges of a first part of the work: one that left out all of it is said, unless the branch changed those files later.
  What a merge left out of a first part only in part is not said by `done`; the review of the main line says it (`left_out`)
- `progress/` ignored by Git: `/done` asks for `git add -f` of each proof file. Nothing refuses it before

### Third review
- A merge that keeps the side of the main line after a squash had brought the work is no loss: `left_out` asks `_copied` first
- When the main line is right without the work, only a person can say it: the refusal and "Ways out" name `"merged": false` until the feature ends
- For later: `_joins` has no limit of commits (800 merges in the main line since the branch began: `done` takes 6.8 s)

### Review (2026-12-26)
An independent agent, security lens, four passes in its own clone: 12 findings (one blocker), then 8, then 2, then approved commit 6e6b4a5. Not looked at in any
pass: an active team policy from end to end, a real old Git, Linux, real LFS, `update-restore`, `--render`, `/implement` with worktrees and sub-agents.
