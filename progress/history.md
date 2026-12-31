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

## 2026-12-31 — Page tests after Chrome stops
- Reproduced an unresolved request after closing Chrome. A disconnect rejects pending and subsequent commands. An unresponsive command times out with the method name after 30 seconds.
- Two regressions exercise disconnection and a late reply. Each uses a stand-in for the connection and adds no browser launch.
## 2026-12-31 — Working copies in Resources
- The panel ranks copies by bytes freed in the chosen mode and folds the rest under a count. Each project resumes scanning after its own last cleanup.
- Cargo incremental metadata counts as build output. Tests protect personal files and generated source in `out/`. The rule for generated files is unchanged.
- 121 Rust tests and 34 Bun tests passed, including the browser and queue regressions. All size limits stayed in place.

## 2026-12-31 — Generated panel source
- The program checks the Cargo path and SHA-256 of `pages.rs` against its own build. It keeps edited files, links, executables and unknown output.
- Rust tests cover both Cargo layouts and the real binary. The local build recognised 9,390 bytes and stopped recognising them after an edit.
## 2026-12-31 — Sessions from different CLIs in Agents
- A repeated session or child identifier no longer joins the cards, titles or orders of different CLIs. A CLI reporting turns can be recognised without a built-in adapter.
- 88 Rust tests and 27 Bun tests passed with FEAT-031. A browser test sends three sets of events through the Rust hook and checks the cards in the same project.

## 2026-12-31 — Session resources in Agents
- A session and its sub-agents share CPU, memory, process count and working copies. Titles and readings stay with their CLI, even when two CLIs reuse identifiers.
- A restart in the same second leaves the working copy protected. A task in another project still shows the resources of the project running it.
- 142 Rust tests and 40 Bun tests passed, including three CLIs, waiting sessions and project filters. Clippy passed.

## 2026-12-31 — Live Codex verification
- Codex trusted all eight project hooks. Both main and `fix/agent-cli` matched the current session to a process reading.
- Chrome showed the Claude Code and Codex cards together and the Codex resources in the detail view. The open Claude Code session had no recorded start or process.

## 2026-12-31 — FEAT-030 specification ready
- The spec covers the local journey from Line through phase talks, review, integration, closure and optional cleanup.
- An independent read found seven issues. The revised spec maps 22 requirements to planned tests. Five choices await the owner after Claude's review.

## 2026-12-31 — FEAT-030 reduced after review
- Seven build phases plus closure. Use a detached reader, existing evidence and one confirmation of the phase records after checks. No change to Talk.
- Line guides the remaining closure commands. The owner has four choices before approval.
## 2026-12-31 — Avoid waiting for a writer in the hook launcher
- A named pipe in place of an input made Bash wait in open before Rust could start. Check file types before reading. The existing two-second watchdog remains in place.
- Reproduced in Bun with a nonblocking writer. All 14 hook and title tests passed. The old orphan was left alone.
## 2026-12-31 — First install in folders with spaces
- Panel actions passed folder values attached with =. A space in the path made the Rust argument reader reject the whole option. Inspect only the option name.
- 90 Rust panel tests passed. Fresh and existing projects on macOS and Linux passed the install checks, brief, panel add, module update and full restore. CLI setup used fixtures.
## 2026-12-31 — The tabs of the panel moved when its first data came
- The whole verification of main failed in one test of the page: with a loaded machine, a press on Line fell on Agents. The bar put the tabs in the middle of what was free, which changed with the first data.
- They have a fixed place now, at every width; a test in `rs-page-move.test.js` watches it. The talk tests passed six runs in a row under load; before, half of the runs failed.
## 2026-12-31 — Read a project map once per agents response
- Reuse the map result across assignments for the same root within a response. The next request still checks Git.
- Three Bun map cases passed. With 30 synthetic projects and the page open, the median of five warm /agents requests fell from 4974 to 180 ms.
## 2026-12-31 — Leave room for kernel changes within the current cap
- Share the lock file open and retry, check a single module selection and reuse the missing file list. Trim redundant comments.
- Kernel sources total 143676 bytes (6324 free). All 65 Rust tests, formatting and Clippy passed, including new checks for symlinks, partial installations and configuration changes.
## 2026-12-31 — The state of main in Projects
- The panel took a merge that was refused as the state of main, and did not count one verified by zones. It says now «passed, for what changed», and a refused merge stays with its branch. Verify stays offered until a whole pass.
- The suites that run files side by side take half of the cores: on a machine of GitHub with four, they went over the limit of the checks.
## 2026-12-31 — Unused programs
- With SMFF_PANEL_COMPLETE=1 the owner declares a complete panel for one build. The builder discovers linked copies and protects the program of every local branch tip, backup and live process.
- Sixteen Rust tests, seven Bun build tests, Clippy and an isolated live-process check passed. No real store was cleaned.
- Independent review caught numbered rollback copies and concurrent publication. Reversible retirement rechecks both.
## 2026-12-31 — FEAT-010 says what SMFF is now
- The owner approved the amendment: 13 requirements change, 8 are retired, 11 stay. No readiness command: the owner goes through the list of docs/maintenance.md. D-001 is closed as no longer applicable.
- Three rules of the workflow got the test that they lacked. The version number becomes 1.0.0 after FEAT-030 and FEAT-032, before the last sitting of the pilot.
- The message of the merge d15a5a1d also names the cleanup of old programs: it did not enter there, but in the merge after this note.
