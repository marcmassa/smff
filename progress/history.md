# Session History

## 2026-10-22 — Previous session retained
FEAT-009 plugin-packaging: specifications written and status spec_ready.
Human approval remains outstanding; no implementation was started.

## 2026-11-09 — Staged-file token limit hook completed
Installed .githooks/pre-commit with local core.hooksPath=.githooks.
Checks staged authored blobs against 20,000 bytes (5,000 estimated tokens),
with generated/lockfile exclusions and actionable splitting instructions.
Seven isolated Git integration tests pass; ./check.sh passes all nine suites.
Existing check.sh Python syntax warning and missing optional pytest remain;
the new unittest suite runs independently through test_token_limit.sh.
No files were staged or committed on the user's behalf.

## 2026-11-09 — FEAT-010 specification ready
Created specs/FEAT-010-hybrid-team-stable-release/{requirements,design,tasks}.md:
32 EARS requirements, 32 sequential tasks, six milestones from base reliability
to evidence-backed stable 1.0. Every requirement maps to planned verification.
Registered FEAT-010 as spec_ready. Implementation has not started.
FEAT-009 plugin-packaging remains spec_ready with independent approval.
The new spec is explicitly included by .gitignore for review/versioning.
The on_spec_created hook runner found no registered event hooks.
Next: human reviews FEAT-010 requirements/design/tasks and explicitly approves
or requests changes; then start T1/M1. Real pilots, trusted CI configuration,
and publication authorization remain external evidence gates.

## 2026-11-09 — FEAT-010 approval and M1 implementation
User approved the spec. Recorded approval_FEAT-010.json with original file
hashes and base Git revision; changed only FEAT-010 to in_progress.
T1–T9 complete locally: repaired profile/detector tests, modularized bootstrap,
added mandatory/optional quality outcomes and negative regressions, isolated
consumer lifecycle, shared staged/revision token policy, four-job CI matrix,
and corrected/split README guarantees. check.sh passes all 11 suites, including
21 M1 tests; a disposable clean tree and local Python 3.13 also pass.
Remote CI has not been run, and no stable release is claimed.
M2 policy and six scenario decisions are ready at docs/team-policy.md and
scenarios.json. Seven policy tests pass. T10 is pending actual human review;
no scenario acceptance or authenticated reviewer identity was fabricated.
Next: human accepts or amends the six scenario decisions. Then finish T10,
implement T11 policy integration, and continue sequentially with M3.
FEAT-009 approval stays independent.

## 2026-11-10 — Independent validation of Claude M2/M3
Codex ran check.sh (12 suites) and the 179 M3 tests under Python 3.13.
A separate Claude review returned REQUEST_CHANGES. Codex reproduced unsafe
rollback through a directory symlink, stale journal overwrite, historical
exemption for active work, and retrospective lightweight registration.
FEAT-010 remains in_progress; M3 has not passed review and T13 remains partial.
Review: progress/claude-M3-review.md. Verification: progress/impl_hybrid-team-stable-release.md.

## 2026-12-27 — FEAT-019 done: create a project from the panel
Module `create` (74,885 bytes of 75,000). Two real creations, with Claude Code and Codex, seven orders. Two independent reviews.
Record: progress/impl_panel-create.md.

## 2026-12-27 — Feature list size trial
Compared archiving, a path exemption and a per-entry byte check in progress/impl_finished-features.md.
Counted for each entry: approved by the owner and reviewed. No list, workflow or core changes.

## 2026-12-27 — FEAT-021 phase 1
The program is built from its source, kept in a store, and asked for by a project: T1 to T3. Written by Codex. See progress/impl_rust-base.md.

## 2026-12-27 — Known faults before closing
Checked both lists and recursive submodules. Fixed test isolation and the check entry path, and documented older installations.
An independent review found two faults in them, corrected: suites out of the limits of the check, and a retired command that stayed.
The backlog records outstanding decisions, reserved work and accepted risks.

## 2026-12-28 — Rust panel on feat/panel-rust-3
Corrected gap 12 for architects on pending features. Added order views and activity, shared releases and update history (20, 21, 17, 24).
The offline comparisons, Rust tests without sockets, formatting, Clippy and the release build passed. Run `python3 -B panel-rs/parity/check_offline.py`.

## 2026-12-28 — Rust panel decisions, differences and plans
Gaps 22, 25 and 23 add read-only spec decisions, bounded conflict comparisons and current fleet plans. No project render runs.
The offline suite, including 19 new Python comparisons, Rust tests, formatting and Clippy, passed. The release build passed.
The two tests that open sockets remain for an environment with loopback. Changes are uncommitted on `feat/panel-rust-3`.

## 2026-12-28 — Review of Rust panel gaps 17, 20, 21 and 24
Order readers now report failures per project, bound record size and check candidate approvals against one ledger snapshot.
The helpers exclude listed roots and worktrees. Journal ordering handles large integers. The long cache path test now checks the shortened reason.
Reproduced the five findings and verified all four regression tests with deliberate changes in an isolated copy. The offline suite and release build passed.

## 2026-12-28 — Review of Rust panel gaps 22, 23 and 25
Verified the three helper fixes in `7989857` and extended PATH filtering to Git and release exports.
Spec decisions report read errors and name mismatches. Differences distinguish unsafe paths, read errors and changes during comparison.
Tests caught ten deliberate regressions in an isolated copy. The offline suite and release build passed.
## 2026-12-28 — FEAT-021 phase 4
T9 to T11 cover the offline Rust suite, failure cases and installer guide. The suite passed in 34.57 seconds.
The two installer links are in a tested patch. See progress/impl_rust-base.md for the T16 core line count.

## 2026-12-28 — FEAT-021 done: the base for Rust
Six phases, by Claude Code (2, 3) and Codex (1, 4, 5, 6), with two security reviews and a final one by agents that did not write it.
SMFF can have commands in Rust: built once for each version, kept in a private store, checked before each run. No command changed its language.
Next: FEAT-023, the first part of the complete migration. Record: progress/impl_rust-base.md.

## 2026-12-28 — FEAT-023 done: the first part of the complete migration to Rust
Ten phases, by Claude Code (1, 2, 4, 8, 9, 10) and Codex (3, 5, 6, 7), with security reviews and a final one by an agent that built nothing of it.
The hook of the agents runs in Rust in about half the time (0.47), and its program arrives built, packed or taken with its digest; without it all else works.
Run on macOS and Linux in ARM. The panel and the other commands go on in Python. Record: progress/impl_rust-complete.md, with the table beside it.
Next: the retirement of old parts, then the stable version, and after it FEAT-024.

## 2026-12-28 — The old parts are retired before 1.0
`spec-dirs`, `harness.sh` with its `context/`, and FEAT-009, as the owner decided in FEAT-023 (Q2). Specs in `specs/<name>/` are still read; `docs/maintenance.md` names the last commit with the command.
FEAT-009 is `blocked`, for there is no state `retired`. The reason: `INSTALL.md` puts SMFF on another computer, for any CLI. Nothing of it was built, and its approval stays as it was.

## 2026-12-28 — FEAT-015 done: the changes as a workspace
`changes`, the first command written in Rust from its start: what waits to enter the main line, what it changes, remarks for an agent, saving, and the next command. An optional module.
Four real orders went through it (Claude Code and Codex, one correction each), and one `git fetch` in a repository of the owner, without a pull request open there: the owner accepted it so.
The panel shows whole what Git could run in a change. Record: progress/impl_changes.md and impl_changes-trials.md.
Next: FEAT-024, the gates in Rust.

## 2026-12-30 — FEAT-024 rust-gates done
The gates have their twins in Rust, built and not switched. Linux is green on GitHub, eight parts of eight; about 135 sessions.
FEAT-026 was given up, and FEAT-025 brings all of SMFF to Rust with one switch at the end. The first suites run with bun.
Corrected in the version in use: the record of an order gave permission to write (`--resume`) and a folder to run Git in (`--stop`).
Seen once on a slow Mac of GitHub: `test_panel_newer`, a line of the activity log written after the picture was taken.

## 2026-12-30 — FEAT-025 `all-rust` is done
- Every entry calls one program in Rust; the Python and its tests are deleted, with the owner's yes. `team` and the readiness of a release wait until after 1.0.0.
- The suites run with bun: 35, in 319 s on the owner's computer, and on Ubuntu and macOS in GitHub Actions.
- The last version with gates in Python is the tag `gates-python-last`. What is left for after: `progress/impl_all-rust-trace.md`.

## 2026-12-30 — FEAT-027 `panel-map` is done
- The panel draws what each project is made of, where each agent works and what it was given; Line has its bar of the time under the filters.
- Reviewed apart in Rust and in the page, three rounds each. A real sub-agent proved the titles.
- `rs/panel` has about 1,800 bytes left and `.agents/panel/` 8: the history leaves `panel` before FEAT-028.

## 2026-12-30 — Dense project maps (FEAT-027 R9)
- With 120 packages and 14,280 connections, the 5,000-file regression took 27.18 s in a debug build before the fix and 0.18 s after it.
- The median of three local release runs went from 1,664 ms to 29 ms with the same map digest. Tests cover all 729 directed triangles with missing, declared or deduced edges.

## 2026-12-31 — Rust edit checks
- Cargo metadata now resolves nested workspaces with the command's manifest and lock and network options. This keeps later Clippy runs scoped to edited packages.
- Rust and Bun regressions cover package selection, reuse of a pass and exclusion of installed projects. A deliberate Clippy finding reached the edit hook with a valid JSON reply.

## 2026-12-31 — CI suite scheduling
- Actions run 107 put the panel and orders near the end. Use one ordered list for dispatch and for the two macOS and four Ubuntu parts.
- A Bun test checks all 35 suites are assigned exactly once per platform and the heavy suites start first. Local dispatch of 35 empty suites on four lanes took a median 352 ms after the change, down from 452 ms across five paired runs.

## 2026-12-31 — FEAT-028 `line-detail` is done
- A feature opens in Line as its chain: spec, approval, phases (side by side when they were at once), reviews, verification and main, with its waits and what comes next.
- Work, wait and what no record explains add up to the whole time. Features from before the records are mostly "not recorded".
- Two reviewers apart, three rounds each. The last fault they found kept Line on "Reading" for each feature without any time.
- The tests of the turns of `rs/panel` failed now and then because they shared their open files in one process; now they go one at a time.

## 2026-12-31 — Movement tests on macOS
- Reproduced an empty animation list with reduced motion. The tests now select both motion settings explicitly and wait for Chrome's ready and finished promises.
- The CI launcher test checks every page file runs once on both platforms. The movement test waits for three automatic requests and the data before releasing the animation.

## 2026-12-31 — FEAT-031 `room` done
- Agents shows each sub-agent with its state, what each session takes, and the copies of the work with what can be freed. Codex built it; a sub-agent of Claude Code reviewed it in four rounds.
- Nothing is deleted that was not shown and accepted. Left for a fix: what can be freed goes first, and fewer files of Cargo to accept by hand.
