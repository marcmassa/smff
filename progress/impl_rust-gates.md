# Implementation log — rust-gates (FEAT-024)

Phases 1 to 8 are in `impl_rust-gates-first.md`.
Phases 9 to 15: `impl_rust-gates-second.md`.

## Phase 16 — What a feature lacks

- T31/T32, R2–R7 → `test_rs_proofs{,.random,.review,.omissions,.delivery}.sh`, mutations, 204 histories (24163132).
- Per owner, check receipt before losses since the start. Even one lost file blocks closure. Offer a main tip containing all responsible merges. Approval or waiver there must name every loss, even with review off. It can accept total loss with no other code.
- A receipt or reviewed main still in history proves delivery after edits or reverts. New branch work blocks. Topic omissions inform reviewers only. With `since` null or its commit gone, notices survive a squash and disappear after `--no-ff`.
- After branch deletion, main reviews carry unchanged names until another line is reviewed. With review off, deleting the branch after accepting a loss gives “no branch has the name of ...” as in Python. Use `--revision main`.
- Invalid or unreadable evidence stops readers. Writers reject moving branches and changed proofs.
- 17–19 supply full, distinguish approval or waiver, report all Missing, hold the lock for writes and store Closed unchanged. 22 needs the candidate Judge and a matching full run besides verification.

## Phase 17 — Flow: what may change

- T33/T34, R2–R5/R7 → `test_rs_flow_rules{,.projects}.sh`, mutations, 320 projects (24173334). Count other work by raw id. At capacity a missing id prints None instead of Python’s join error.
- R4 rejects unseen inputs. A broken manifest link can hide policy. Bounded reads refuse a manifest, spec text or list over 8 MB and deeply nested manifests (tested at 2,000). Even spec_ready reads all three texts. A null list is invalid state. Link-safe reads require folders that can be listed, even where Python can enter them.
- Check reports independent faults together and preserves a shared error kind. Mixed kinds become Other. Phase 19 must not infer absence, ordinary validation or an exit code from kind alone. Propagate judge errors and list all missing proofs in order.
- Refuse team_policy by name until team is connected. 23 retests Verified on managed HEAD with factory. Per owner, omissions require review of main.
- 18–19 hold the lock through writes and keep Closed intact. After check_start, start takes the original feature. On unmarked in_progress it erases an existing review as Python does.

## Phase 18 — Flow: to change it

- T35/T36, R2–R5/R7/R8 → `test_rs_flow_ops{,.review,.stories}.sh`, `--mutations`. 220 histories, seed 24183536.
- Under the lock, write proof then list over their own snapshots. Retry a cut as in Python. An incomplete transaction blocks transition, run-hook and review. Reject unseen inputs, proof edits during validation and state too large to read back.
- The runner owns scripts, timeouts and children. Null stdin avoids terminal waits. Drain output even after bad UTF-8. A cut leaves started. Settle by event and state on the current record or feature.
- To prevent a shell retry on ENOEXEC, inspect 512 bytes per header. Darwin requires a native interpreter and newline or #. Uncommon formats can fail. A file can change before spawn.
- An unreadable runner, directory or link loop stops inspection before any mark. Python records failure. Interpreter read errors instead count as exit 1 with the inspection reason. Required hooks record failed even for an execute-only native interpreter (0111) that Python could run.
- 19 protects only approval and waiver inside orders. 22/23 retain the candidate Judge and full proof rules.

## Phase 19 — Flow: its commands

- T37/T38, R2–R5/R7 → `test_rs_flow.sh`, `--mutations` and seven `--old` groups. 420 argv, seed 24193738. Omit version-specific argparse suggestions. Older Python can wrap usage or prioritize ambiguous options differently.
- Hooks and checks inherit SMFF_ORDER. Even “0” blocks approval and waiver before project lookup. Ordinary reviews and recovery remain available. Unmanaged approval ignores role. Review rejects nonempty team options.
- Team commands check the running digest, module and arguments. Exact options win over prefixes, including --reviewer alongside --reviewer-role. Report missing policy or refuse an active one by name. Check prefixes every fault, exit 1. Program refusals exit 2.
- Invalid UTF-8 in decision text names the option before writing. A failed stdout write exits 1. Report whether hooks ran or a change was made, including a failed hook after a transition. Do not retry blindly.
- At switch map workflow-digest to spec-digest, keep --spec-dir and a leading --root. Emit only in flow.

## Phase 20 — Verify: one commit
- `candidate.rs` says who judges, `tree.rs` and `written.rs` write the tree, `verify.rs` runs. `Held`, `lock`, `update`, `run_held`: for 21 and 22.
- `rs/source.sh` gives the digest of a checkout of SMFF, not `run.sh`.
- `tree.note`: which folder and entry of Git the tree is, its commit, a digest of attributes and filters. If another, all is written again, and Cargo builds again: each time that Python verified another commit there, or phase 22 moves HEAD without writing it.

### Differences from Python
- Exit 2: no whole start; `.agents/lib/` or `.agents/program/` where the installation would judge; a worktree without mark or note; a copy; a harness file unreadable, pipe or socket; `logs` as a link; a hook whose job holds the output.
- A record has `judge` and `program`. That of the commit decides first. Its pass goes when it is judged again.
- The whole commit is written also where the person has a sparse checkout: more disk, and a partial clone fetches.

### Known limits
- Not noticed: a filter whose script changes under the same command; before Git 2.42, system attributes outside `/etc`.
- If a run is cut in `worktree add`, who empties that folder and works in it is not noticed.
- A Git file that is a pipe waits for ever. `SMFF_PROGRAMS` and `HOME` choose the store.

## Phase 21 — Verify queue
- T41/T42. R2/R4–8 in test_rs_verify_queue, .ends and .place with --mutations. Shorter --help in test builds.
- Check the program before reuse or containment. Gone commits and missing programs give 2. An unmounted Git alternate gives "not a commit" and drops the entry.
- To protect work, refuse bad queues, lock aliases and linked logs. After 1 s on state.lock, hooks hand off even without a log so Git can return. Bash closes inherited files (docs/factory.md).
- No hooks in verify trees. As in Python, new worktrees can chain drains. Hook lines follow exit 0 or Python code and installation enables disabled hooks.
- Phase 22 needs its own queue files and drain lock. On Shared, keep the entry for the next drain, try the others and exit 2. Ignore it on the last look too. A stop keeps pending work. Expect unmarked trees while Python creates them. Take tree.lock before state.lock, never hold state.lock during checks. Name the holder (possibly a drain for a full check). After waiting, recheck result and main line. Caller::again before writes. Warn once per commit and run on uncertain ancestry. Explain recovery and report failures published during the wait.

## Phase 22 — Integrate
- T43/T44, R2–8 → test_rs_integrate*.sh and --mutations. Seed 24224344.
- Git writes files first, without autostash or submodule recursion. Without a checkout, update-ref compares tips. A later commit still yields one merge event. A cut can lose it. No journal. Inspect git status on refusal. To protect local work, refuse symbolic targets, duplicate checkouts, MERGE_HEAD and index.lock before checks.
- Git reads original objects even on 2.39. Checks that need git replace fail. The note invalidates older checkouts. With replacements, rewrite and run fresh to avoid stale bytes. After ref deletion, a Python pass over a replacement still counts with a kept full run of that code. This ends with Python’s rows.
- Commit results require the same program. Installation results can survive a program change. Credit the recorded program if named. Merges require both stable proofs and matching recorded programs. Failure to retire or save blocks publication.
- integrate-drain.lock serializes Rust drains. Keep uncertain entries, including unreadable or shallow histories. A guard stops checks on parent death. A crashed check fails its entry only.

## Phase 23 — Every way in

- T45/T46. R11 → test_rs_gates.sh, --mutations. Compare design, shell callers and literal arms. 14 gates, 2 hooks, 1 other in design. With changes, check-worker and 11 team refusals, 26/2/2. only_base clears UNITS. Verified uses HEAD and a policy from the test program.
- R1 → --program. Nothing switched. Build and pack refuse controls in both remapped paths. R5 → another_program, cut, unseen. Failed proof-run end revokes before refusal. R8 → supervisor, verify_session. Only check-turn, project-checks, phase-checks and on-edit ask. Verify clears the variable for its check.
- Phase 22 still owns factory. Recorded accepts another program for installation. Both commit cases still need refusal. Replace the two usage eprintln! calls before switching. Other units write without a panic handler.
- Phase 24 uses --features unswitched, leading --root where supported, check-turn in the project, proof-run begin/end ROOT, spec-digest --spec-dir. Preserve worker argv and verify --start. Team waits for FEAT-025.
- smff src 9,796 B. Rust code passed. test_rs_checks_edit.mutations #2 still needs the inspect_err call in its match.

## Phase 24 — As if it were switched

- T47 R2/R6 test_rs_story*.sh. Export, clone and Git-ignored installation match Python from pending to done through verify, queue and integrate. No marks from 22 files. Rust names judge and program. R7 .mixed runs both orders.
- T48 R1 .today uses 540c831 with and without the program. Same answers. Only docs/{factory,quality-checks}.md, program/source and inventory hashes differ.
- FEAT-025 .switch.py. bootstrap.sh puts --root first, maps workflow-digest to spec-digest --spec-dir and answers {} and 0 if on-edit --reply-json cannot launch. check.sh uses check-turn in cwd. checks/{options,project,workflow}.sh use proof-run begin/end ROOT, project-checks, workflow-check.
- .revoke catches a failed rerun keeping a pass. If end cannot run after failure, options.sh removes .git/smff/checks.json or validate accepts stale evidence.
- session_brief.py defers proofs. build_loop.py reads phase-checks --json with workdir. order_processes.py needs both drains in docs/factory.md.
- .entries still marks brief (proofs), order/panel/create (workflow), init --plan and review-copy (quality). We did not test team projects or hooks in real orders.

## Decisions of the owner
- 2026-12-28, for phases 15 and 16: a feature is not closed when the main line lacks files of one of its parts, also when an earlier merge left out only some of them. The refusal names the files. Python closes it (`impl_evidence.md`, a known limit). If they were left out on purpose, the way out is a review of the main line as it is, recorded.
  - Its reach, found by the review of phase 14 in 20 histories: a merge that is already in the reviewed commit does not count, for the reviewer saw its result. Merges of the main line, and those after a fast-forward, count. The refusal prints the command of the review of the main line.
  - A part that the main line received and a later commit of it took away does not stop the closing, as in Python: the owner approved it on 2026-12-28.
- 2026-12-29: `on-agent` (R10 of FEAT-023) may take up to 0.6 of Python's time on the shared computers of a CI, where it gave 0.51 to 0.54; everywhere else it stays at half or less.
- 2026-12-28: `kernel` 150,000 bytes, `checks` 200,000. 2026-12-29: `proofs` 130,000, `factory` 140,000.

## Sessions (build, review, correct)
| Phase | Built | Reviews | Corrections |
|---|---|---|---|
| 1 | 1 | 2 | 2 |
| 2 | 1 | 2 | 1 |
| 3 | 1 | 2 (one more refused by a provider) | 2 |
| 4 | 1 | 2 | 2 |
| 5 | 1 | 2 | 2 |
| 7 | 1 | 2 | 2 |
| 6 | 1 | 2 | 3 |
| 8 | 1 | 2 | 1 |
| 9 | 1 | 2 | 2 |
| 11 | 1 | 2 | 2 |
| 12 | 1 | 2 | 2 |
| 14 | 1 | 2 | 1 |
| 20 | 1 | 2 | 2 |
| 15 | 1 | 3 | 2 |
| 13 | 1 | 2 | 2 |
| 10 | 1 | 2 | 2 |
| 16 | 1 | 4 | 4 |
| 17 | 1 | 2 | 1 |
| 18 | 1 | 2 | 1 |
| 19 | 1 | 2 | 2 |
| 21 | 1 | 3 | 3 |
| 22 | 1 | 2 | 3 |
| 23 | 1 | 2 | 1 |
| 24 | 1 | 1 | 1 |
| the whole feature | 0 | 1 | 1 |
| first run on Linux | 1 | 1 | 2 |
| the computers of GitHub | 1 | 2 (one stopped) | 1 |

Twenty-four phases: 121 sessions, 5.0 each; 2 for the final review and 8 for Linux and GitHub. `map.md` says 3.4. The owner is told; the map is corrected when the owner says.

## Seen once, and explained

- `test_twins`, `test_r3_index_stat…` (submodule): the first `git add` writes the index of the submodule, and a file as new as that index is looked at again by the second. The test sets an old time now, and the comparison is the same. 100 runs without a failure.

## Final review (T50, 2026-12-29), by an agent that had not seen the feature

- No false pass and no work lost. One finding, medium, corrected: a killed `integrate` left its check without a supervisor (`test_r7_r8_killed_with_check_turn`, `test_r7_r8_guard_deadline`; both fail with the code of before).
- Not tried by it: missing Git objects, hostile PATH, TMPDIR or SMFF_PROGRAMS, process numbers used again, a post-checkout hook that leaves a daemon.
- Linux: 56 suites in two images before phase 24. The owner decided on 2026-12-29 that the Linux suites run in GitHub Actions: the feature closes when they pass there.

## Closure (T49, T50, 2026-12-30)

- Linux: the eight parts of the suites are green on GitHub, with Python 3.10 and 3.13, at the content of `e0bf7f4`. Four more sessions of corrections: 121 to build, review and correct, 2 of the final review and 12 of Linux and GitHub.
- Tests that failed by chance on the way, and not the program: `test_on_agent` (once, not explained), the panel that ends while it reads (Python 3.13 aborts when a thread holds the output), the marks of the panel (Git is asked again every two minutes).
- `test_rust_code --fresh`: 44 s from nothing. The map is not corrected: FEAT-025 replaces it, with 110 sessions from here to the end.

| Requirement | Tests |
|---|---|
| R1 | `test_rs_story.today` |
| R2 | `test_rs_checks_*`, `test_rs_pace_*`, `test_rs_proofs*`, `test_rs_flow*`, `test_rs_factory_*`, `test_rs_integrate*`, against the Python |
| R3 | `test_rs_factory_verify.trees`, `test_rs_proofs_places`, `test_rs_pace_groups` |
| R4 | `test_rs_factory_verify.unseen`, `test_rs_flow_rules`, `test_rs_proofs.review` |
| R5 | `test_rs_judge`, `test_rs_gates` |
| R6 | `test_rs_factory_verify`, `test_rs_story.faults` |
| R7 | `test_rs_story`, `test_rs_verify_queue`, `test_rs_integrate.queue` |
| R8 | `test_rs_checks_run`, `test_rs_factory_verify.ends`, `test_rs_integrate.ends` |
| R9 | `test_rs_checks_edit` |
| R10 | `test_rust_code`, `test_rust_kept` |
| R11 | `test_rs_gates` |
