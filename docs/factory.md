# The factory: full verification and the merge queue

This page belongs to the module `factory`. It is present only when the project has it.
Two commands run the full verification outside the working tree: `verify` checks one commit,
and `integrate` merges a branch into `main` only when that merge passed. Both run
`./check.sh --full`, described in [Quality checks](quality-checks.md).

## Full verification on this machine

`./.agents/bootstrap.sh verify [REV]` runs `./check.sh --full` for a commit (default `HEAD`)
without touching the working tree and without a hosted service:

- One verification place per repository, shared by all its worktrees and outside them
  (`HARNESS_VERIFY_DIR`, default `~/.cache/harness-verify/<project>-<hash>`), holds the tree,
  the queue, the results and the logs. The commit is checked out in that tree; each run resets it
  to the commit and removes what the last run left, except build output (`target/`,
  `node_modules/`, `.harness/`, `.venv/`), so builds are incremental. `CARGO_TARGET_DIR` points
  into that tree, never at the working tree's.
- Files git ignores but the harness needs (`.agents/`, `check.sh`, `AGENTS.md`, specs, steering,
  progress, harness docs) are copied in from the worktree that queued the commit (when that one has no `check.sh`, from the
  one that drains the queue, or else from the main one); other ignored files (`.env`, build output) are not.
- Git's location variables (`GIT_DIR`, `GIT_INDEX_FILE`, ...), which a hook receives, are never
  passed to git or to `./check.sh` in the tree.
- The run takes the `verify` pool: one full verification at a time for the user across all
  projects, separate from the delivery gate, at nice 19 (and idle I/O on Linux), so
  it yields to interactive work and to `./check.sh`. macOS's background QoS is not used: it
  keeps the run on the efficiency cores, and tests with time limits fail there.
- When a check fails, its whole output is kept in `logs/<commit>/<check>.log` of the
  verification place and the run names the file; the run's own log shows only its end.
- The result is kept by commit in `verified.json` of the verification place, and its log in
  `logs/<commit>.log`. `verify --status [REV]` prints the result (exit 0 pass, 1 fail, 3 not verified).

`verify --queue [REV]` records a commit and returns at once; `verify --drain` verifies the
queued commits not yet verified, oldest first, and skips a commit that another queued commit
contains, so a branch of ten commits costs one run. One drain runs per repository: another
returns at once, and a commit queued while the running one finishes is still picked up.
Gone commits and missing programs leave the queue without a result. In Rust, a missing blob,
a busy tree or a `check.sh` without execute permission leaves the affected commit queued.
The drain reports it, tries the others and exits 2. Only a completed check can cover earlier
commits. Fix the problem and run `verify --drain` again. To drop a commit, wait until hooks and
verification are idle, then remove its entry from the array in `queue.json`.

`verify --start` (alone or with `--queue`) launches the drain in the background, in a session
of its own, logging to `drain.log` of the verification place. The session leader runs
`<python> <project>/.agents/lib/verify.py --root <worktree> --drain`, or in the Rust test
build, `<smff> verify --root <worktree> --drain`. All paths are absolute.
The Rust leader first runs `/bin/bash -pc <script> verify <id-or-empty> <smff> <worktree>`.
If `state.lock` stays busy for a second, the hook logs the id before handing it over.
If it cannot write `drain.log`, the handoff still runs with output sent to `/dev/null`.
The shell then runs `<smff> verify --root <worktree> --queue <id>` before it becomes the drain.
An order that ends must leave both processes running.

`verify --install-hooks` adds `verify --queue --start` to the `post-commit` and `post-merge`
hooks (wherever `core.hooksPath` puts them), keeping what they already hold: every commit
queues itself and starts the drain, from the user's own session, so no scheduler is needed and
no operating-system permission has to be granted (on macOS, a launchd or cron job is denied the
`Documents` folder unless the shell is given full disk access). Inside the verification tree
the hooks do nothing, so the merge commits `integrate` builds there queue nothing. A scheduler
may still call `verify --drain`, and a CI service can call the same `./check.sh --full`.

With `"verification": {"require_full_before_done": true}` in `.agents/agentic.json`, the
transition to `done` asks for the full verification: without a team policy, of the code of the main line
once it received the work, by `integrate`, `verify` or `./check.sh --full`; under a team policy, of HEAD or of a commit with the same
tree. What `integrate` verified counts for both, and needs no second run.

## From a branch to main

| When | In one folder | With a worktree for each feature |
|---|---|---|
| The spec is approved | `git switch -c feat/<name>` | commit the spec and `feature_list.json` on `main`, then `git worktree add ../<project>-<name> -b feat/<name>` |
| Each phase is done | commit | commit the code in the worktree |
| It is reviewed | commit the code, record the review, commit the records | record the review, commit the records on `main` |
| Then | `integrate feat/<name>`, `git switch main` | `integrate feat/<name>` |
| It is `done` | the transition to `done`, commit the records, `git branch -d feat/<name>` | the same, after `git worktree remove ../<project>-<name>` |

Without a team policy the branch is merged before the feature is `done`, because by default `done` asks for it: `/done` has the whole order.
`main` here is the main line of the project: `main_line` in `"proofs"` of `.agents/agentic.json`, or else `HARNESS_MAIN_BRANCH`, or else
the only one that exists of `main`, `master`, `trunk` and `develop`. With several and no choice, `integrate` refuses and asks for it.

With worktrees, the commands of SMFF run in the folder of `main` and the records stay there: the status in `feature_list.json`, the
marks in `tasks.md` and the log in `progress/`. Those that look at the code, such as `next-phase` and `trace`, take
`--workdir <worktree>`. Nothing commits the records for you.
Commit them before `integrate`: it builds the merge from commits, so the verification does not see what is not
committed, and `main` cannot move when the merge changes a file with uncommitted changes, or brings one that is there
and Git does not know: `integrate` names them and stops before it checks anything. Do not change those
files in the worktree too, or the merge conflicts.

If `docs/changes.md` exists, look before you let a branch in: `./.agents/bootstrap.sh changes <name>` shows what it has, whether it was
checked and reviewed, and what is in the way, also a file that Git ignores, which `integrate` does not name. It ends with the `integrate` of
the commit that it showed ([the steps](changes.md)).

## Local merge queue

A name that a branch and a tag share is the branch, for `integrate` and `verify`; write `refs/tags/<name>` for the tag.
`./.agents/bootstrap.sh integrate BRANCH [--message TEXT]` merges a branch into `main` only
through a verified merge commit: the merge is built on the tip of `main` in the verification
tree, `./check.sh --full` runs on it (unless that same tree passed already), and `main` moves to that exact commit by fast-forward (in
the worktree that has `main` checked out, whose files follow, or as a ref update). A branch that
does not merge cleanly, or whose merge fails, leaves `main` where it was; when `main` moved
during the verification, the merge is built and verified again on the new tip, three times at most. So `integrate`
only puts in `main` commits that passed, and the transition to `done` takes that run as its proof.
A repository whose tests have a list of zones, as that of SMFF, is told the tip in `SMFF_ZONES`, and its `check.sh` may run only the suites of
what changed. That result is `zones`, not a pass: `verify --status` gives 3. Before you publish, run `verify`.
`integrate --queue BRANCH` and `integrate --drain` process several branches in order (the queue
lives in the verification place, shared by every worktree), one
failure not stopping the next; `integrate --status` lists the branches with work `main` lacks
and how far behind it each is. `--into` names another main line for that run.
