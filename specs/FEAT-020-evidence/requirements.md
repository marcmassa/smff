# Requirements — Closing with evidence by default

> Feature FEAT-020 from `feature_list.json`; this spec lives in `specs/FEAT-020-evidence/`. Today, in a project without a
> `team_policy`, a feature starts without anybody's approval and becomes `done` with failing checks, unmerged code and no
> review: only the instructions of the agent ask for them. With this feature SMFF asks for them itself. To start, a
> recorded approval of the spec. To finish, checks that passed, the code in the main line, and the review done, or waived
> by the owner with a reason. `/fix` asks for none of this; its one difference is that a project with several candidates for the
> main line says once which one it is.
>
> Each requirement is written in strict EARS and is verifiable by at least one specific test.

## Terms

- **Owner:** the person who decides about the project.
- **Records:** `feature_list.json`, `progress/`, `.harness/` and the three files of each spec. **Code:** every other file of the
  project. Two commits have the same code when those files are equal, whatever the commits are called.
- **Main line:** the branch that receives finished work: `main_line` of the settings, or else the only one that exists of `main`,
  `master`, `trunk` and `develop`, here and as last fetched from `origin`. `integrate` uses the same one.
- **Work:** the last commit of the branch with the name of the feature (`feat/total` for `total`), or of the branch or commit that is named.
- **Received:** the main line has received the work when one of its commits brought all its code, brought nothing else with it and lost nothing
  that the main line had: by a merge, a squash, a rebase or a fast-forward, without a conflict in the code (`design.md`, "One rule").
- **Whole run:** a `./check.sh` that ran every section: without `--group`, `--spec-only` or a language option.
- **Gates:** the four things that are asked for: `approval`, `checks`, `merged` and `review`. They are for projects without a `team_policy`.
- **Proof file:** `progress/proofs/<name>.json`, which Git keeps.
- **Transition:** `workflow-transition`, the command that changes the status of a feature. **`workflow-check`:** the one that looks at the state of the
  whole project, inside `./check.sh`. **`brief`:** the summary with which a session of an agent starts.
- **Module:** an optional part of SMFF (`factory`, `team`, `fleet`…). The **core** is what every project has.

## Requirements — starting

### R1 — No start without an approval
- **Pattern:** Unwanted
- IF a feature with a spec starts and no approval with the name of a person is recorded for its spec, THEN the transition
  SHALL be refused.

### R2 — The start and the end are noted
- **Pattern:** Event
- WHEN a feature starts or becomes `done`, the transition SHALL write in its proof file where the work left the main line, or what closed it.

### R3 — A feature that waits holds no place
- **Pattern:** State
- WHILE the last review of a feature in progress is `approved` or `waived`, that feature SHALL NOT count when another one asks to start
  (`maxConcurrent`).

## Requirements — the checks

### R4 — The last result of each code is kept
- **Pattern:** Event
- WHEN a whole run ends, `check.sh` SHALL keep whether that code passes, for all the worktrees of the repository.

### R5 — A run that does not count says so
- **Pattern:** Unwanted
- IF a run passes and does not count as a proof, THEN `check.sh` SHALL say so and why in one line, also with `--quiet`.

## Requirements — the review

### R6 — SMFF does not guess where the work is
- **Pattern:** Unwanted
- IF no branch, or more than one, has the name of the feature and nobody names the work, THEN `workflow-review` and the
  transition to `done` SHALL be refused and list where there is work that the main line lacks.

### R7 — A review is of something new
- **Pattern:** Unwanted
- IF the work has the same code as where it left the main line and nobody says that it changes only records, or it is the main line
  while a local branch with the name of the feature has work that the main line lacks, THEN `workflow-review` SHALL be refused.

### R8 — A waiver has an owner and a reason
- **Pattern:** Unwanted
- IF a review is waived without who waives it, why or where they said it, THEN `workflow-review` SHALL be refused. IF it is waived inside an
  order, THEN it SHALL be refused too, and SHALL say that the owner waives it outside the order.

## Requirements — finishing

### R9 — The main line received what was reviewed
- **Pattern:** Unwanted
- IF the main line has not received the work as it was reviewed, THEN the transition to `done` SHALL be refused.

### R10 — The checks passed on the main line
- **Pattern:** Unwanted
- IF no whole run passed on the code that the main line had when it received the work, or has had since, THEN the transition to
  `done` SHALL be refused.

### R11 — No code without a review
- **Pattern:** Unwanted
- IF the branch of the work has code, committed or not, that no approval or waiver of the review has seen, or that branch is gone and the
  main line went on from the reviewed commit with more code, THEN the transition to `done` SHALL be refused.

### R12 — A start by hand does not finish
- **Pattern:** Unwanted
- IF the start of a feature was not noted, THEN the transition to `done` SHALL be refused and say how to note it.

### R13 — A refusal says everything that is missing
- **Pattern:** Event
- WHEN the transition to `done` is refused by R9, R10 or R11, its message SHALL name everything that is missing, each with its way out.

## Requirements — what is seen, and the settings

### R14 — The exceptions are seen
- **Pattern:** Event
- WHEN `workflow-check` runs, it SHALL name the features closed with a waived review, the gates that are off, the features in
  progress whose start was not noted and the checks that are not required.

### R15 — The brief says what is left
- **Pattern:** State
- WHILE a feature in progress has no task left to build, or no noted start, `brief` SHALL say in one line what it lacks to finish or, when
  that takes more than one second, which command says it.

### R16 — A `done` by hand is found
- **Pattern:** Unwanted
- IF a feature with a noted start is `done` and its proof file does not say what closed it, THEN `workflow-check` SHALL fail and name it.

### R17 — A gate can be turned off
- **Pattern:** Optional
- WHERE `"proofs"` in `.agents/agentic.json` has a gate as `false`, the transition SHALL NOT ask for it.

### R18 — Wrong settings are refused
- **Pattern:** Unwanted
- IF those settings have an unknown name, a value of another kind or a contradiction, or do not say which of several branches is the
  main line, THEN a start and an end SHALL be refused and say which setting to write.

### R19 — The instructions follow
- **Pattern:** Ubiquitous
- `/approve`, `/implement` and `/done` SHALL ask for each proof in the order of `design.md`, and leave a waiver to the owner alone.

## Traceability with Acceptance Criteria

| Acceptance Criterion | Covered by |
|----------------------|--------------|
| Nothing starts without a recorded approval | R1, R2, R12, R14 |
| Nothing ends with failing or unrun checks, unmerged code or no review | R4, R6, R7, R9, R10, R11, R16 |
| Only the owner waives, with a reason, and it is seen | R8, R14, R19 |
| Whoever is refused knows what to do | R5, R6, R12, R13, R15, R18 |
| It works with a branch, a worktree, a pull request, a folder of a larger repository, no Git and no module | R3, R4, R9, R10, R11 |
| Anyone can turn it off, and a wrong setting is said | R17, R18 |
| Small fixes stay fast and teams lose nothing | R17, R19, and the tests of what stays as it is (T16) |

## Open questions

Each has a proposal, which is what the design does.

| # | Question | Proposed |
|---|---|---|
| Q1 | When `main` only takes pull requests, when is a feature `done`? | After the server has merged it and you have fetched it. The line that says `done` then travels with the next branch, so for a while others see that feature as "in progress". The other way (`"merged": false`): `done` before the merge, in the same pull request; it can be `done` and never be merged |
| Q2 | Is it on in the projects that have SMFF already, also for what is in progress? | Yes, for all. A feature in progress is asked once, when you go on with it, for the name of who approved it, and at its end for the same proofs. What is `done` is not looked at again. Leaving out what is in progress would leave a hole: a start by hand looks the same. A project that has `main` and `develop`, also when `develop` is only in `origin`, must first write which one receives the work: until then nothing starts or ends there |
| Q3 | Can an agent write down that you waive a review, after you say so? | Yes, with your words and where you said them, as with approvals. Typing it yourself in a terminal would take you out of the conversation, and a program can imitate it. Each waiver stays in sight in `/status` |
| Q4 | A check cannot run on this machine (it needs a Mac, a key). May that feature finish? | Yes, if the project says in that same branch that the check is not required (`"required": false`): the reviewer sees it, `workflow-check` names it each time, and the proof file keeps its name. You put it back after. The other way is a waiver for each check, which is one more thing to build |
