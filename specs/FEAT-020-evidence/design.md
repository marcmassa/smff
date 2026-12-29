# Design — Closing with evidence by default

> Technical decisions to implement FEAT-020. Bounds: `docs/workflow-contract.md`, `docs/factory.md`, the limit of the core (FEAT-011).

## Summary

Two new files of the core, `proof_code.py` (what Git says) and `proofs.py` (what is recorded), answer one question: what does this feature still lack to be `done`?
The transition asks it; `brief` and `workflow-check` show the answer. `check.sh` tells it what passed. The transition runs no check.

**A proof is of the code, not of the name of a commit.** The code is the list of files of a commit without the records. So a record written after
the review changes nothing, and a new line of code does.

**It asks, it does not guess** which is the work or the main line: when there is more than one candidate, it refuses and says what to write.

## One rule

The work is C, the last commit that was reviewed. **The main line received C if one of its commits has exactly the code of the commit just before it with C
merged into it, without a conflict in the code.** Git works that merge out without touching any file (`git merge-tree --write-tree`). The commits of a
rebase, known by the author, time and title of the commits of the work, count as one. A conflict only in records does not matter. From it follow the three gates of the end:

| Gate | What it asks | What it does not accept |
|---|---|---|
| `merged` (R9) | the main line received C | something more in the merge or squash; a colleague's work lost (`--theirs`, `-X theirs`, the branch copied over `main`); a conflict solved by hand |
| `checks` (R10) | a whole run passed on the code of the main line in the commit that received C, or in a later one | a run on the branch, unless its code is that same one: it is when `main` had not moved |
| `review` (R11) | the last thing recorded for C is `approved` or `waived`, and the branch, here and in `origin`, has no other code than C, or only the main line brought into it | commits or changes without commit after the review |

A fast-forward puts C itself in the main line, so C counts as received. A clean rebase, or `main` brought into the branch without a conflict, needs no second review.
The last 200 commits of the main line since both parted are looked at: first the files that each one changes, in one call to Git, and the merge is worked out only
for the ones that change nothing but files of the work.

**What was solved by hand** is reviewed in the main line: `git show --remerge-diff <merge>` shows only what a person changed in that merge, and `--revision main` records it.
That is refused while a local branch with the name of the feature has work that `main` lacks (R7), or it would close a feature that is not merged.

The rule cannot tell a commit made on the main line after C from work of another feature. So `done` says how many commits came after (`commits_after_it`) and where else there is
work that the main line lacks (`not_in_the_main_line`: worktrees first, then branches, newest first). After a fast-forward, if the branch is gone too, it is refused.

## Affected Files

| File | Action | Reason |
|---------|--------|-------|
| `.agents/schemas/modules.json` | modify | `spec_links.py`, `spec_scope.py` go to `fleet`; `git_candidate.py`, `workflow_commands.py` to `team`; `workflow-review` becomes a command of the core |
| `.agents/lib/git_state.py`, `git_candidate.py` | modify, create | seven functions that only `team` uses leave the core |
| `.agents/lib/workflow_cli.py`, `workflow_commands.py` | modify, create | the twelve commands that only `team` has leave the core; `workflow-review` without a policy |
| `.agents/lib/workflow_store.py`, `workflow_updates.py` | modify | `rollback_incomplete`, `_journal_entries` go to the second, of `team` |
| `.agents/lib/spec_text.py`, `evidence.py` | modify | `requirement_ids` and its two patterns go to the second, of `team` |
| `.agents/lib/{workflow_managed,trusted_candidate,trusted_verify,handoffs}.py`, `optional.py` | modify | take them from there; the refusal of a command without its module, for `workflow_cli.py` too |
| `.agents/lib/proof_code.py` | create | core: settings, code of a commit, what passed, the work, the main line, what it received |
| `.agents/lib/proofs.py` | create | core: the proof file, the review, what is missing |
| `.agents/lib/checks/options.sh`, `result.sh` | modify | say what a run begins with and how it ended (R4, R5) |
| `.agents/lib/workflow.py`, `workflow_ops.py` | modify | the gates and the mark |
| `.agents/lib/workflow_check.py`, `session_brief.py` | modify | R3, R14, R15, R16 |
| `.agents/lib/integrate.py` | modify | the main line of the project; a tree that `verify` had passed is noted too |
| `.agents/commands/{approve,implement,done,status}.md`, `AGENTS.md`, `.agents/INSTALL.md`, `.agents/bootstrap.sh` | modify | the steps (R19); in the help, one line is reworded and not longer |
| `docs/{workflow-contract,sdd,factory,framework-overview,framework-customization,maintenance}.md`, `README.md` | modify | they say today that nobody asks for it |
| `tests/test_proofs_{runs,work,received,start,end,shown}.py`, `tests/test_proofs.sh`, `tests/run-suites.sh` | create, modify | tests |
| `tests/test_workflow_{characterization,commands,safety}.py`, `test_modules.py`, `test_modules_{core,policy,missing}.py`, `test_spec_dir_gates.py`, `test_docs_contract.py`, `test_activity_reports_check.py`, `test_evidence_gate.py` | modify | 28 tests of the first ten fail with the prototype, and none of the others that were run: they start without approval, finish without proofs or read the commands without the module. The last one takes `requirement_ids` from its new file |

## Interfaces and data

```
workflow-review --feature-id ID --decision approved|changes_requested|waived --reviewer WHO --evidence-ref WHERE
                [--reason WHY] [--revision BRANCH-OR-COMMIT] [--only-records]
"proofs": {"approval": true, "checks": true, "merged": true, "review": true, "main_line": "develop"}     # all optional
```

`workflow-review` exists for teams, with these names; under a `team_policy` it stays as it is, needs `--role` and refuses the three new options.
A waiver is `--decision waived`: `--reviewer` is the owner.

`progress/proofs/<name>.json` is written under the workflow lock, before the status: if something stops in between, the transition can be repeated.

```json
{"format_version": 1, "feature_id": "FEAT-001", "since": "<commit>",
 "review": {"decision": "waived", "reviewer": "Ana", "reason": "one line of text", "evidence_ref": "chat, 23 December", "branch": "feat/total",
            "revision": "<commit>", "code": "<digest>", "at": "…", "only_records": false, "assurance": "declared-not-authenticated"},
 "closed": {"off": [], "merged": {"commit": "<commit>", "into": "main", "commits_after_it": 0}, "not_in_the_main_line": "nothing",
            "checks": {"commit": "<commit>", "at": "…", "full": true}, "project_checks": 3, "not_required": ["ios"]}}
```

`feature_list.json` gets only the mark `"proofs": 1`: with it, a lost file is a refusal, not an old feature.

What passed is in `smff/checks.json` inside the Git folder that the worktrees share: `{<digest>: {commit, at, full}}`, the 50 newest, with a lock. It is of this machine and
is not committed: another person who closes the feature needs a run there. A run that fails takes away the pass of that code. Without Git it is `.harness/checks.json`.

## Algorithm / Flow

- **Start** (R1, R2, R18): the spec as today → a person's approval → one main line → mark and proof file → status.
- **Start not noted** (R12): by hand, or by a version before this one: they look the same, so there is one way for both. `workflow-transition --target in_progress` on a
  feature that is `in_progress` without the mark asks for the approval, notes the start with `since` unknown, and runs no hook nor counts `maxConcurrent`. A blocked one does it when it comes back.
- **Where the work began** (`since`) is where it left the main line, not `HEAD` at the start: code written before the start counts as work.
- **Review** (R6 to R8): the work must be committed and have other code than where it left the main line. `--only-records` says that it has not, and is compared with that same
  commit, also when `since` is unknown. If then the work is already in the main line, it is refused: the review is recorded without it.
- **Waiting** (R3): `approved` or `waived` frees the place for the next feature while a pull request waits. If changes are asked for, it takes its place back: a third one does
  not start. `./check.sh` does not fail for it, or the fix could not be checked.
- **End** (R13): tasks and spec as today → `judge` → everything that is missing in one refusal, or the proof file and then the status. `workflow-validate --target done` says it without changing anything.
- `verification.require_full_before_done`: only a `--full` run counts for R10, on the main line and no longer on `HEAD`.

**A run counts** if it was whole, nothing was left to commit when it began (new files too), and at its end the commit and its files are the same. Otherwise one `[WARN]`
line, which `--quiet` shows: `this run does not count as a proof: not committed when it began: scratch.txt`.

## The order of `/done`

1. `trace`, look at the changes, commit, and `./check.sh --quiet` on the branch. **Checks come before the review**, so a failure is not found after it.
2. The review, by an agent that did not build it. If it asks for changes: record `changes_requested`, fix, run the tests, and give the reviewer only `git diff <seen> <now>`.
3. `./check.sh --quiet` again if code changed. Record `approved` once, for the last commit. Tick the closing tasks and commit: records make nothing old.
4. Bring it to the main line: `integrate` with `factory`, which runs the full verification of the merge; without it, `git merge --no-ff`. **Do not delete the branch yet.**
5. On the main line, `./check.sh --quiet` only if it had moved and `integrate` was not used. Then the transition to `done`, commit the records, and only now delete the branch.

**A main line that only takes pull requests** (Q1): after step 3, push and open it. The next feature can start. When the server has merged it: fetch, `git switch` to the main line,
pull, and step 5. The records of the end go in the first commit of the next branch, or in a small pull request.

**Small fixes.** With `factory`, `/fix`, which asks for no proof. With several candidates for the main line, `integrate` now asks once for `main_line`, where before it took `main`. A `develop` that is
only in `origin` counts too: whoever clones such a project has only `main` here, and the work would go to the wrong one. Without `factory`, the same by hand: a branch,
a test that failed, `./check.sh`, merge. A fix is not in `feature_list.json`, and the gates look only there. `AGENTS.md` will say it in one line.

**Two features in one branch:** review it once, at its end, and record it for each, the second with `--revision`.

## Every case

Run on a prototype in invented projects, with the core alone or with `factory`. "Refused" is the transition to `done`, unless another command is named.

| Where the work is | Result |
|---|---|
| Nothing built here and the work in `wip`: in a branch, in `origin`, in a worktree without commit, or detached | refused; names the place |
| The same, `--revision main`; with another commit on `main` | `workflow-review` refused; recorded, and names that place (a limit) |
| `feat/total` not merged, `--revision main` | `workflow-review` refused: that branch has work that `main` lacks |
| Several branches with the name | refused; names them |
| Work done straight on `main` | refused; allowed with `--revision main` |
| `feat/total` merged, `feat/total-2` not | allowed; says that `feat/total-2` is not in the main line |
| Code written before the start; only records, also with `main` brought in or `since` unknown | reviewed as work; allowed with `--only-records`, refused if there is code |
| `main` and `develop`, also only in `origin`; `master` with `factory` | the start is refused until `main_line` says it; `integrate` and `done` use `master` |

| What the main line received | Result |
|---|---|
| Fast-forward, merge, squash, rebase of several commits, cherry-picks; the same file changed elsewhere, or renamed on `main` | allowed; if `main` moved, after a run there |
| **A colleague's change lost**: `--theirs`, `-X theirs`, the branch copied over `main`, a binary in conflict | refused, all four |
| Conflict in the code solved by hand, also only in a list of changes; a folder renamed on `main` | refused; allowed once `main` is reviewed |
| Conflict only in records, or in another folder of the repository; `merge=union` | allowed |
| A commit after the review, or a colleague's push, in the merge or squash; a commit left out of a rebase | refused |
| Fast-forward with a later commit: branch kept; deleted | refused; refused until `main` is reviewed or the branch is named again |
| `main` brought into the branch, once or three times; the same with a conflict solved by hand | allowed; refused |
| Another branch brought into the branch after the review, `--no-ff`; with a fast-forward | refused; allowed (a limit) |
| Merge queue: each branch on the one before, merge or squash; `integrate --queue` with two branches | allowed |
| Merge queue that joins two branches in one commit (a squash or an octopus) | refused; allowed once `main` is reviewed |
| A second part, squashed over the first, on the same lines | refused; allowed once `main` is reviewed |
| `eol=crlf`, `core.autocrlf=true` with the spec files in LF; `main` normalises line endings after the branch began | allowed; refused, or allowed with `merge.renormalize` set in the repository |
| LFS pointers, without `git-lfs`: one side changes it; both change it | allowed; refused |
| A submodule; a merge that is reverted, and then only its code; `main` rewritten after the merge | allowed |
| A server merges the pull request, `main` moved there | refused before the fetch; after it, asks for a run on `main`; then allowed |
| A fresh clone without the reviewed commit; a shallow clone | refused: `git fetch origin <commit>`, or review `main`; refused: `git fetch --unshallow` |

| Checks, review and settings | Result |
|---|---|
| A run with a new file, a partial run, a check that changes a file, no Git and a file appears | it says that it does not count; refused |
| A pass and then a failure of the same code; a check that fails after the review and is fixed | the pass is forgotten; refused, with the `git diff` to review |
| `verify` had passed the tree and `integrate` reuses it | allowed |
| `require_full_before_done`, a plain run; `verify`, or `integrate` from a worktree | refused; allowed |
| Waiting for its merge, `maxConcurrent` 1; then changes are asked for | the next feature starts; a third does not, and `./check.sh` passes |
| Two features in a branch, the first reviewed halfway | refused; reviewed at its end for each, both allowed |
| Waiver without a reason; with it | `workflow-review` refused; allowed, and `workflow-check` names it |
| `in_progress` by hand; `done` with its proof file lost | refused, and `workflow-check` and `brief` name it; `workflow-check` and `./check.sh` fail |
| An installed project updates: in progress; merged before; blocked; `done` | noted, then allowed; allowed with a waiver; noted when it comes back; nothing asked |
| A check that cannot run here (Q4) | `./check.sh` fails; with `"required": false` in the branch, allowed, and `workflow-check` names it |
| Each gate off (R17); wrong settings (seven kinds) | that proof is not asked for, and it is seen; `./check.sh` or the start fails and says which |
| Git before 2.38; with `"merged": false` | refused, and says why; the rule is not run, and `main` brought into the branch asks for a new review |
| No Git; a folder of a larger repository; no spec; reopened | the same proofs (without Git, not `merged`) |
| `brief` when Git is slow | in one second it names the command that says it |

## Error Handling

| Condition | Response |
|-----------|-----------|
| Git is older than 2.38 | refused and says it. Way out: update Git, or `"merged": false` |
| The clone is shallow, or lacks the reviewed commit | refused, each with its own way out |
| `proof_code.py` fails inside `check.sh` | the result of `check.sh` does not change; the `[WARN]` line gives the error |
| A run cannot take the lock in 10 seconds | the same: it was not kept |
| The proof file is broken or of another format | the command is refused and names it |

## What this cannot prevent

An agent that can edit files can also write an approval or a waiver that nobody gave, change the settings or `checks.json`, say `--only-records` or name a commit that is not the work.
No local tool prevents that: names are declared, not authenticated. But skipping a gate now takes a false statement with a name, in a file that Git keeps, and
not just forgetting. Who needs more has `team`. `docs/workflow-contract.md` will say this, with the limits that remain:

- **A branch with another name.** With the work in `wip`, `--revision main` is not refused: SMFF cannot know that `wip` is this feature, and only names it.
- **A check that depends on a file that Git ignores** passes here and can fail elsewhere. Only the full verification (`verify`, `integrate`) starts from a clean copy.
- **A branch deleted before `done`**, whose later commits went in with a second merge; and, with a fast-forward, another branch that was brought into this one after the review.
- Nor is it known that a test is good, that a review was deep or that the work was reverted later. A `pending` feature written `done` by hand looks like one that closed before.

## Size and cost

The core has 5,841 lines of 5,900. The prototype has **5,839** by the repository's own test: about 500 lines leave the core and as many come. With the 15 of FEAT-014, 5,854: **46 lines are free and no limit
changes**. `proof_code.py` has 15.5 KB and `proofs.py` 12.1 KB, of 20,000 bytes.

`bootstrap.sh` has 19,987 bytes in the branch of FEAT-014, of 20,000. This feature only rewords the line of `workflow-review`, and shorter: `Record a review, or who waived it`.

**The cost for each feature:** one approval noted, one or two whole runs of `./check.sh` (the second only if `main` moved), one review recorded, and a file of 1 KB in Git.

Measured with 8,000 files and `main` 200 commits ahead: 0.8 s a transition to `done`, merged or not, and 0.7 s `brief`. At worst, 5 s: the 200 commits change a file of the work, or none of them passed a run.

## Discarded Alternative

**Files that the work changed are the same in the main line** (the first version): it accepted a merge or a squash that brought more. **The code of any earlier commit with C merged** (the second): it
accepted a merge that lost a colleague's work. **`HEAD` when no branch has the name:** it closed features
with their work elsewhere. **The rules of before for what was in progress:** a start by hand took the easy ones. **A module of its own:** then it is not a default.
**The transition runs the checks:** it repeats what passed. **Proofs of the commit:** each record would make them old.

## Risks and Edge Cases

- The server may merge in another way than Git here (another version, a merge driver, `merge.renormalize`): then it is refused. Way out: review `main`.
- After a rebase that is not pushed, the old branch in `origin` counts as code without a review: push it.
- `feature_list.json` has 19,346 bytes in the branch of FEAT-014 and 19,913 in `main`: the entry of FEAT-020 (about 430 bytes) fits only after that branch is merged. So this one starts after it.

**Left for later:** evidence of a team in other languages than Python and shell (backlog); the proofs in the panel (another feature).
