# Design — Do each step from the feature chain

FEAT-030 · First release. Line owns the action and inline change. Talks owns conversation and
permissions. Agents shows activity. Resources owns cleanup. Link to each detail once. Use the same
control when a talk ends. Preserve the step and focus on return. Playback is read-only.

## Affected Files

| Area | Work |
|---|---|
| `rs/steps/`, `rs/Cargo.toml`, `rs/Cargo.lock` | Plans, checks of confirmed inputs, adapters to existing commands and Rust tests |
| `rs/panel/Cargo.toml`, `rs/panel/src/`, `rs/panel/tests/` | Routes, queue, existing talk service, module registration |
| `rs/briefs/` | Reuse the phase and review renderers with two small instruction variants |
| `rs/flow/`, `rs/factory/src/integrate.rs` | Guard direct decisions where identified agent calls can still pass |
| `rs/changes/` | Expose the existing reader's data and save tree without parsing display text |
| `.agents/steps/`, `.agents/panel/chain.js` | Optional controls, differences, translations and one mount point |
| `.agents/schemas/modules.json`, `rs/inputs`, `rs/update/src/build.rs` | Optional assets, project export and update |
| `tests/bun/`, `tests/test_rs_*.sh`, `tests/zones.txt` | Focused tests, one journey, size checks and registration |
| `docs/steps.md`, `docs/framework-map.md`, `docs/workflow-contract.md` | Decisions, manual steps and recovery |

## Interfaces and authority

| Boundary | Contract |
|---|---|
| Existing `GET /chain` | Keep FEAT-028 a pure reader. Its estimates explain the past. |
| Proposed `GET /steps` | Registered project, feature and optional file key → current actions, actor, reason, destination, manual command, evidence version or bounded text difference. No checks, copies or events. |
| Existing `POST /act` | Fixed action, project, feature, step, typed choices → preview of effects, input, folders, commands, risks and single-use confirmation. Execution → queue ID, talk or refusal. |
| Existing `/action`, `/talks` and `/talk` | Reuse status, logs, lines, prompts, stops and subscriptions. |

Inject project lookup, queue, launcher and talk service into `steps`. Use the verified project program
and typed Rust results. No shell text from the page. Display untrusted text literally, including names
and controls. Use the panel's loopback secret, Origin, methods, bounds and project allowlist.
Resolve the repository by its common Git directory. Reject links swapped under a path, nested or foreign
repositories, ambiguous branches and unknown evidence. Show the manual path when a capability is absent.
Without steps keep today's commands. Without a talk CLI still offer inspection and verification.

Confirm one action at a time. Bind the preview to the live view, project and folder identities, action,
program, policy, approved spec, relevant marks, branch tips, index, input files, proof, message, CLI,
permission, session and actual input as applicable. Consume the confirmation once. Rebuild under lock
at dispatch and check again at the guarded write. On drift explain and refresh. Never infer consent from
a turn ending. Reuse `SMFF_ORDER` and existing refusals for spec approval, waivers, saves and freeing.
Extend workflow and integration guards to starting, recording even an agent-named verdict, and merging.
Keep human commands available. An arbitrary command explicitly allowed as the local user has their rights.

Use the existing project queue and `held` folder turn. A pending question, live tool or queued message
blocks handoff. Rest the writer and wait for release before checks or saves. Never hold a slot waiting
for another queued action or a person. Keep pending confirmations only in memory. After interruption:

| Question | Authority |
|---|---|
| Was the copy made or commit saved or received? | Git worktrees, refs, index and comparison with what was shown |
| Was the phase marked or review recorded? | Task file, phase log, workflow proofs and hooks |
| Did the talk begin and who worked? | Existing talk ID, provider session, feature, step, permission, folder and conversation |
| Did a check pass or action finish? | Queue, action log and project proof for that revision |

No new receipt store. Missing logs cannot prove that a send failed. Show unknown, reconcile first and
never replay after a lost response. If writer history cannot establish independence use the human route.
Do not put content in activity events. Support keyboard, ES/EN, both themes, 360 px and desktop.

## Algorithm and flow

### Start and work

1. Show approval status and link to the existing human approval view if missing or stale. Preview the
   resolved main line, base, `feat/<name>`, sibling folder and conflicts. Apply `approve.md` and
   `implement.md` through `workflow-transition` and `workflow-validate` for `in_progress`. Respect limits
   and hooks. Show the command to commit the approved records in the main folder. After that commit
   reconfirm the actual base and folder before `git worktree add`. Resume a verified exact match.
   Never reset, replace or force. On partial success show only what remains. For PR-only records give
   the existing single-folder procedure. Run the implementation start hook once when due.
2. From the records root explicitly prepare `next-phase --feature-id ID --workdir W --json`. It can
   run checks and emit events, so never poll with it. Use its build, fix or done result. In `briefs`
   reuse the build renderer with a panel variant that asks for completed task IDs and the bounded note
   in the reply instead of edits to records. Keep ordinary CLI instructions intact. Show the whole input
   and FEAT-029 context before `talk-begin` with its `shown` confirmation. Verify CLI capabilities and
   stops. Offer `write` first. Preserve remembered permissions and the arbitrary-code warning for
   `checks`. Each phase gets a fresh talk. A partial response offers Continue. Never start another phase.
3. Before marking anything, use `phase-checks --feature-name NAME --workdir W --json`. This runs the
   same phase engine as `next-phase`, which checks already marked phases. Show the execution rights and
   commands separately. Reconfirm changed policy, definitions or named inputs. Run in W, with the
   records root as home. Require exit 0, the right workdir, complete JSON, no failures or skipped work
   and stable checked inputs. Show zero declared checks explicitly and require acknowledgement.
   On failure use the phase fix renderer with the current phase and findings. Confirm `talk-say` in
   the original talk, then recheck. Lost context requires a fresh explicit choice. No full suite per turn.
4. Show the exact patch for all completed tasks of this phase and its note. After one confirmation,
   lock and compare approval, task text, current phase, checks, work and original records again.
   Change only the displayed open boxes and the one bounded log section in the records root. Reject
   foreign IDs, incomplete or duplicate sets, closure tasks and unrelated text. Write the note first,
   then marks with atomic replacements. On interruption reuse an identical note and show the remaining
   patch. Refuse conflicts. Never mark on a failed check, stop or missing result. Run `next-phase` with
   its normal pass cache. A fix blocks advancement. On done run the declared completion hook.

### Inspect, save and verify

Use `changes` for branch history, index, working and untracked files, priority, exclusions and conflicts.
Page by opaque key. Cap each text diff at 500,000 bytes. Label binary, invalid, missing or cut content
and show the inspection command. Keep ignored and secret-like files excluded. Refuse to save a partially
shown set. Show the exact file list, staged differences, message, hooks, filters and signing effects.
Use `changes <branch> --save=<tree>` with the message on stdin in W only. A pre-write mismatch aborts.
Reread Git even on interruption or exit 3. Distinguish no commit from a changed commit. Never reset or retry.

Keep Verify available on every local branch independently of `chain.next`. Resolve the full commit.
Use `verify --queue --start <commit>` and `verify --status <commit>`. Show exclusions, waiting, running,
failed, superseded or passed, logs and a fresh run on request. Results stay with their commit.
A branch check does not stand in for delivery evidence.

### Review

Follow `done.md` in order. Surface missing start evidence, required hooks, `trace --write` with feature
and worktree, missing tests, suspicious trace reductions, scope and secret issues. Preserve manual rows.
Require committed work and a counting `./check.sh --quiet` in W. A partial run blocks review.

Preview `git worktree add --detach <fresh-path> <reviewed-commit>`. Use a new clean, registered copy
in the same repository with no branch. Check its path, detached HEAD, cleanliness and the source tip
before dispatch and recording. Never reuse W. Resources already recognises detached copies. Leave release
to its safeguards. Do not remove a copy on an error.

`rs/briefs/src/review.rs` accepts a different existing directory, including this worktree. Its normal
instructions invite writes, tests and mutation. Add a read-only variant to the existing renderer that
keeps requirements, lenses and report format, asks for gaps and omits those instructions. Preserve
ordinary `review-brief`. Supply the actual diff, check results, trace and relevant records from the records
root in the preview. If unavailable, secret-bearing or too large to show safely, stop for manual review.
Treat the material as data. The reader executes nothing.

Use normal `talk-begin` with `read`, a review step, a new talk ID and fresh provider session. Prefer a
different eligible CLI. Reject builders, correction sessions and missing or reused identity. At the panel
action boundary deny permission changes to review talks, including ordinary resume. Accept evidence only
from uninterrupted read-only provenance. If a separate CLI changed the session or provenance is uncertain,
require a new review. No change to `talk`. Preserve the report in an explicitly chosen durable local
reference. A reply is never a verdict. Show the actual reviewer, evidence, decision and pinned revision
for human confirmation through `workflow-review`. For `changes_requested` retain its revision, correct,
save, test and review only the delta with previous findings in another fresh copy. Recheck final code
before approval. Handle `left_out`, records-only work, human waivers, round counts and hooks per `done.md`.

### Integrate and hand off

Show outstanding closure tasks and the manual records commit first. Reconcile proof, run `changes`
preflight, then use `integrate <reviewed-commit>` in the main folder. Reject drift. Display candidate,
checks, reused proof and result. Show every rebuilt base if the main line moves. Never include new code
without review. On conflict explain resolution in W, retesting and review. For PR-only or missing factory
show the manual handoff and preserve the feature. Never push, pull, publish or call a hosting API.

Reread Git and workflow evidence even if `chain.next` is absent. Show remaining `done.md` commands in
order including returning to the main line, a whole run after zones-only verification, validation,
transition, proof tracking, hooks, log, final records commit and local report. Stop at instructions.
Link to Resources (FEAT-031) for eligible copies. Keep copies and branches by default.

## Second delivery

Leave line comments (discuss changes in Talks meanwhile), saving main-line records in the panel,
full panel closure and GitHub pull requests for a separate delivery. The first release shows the
remaining local commands and the manual handoff for a protected main line.

## Size, risks and alternatives

Recheck after FEAT-029 lands. At `e9839c31`, `rs/talk` uses 159,969 of 160,000 bytes, leaving 31.
Use the CI byte counts from `tests/bun/rust-check.js` and `panel-functions.test.js`.

| Source | Measured | Maximum growth | Ceiling |
|---|---:|---:|---:|
| `rs/panel` | 554,422 | 3,000 | 560,000 |
| `.agents/panel` | 413,198 | 900 | 416,789 |
| `rs/steps` | 0 | 60,000 | 60,000 |
| `.agents/steps` | 0 | 25,000 | 25,000 |

Allow 14,000 Rust bytes for planning and start, 16,000 for phase handling, 11,000 for changes and
19,000 for delivery. Allow 10,000 page bytes for controls, 8,000 for differences and 7,000 for status,
translations and styles. Keep every other limit, 20,000 per file and 14,000,000 for the program.
Recover space first where necessary. Stop and report any measured shortfall before dropping a safeguard.

Discarded a private review-folder permission because ordinary detached worktrees already work with
Talks and Resources. A second journal can disagree with Git. Marking before the checks creates false
completion after a crash. Reimplementing workflow or save rules in the browser creates a second authority.
