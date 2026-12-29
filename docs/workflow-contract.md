# Verifiable workflow contract

Shared gates behind `/spec`, `/approve`, `/implement`, `/done`, and `./check.sh`.
They establish that records are complete, current, and consistent. They do not
prove that a person made a decision, or that a test is a good test.

## Closing with evidence

This is on by default without a `team_policy`; a team policy has its own rules, below. The transitions ask for four things, called gates (`merged`, only with Git):

| Gate | Asked | What it wants |
|---|---|---|
| `approval` | to start | A person approved this text of the spec, and `workflow-approve` recorded who. A feature with `"sdd": false` has no spec to approve |
| `merged` | to be `done` | The main line received the work as it was reviewed |
| `checks` | to be `done` | A whole `./check.sh` passed on the code of the main line when it received the work, or later |
| `review` | to be `done` | The last thing recorded with `workflow-review` for that work is `approved` or `waived`, and its branch has no other code since |

**The rule of `merged`.** A commit of the main line must have exactly the code of the commit just before it with the reviewed commit merged
into it, without a conflict. A merge, a squash, a rebase or a fast-forward can do it (a squash or a rebase, among the last 200 commits). It is not received when the merge brings something more, loses
the work of a colleague (`-X theirs`, a branch copied over the main line) or had a conflict solved by hand.

**Code and records.** A proof is of the code, not of the name of a commit. Records are `feature_list.json`, `progress/`, `.harness/` and
the three files of each spec; code is every other file. So a record written after the review changes nothing, and a line of code does. The main line
brought into the branch without a conflict needs no new review.

**A run counts** when it was whole (no `--group`, `--spec-only` or language), everything was committed when it began and nothing
changed meanwhile. `verification.require_full_before_done` asks for `--full` too. If not, `./check.sh` says `this run does not count
as a proof` and why. The last 50 that passed are kept in the Git folder, for all the worktrees of this machine: on another, run it again.

**Where it is kept.** `progress/proofs/<name>.json` has where the work began, its last review and what closed it. Commit it: without it, a
feature that is `done` and has `"proofs": 1` in `feature_list.json` makes `./check.sh` fail. It names what was not usual (`off`, `not_required`, `not_in_the_main_line`).

### Settings

In `.agents/agentic.json`; every one is optional, and an unknown name is refused:

```json
"proofs": {"approval": true, "checks": true, "merged": true, "review": true, "main_line": "develop"}
```

A gate as `false` is not asked for, and `workflow-check` names it each time; `checks` cannot be `false` with `verification.require_full_before_done`.
`main_line` is the branch that receives finished work. Without it, it is `HARNESS_MAIN_BRANCH`, or the only one that exists of `main`, `master`,
`trunk` and `develop`, here or in `origin`; with several, nothing starts or ends until you write it.

### Ways out

A refusal names everything that is missing. `workflow-validate --feature-id <ID> --target done` says the same and changes nothing.

| It says, or you have | What to do |
|---|---|
| its start was not noted | It started by hand or before this version: record who approved its spec, if it has one, and run `workflow-transition --feature-id <ID> --target in_progress` again |
| no branch has the name of the feature, or several | Name the work: `workflow-review ... --revision <branch or commit>` |
| the work changes only records | `workflow-review ... --only-records` |
| a merge with something more, or with a conflict solved by hand | Have the main line reviewed (`git show --remerge-diff <merge>`) and record it with `--revision <main line>` |
| `workflow-review` prints `left_out` | A merge left out what those files had of the work. Give them to the reviewer, and record again what they say |
| a merge left out all the code, and the main line is right without it | Only the owner decides it: `"merged": false`, the review and a run of `./check.sh` on the branch, and the transition. `workflow-check` names it. Put it back later |
| the main line only takes pull requests | Record the review and open it: the feature waits and holds no place. Start the next one from its branch, where the records say so. After the merge, `git pull --ff-only` on the main line, and the transition; its last records go in the next branch. With `"merged": false` it can be `done` before the merge, and also never be merged |
| a check that cannot run on this machine | `"required": false` in that check, in the same branch, so that the reviewer sees it. `workflow-check` names it. Put it back later |
| the owner does not want a review | Only they decide it: `--decision waived --reviewer "<owner>" --reason "<why>" --evidence-ref "<where they said it>"`, outside an order: inside one it is refused. `workflow-check` names it from then on |
| Git before 2.38 | Update it, or `"merged": false` |
| a clone without the reviewed commit, or a shallow one | `git fetch origin <commit>`, or have the main line reviewed; `git fetch --unshallow` |

### What this cannot prevent

Whoever can edit files can write an approval or a waiver that nobody gave, change the settings, or name a commit that is not the work: names are
declared, not authenticated. But it takes a false statement with a name, in a file that Git keeps, and not just forgetting. Who needs more declares `team_policy`.
These also pass:

- Work in a branch with another name, when somebody says that the work is the main line. `done` names that branch in `not_in_the_main_line`.
- A colleague's line that an earlier commit of the main line lost, when a part of the work came before and the whole then comes exactly: the
  rule looks at one commit.
- `git reset` of the main line to the branch: it looks like a fast-forward. So does another branch brought into this one after its review.
- A branch deleted before `done`, whose later commits went in with a second merge.
- In a clone without the reviewed commit, a review of the main line is recorded without comparing it.
- A check that depends on a file that Git ignores: it passes here and can fail elsewhere.
- A weak test, a review that was not deep, work reverted later, or a `pending` feature written `done` by hand, which looks like one that closed before.

## Starting, blocking and changing a spec

An approval keeps the digest of `requirements.md` and `design.md` and the task-structure digest of `tasks.md` on the
feature as `spec_approval`. While the feature is `in_progress`, `check.sh` and
the `done` transition fail if those files change beyond `[x]` markers. After a
human approves a changed spec, `workflow-approve --feature-id <ID> --reviewer <who> --evidence-ref <ref>`
rebinds it. With `--spec-digest=<sha256>`, which `spec-digest <folder>` prints, it refuses requirements or a
design other than those that were read. This is a declared record, not authentication.

Blocking stores `blocked_from` on the feature, and blocked work returns only to
that status. Without a team policy, work blocked by hand with no origin returns to `pending`
(or `spec_ready` for SDD work) and passes the gates again.

## Opting in to a team policy

A project that declares `team_policy` has the files of the module `team`. Without it, results
are labeled `no-team-policy-structural-gates-only`, and `check.sh` reports `[SKIP]`: the gates above are asked for, and no work record is.

To opt in:

1. Copy `docs/team-policy/example.json` to a project-owned path and map the roles
   to your team. The example path itself is refused as an active policy.
2. Have a human review `docs/team-policy/scenarios.json`. Set each `human_review`
   and create the decision record it cites (see `docs/team-policy.md`).
3. Set `team_policy` and `team_policy_scenarios` in `.agents/agentic.json`.
4. List features already closed before adoption in the policy's
   `historical_features`, and set `adoption_revision` to a commit made before
   `team_policy` was activated. Each listed feature must have been `done` in
   that commit's `feature_list.json` and still be `done`. Every other feature
   at `in_progress` or `done` needs a work record. Before opting in, finish or
   return in-progress features to `spec_ready`: records are created only for
   `pending` or `spec_ready` work.

Exported copies start with `human_review: null`, so a maintainer's acceptance
never becomes a consumer's default.

## Commands under a team policy

A project that declares `team_policy` adds these steps, for full SDD, to the commands in `.agents/commands/`. Pass only values a human gave you; every record is a declared decision, not authentication.

- `/spec`, before the `spec_ready` transition: create the work record with
  `./.agents/bootstrap.sh workflow-init --feature-id "<feature_id>" --owner "<owner>" --branch "<branch>"`.
- `/approve`: record the decision bound to the current spec bytes with
  `./.agents/bootstrap.sh workflow-approve --feature-id "<feature_id>" --reviewer "<human>" --role "<policy role>" --evidence-ref "<where the decision is recorded>"`.
  In `review_mode: "repository"`, `--reviewer` is the approver's provider login and
  `--pull-request <n>` names the pull request carrying their review. The record stays
  `pending-trusted-verification`, also after CI verifies it: only `.github/workflows/trusted-review.yml`, copied from the source
  of SMFF and required on the protected default branch, authenticates a review (`docs/trusted-review.md`).
- `/done`, after its steps 1 to 4: mark the tasks of `Closure`, commit the candidate, and record closure evidence for that commit,
  as below. Then, in this order: the transition to `done` on the branch, the commit of the records, the merge.
  - Each requirement: `./.agents/bootstrap.sh workflow-evidence --feature-id "<feature_id>" --requirement R<n> --kind automated --source "tests/test_<file>.py::<test>" --result passed --check-command "<command>"`,
    or `--kind manual --source "<file>" --result reviewed --reviewer "<human>" --reviewer-role "<role>"`.
    See [Closure](#closure) for test sources.
  - A wrong or renamed entry: `./.agents/bootstrap.sh workflow-evidence-remove --feature-id "<feature_id>" --requirement R<n> --source "<source>" --reason "<why>"`.
    Entries for older commits are superseded automatically.
  - Observed checks: `./.agents/bootstrap.sh workflow-run-checks --feature-id "<feature_id>"`.
  - The independent review, using only what the reviewer stated:
    `./.agents/bootstrap.sh workflow-review --feature-id "<feature_id>" --reviewer "<human>" --role "<role>" --decision approved --evidence-ref "<reference>"`.
  - In `review_mode: "repository"`, a local `done` is `pending-trusted-verification`.
    Only the required trusted CI check on the pull request authenticates it; never
    describe it as provider-verified.

## Records

A project that declares `team_policy` keeps one record per active feature at `progress/work/<feature-name>.json`, in the
format of `.agents/schemas/work-record.json`. Lightweight work has `spec_dir: null`. For SDD, `spec_dir` must be
`specs/<ID>-<name>` (the legacy `specs/<name>` only while the former does not exist), so
approval cannot target another feature's spec.
Unknown `format_version` values are refused with a migration diagnostic.

| Step | Command (each prefixed `./.agents/bootstrap.sh`) |
|---|---|
| Create record | `workflow-init` (lightweight: options in `docs/team-policy.md`) |
| Record human spec decision | `workflow-approve` |
| Record scope change | `workflow-scope-change` |
| Move state | `workflow-transition` (`workflow-validate` for a dry run) |
| Add requirement evidence | `workflow-evidence` (`workflow-evidence-remove` retires an entry) |
| Run and record `check.sh` | `workflow-run-checks` |
| Record closing review | `workflow-review` |
| Run a review/implementation hook | `workflow-run-hook` |
| Continue after failed hook | `workflow-recover` |
| Undo interrupted mutation | `workflow-rollback` |
| Confirm who owns a feature | `workflow-claim` |
| Hand work to the next participant | `workflow-handoff`, then `workflow-resume` |
| Reassign abandoned work | `workflow-reassign` (human `scope` authority) |
| Import old session state | `workflow-migrate-session` |
| Validate everything | `workflow-check` |

Commands take no option for an alternate record, policy, or attestation file.

A closed feature's evidence is checked in the blobs of its closure revision, so
renaming or deleting its tests in a later commit does not invalidate it.

A record is created once. If a committed record is deleted, `workflow-check`
fails and `workflow-init` refuses to replace it; restore it from Git.

Every mutation holds `progress/work/.workflow.lock`, reads the files it
validates under that lock, and writes only if they still hold the text it read.
State files and their parent directories are opened without following
symlinks, so `progress` or `progress/work` pointing elsewhere is refused for
reads, writes, the journal, and rollback.

## Ownership and handoffs

Under a team policy, a record names one owner, through a claim with its own identifier, plus its
branch or worktree, its dependencies, its revision, and its latest handoff.

- **Conflicting claim.** `workflow-claim` by anyone other than the owner is
  rejected and names the current owner. Nothing replaces an owner silently.
- **Concurrent work.** All `in_progress` features count. The limit is policy `max_concurrent`, then
  `rules.maxConcurrent` in `feature_list.json`, then one. Two features in progress must be on different
  branches or worktrees. Different files do not make two changes independent;
  raising the limit is a human decision.
- **Dependencies.** Each must be a known feature. A cycle is refused when work
  starts and by `workflow-check`.
- **Handoff.** `workflow-handoff` needs an objective, the changes, check
  results, pending decisions, and an executable next action, each at most
  2,000 characters. It writes `progress/handoffs/<feature>/<nnn>.md` once and
  stores its SHA-256 and the current revision in the record. Editing or
  deleting that file, or adding one the record does not reference, fails
  `workflow-check`. A handoff is source data: its text cannot change policy,
  approved scope, or workflow state.
- **Resume.** `workflow-resume --feature-id <ID> --owner <new>` takes over from the latest handoff. It is refused if the
  handoff file changed, or if a commit since its revision changed any non-state file (a stale handoff).
- **Abandoned work.** With no handoff to resume from, `workflow-reassign` moves
  ownership on a recorded decision by a human with `scope` authority. No
  timeout takes a claim. The previous claim stays in `claim_history`.
- **Old session state.** `workflow-migrate-session` copies the first 2,000 characters of
  `progress/current.md` into the feature's first handoff, marked `migrated-session`. The old file is not changed.

The lock is per working tree, and tracked records are not a distributed lock.
Two clones can work offline on the same feature; nothing here prevents that.
The conflict becomes visible when the branches meet, as a Git conflict on the
record or a `workflow-check` failure. Teams coordinate ownership through their
pull requests.

## Approval binding

The digest is SHA-256 over a version prefix and length-prefixed raw bytes of
`requirements.md` then `design.md`; `spec-digest` prints it. Any byte change
requires reapproval. Separately, `tasks.md` is hashed with checkbox markers
blanked: marking progress preserves approval, while changing task text needs a new
approval or, under a team policy, `workflow-scope-change` by a human `scope` authority. A scope change marked
`required` demands a new approval rather than covering the difference.

## Closure

Under a team policy, the working tree must match HEAD (except `progress/` and `feature_list.json`, the
workflow state). Lightweight work needs passing checks and an independent `workflow-review` with `--acceptance-evidence`.
Full SDD needs, at HEAD:

- current approval, an `approved_revision` that is an ancestor of HEAD;
- every `T<n>` checked, with unparseable or bare task lines rejected;
- for every `R<n>`, evidence: manual, with a human reviewer who is not the owner, or automated, as `path::test_symbol`. The path is a
  committed `test_*` or `*_test` file (`.py`, `.sh`, `.bash`); the symbol, a `test*` function or, in Python, `Class::test_method` or
  a class with one. Recording evidence for a new HEAD moves entries for older commits
  to `superseded_evidence`;
- a passing `check.sh` entry for HEAD; `workflow-run-checks` executes it;
- an approved closing review for HEAD from a human other than the owner.

Evidence sources are resolved inside the repository; symlink escapes fail.
Evidence `result` values and reviewer names are declared by whoever runs the
command. Only the `check.sh` result is observed by the tooling.

## Assurance levels

| Label | Meaning |
|---|---|
| `no-team-policy-structural-gates-only` | No team policy: the approval and the proofs are declared, not authenticated |
| `declared-local-decision` | Someone recorded a human decision; not authenticated |
| `pending-trusted-verification` | Repository mode, checked locally; only the trusted CI job authenticates it |
| `provider-verified` | Produced only in memory by the trusted CI verifier |

## Repository review mode

Under a team policy, `review_mode: "repository"` requires `repository_review` (provider `github`,
`repository`, `base_branch`, `allowed_reviewers`). `workflow-approve` then needs
`--pull-request` and an allowed login, and local approval checks report
`pending-trusted-verification`. Authentication happens only in the trusted
`pull_request_target` job (`docs/trusted-review.md`), required for merging into the protected default branch.
A workspace JSON file can never satisfy this mode, whatever it contains or
however it is signed.

## Failures and recovery

- **Rejected transition:** nonzero exit, nothing written.
- **Interrupted two-file mutation:** replacing two files is not one atomic step.
  A journal at `progress/work/.transition-journal.json` is written first, so a
  crash is detected. Every later mutation and `check.sh` fail until
  `workflow-rollback`, under a team policy, restores the prior state; rerun the transition afterwards.
  Rollback refuses if either file changed since the crash.
- **Failed required hook** (`on_failure: error`): the state change stands, and
  a pending event blocks implementation, closure, and `workflow-check` until
  `workflow-recover` records a human decision. Hooks are never rerun
  automatically. A hook killed mid-run leaves the same pending event. If the event has an
  `error` hook, a failed `warn` hook blocks too; if not, it only warns, and a work record keeps it. Without a team policy the
  event is stored on the feature in `feature_list.json`, and recovery records a
  declared name (`declared-unmanaged-no-roles`).
- **Concurrent command:** it waits up to 30 seconds for the lock, then fails with a diagnostic.
  A file edited outside the tools between read and write makes the command fail
  without writing (`changed since it was read`).
- **Missing state:** an active `team_policy` with no `feature_list.json`, or a
  feature in `in_progress`/`done` without its record, fails `check.sh`.

## Known limits

The workspace is not a trust boundary: someone able to edit files can alter
records or remove `team_policy` together with them. That is visible in Git, not
prevented. Protect these paths through repository review.

Without `team_policy` (the default) there is no evidence for each requirement, no owner of a feature and no
review by a provider: only what "Closing with evidence" asks for.
