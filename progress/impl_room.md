# FEAT-031 — room

## Phase 1 — The command that looks

- R3 → `rs/room/tests/unit/mod.rs` · `r3_measure_ignored_files_and_shared_bytes` checks the JSON inventory, selection, sharing and Cargo boundary.
- R5 → same file · `r5_dirty_assumed_skipped_locked_operation_and_recent`, `r5_reflog_even_after_orig_head_is_gone`, `r5_nested_repository_and_copy_even_in_cargo`, `r5_verification_queue_cwd_order_and_update`, `r5_no_expiry_two_names_and_reused_pid`.
- Accepted deviation for R4. In an ignored `target` with CACHEDIR.TAG only recognizable Cargo outputs count as builds. Other files, including `target/input`, are named, prevent default selection and survive build cleanup.
- Accepted deviation for R5. No twelve-hour cutoff. An open session protects every matching folder while in the log, unless its recorded process is known to have ended. A resumed session needs a matching start event.
- A missing process snapshot cannot clear a session. An unreadable working directory snapshot prevents cleanup. The main copy and copies with changes can still offer builds if the separate `keeps` reason is null.
- The terminal prints each copy when measured. JSON includes all names, the deduplicated total, `selected`, and `more` for incomplete measurements. Tests use only temporary repositories.

## Phase 2 — The command that frees

- R4 → `rs/room/tests/unit/freeing.rs` · `r4_only_builds_keep_private_inputs_manual_builds_and_changes`, `r4_main_may_free_builds_but_never_the_copy`, `r4_free_ignored_requires_confirmation_and_keeps_stash_and_branch`, `r4_cargo_layout_and_hardlinks_do_not_hide_personal_files`.
- R5 → same file · `r5_a_new_ignored_file_requires_a_new_inventory`, `r5_a_file_arriving_during_cleanup_survives_even_with_consent`, `r5_links_cannot_replace_the_copy_or_a_build`, `r5_failure_in_the_middle_leaves_the_copy_and_counts_only_unlinked_bytes`, `r5_never_release_when_in_use_or_when_a_build_is_tracked`, `r5_a_bare_repository_inside_a_build_is_protected`.
- R7 → `r7_an_order_or_talk_can_only_list_and_there_is_no_force`. Refuse writes with SMFF_ORDER or SMFF_TALK. Supply one absolute path as listed and its digest, plus `--with-ignored` only for confirmed full removal.
- Hold the order turn. Unlink known files by directory handle, check the remaining inventory and all blockers again and let Git remove the worktree without force. A failed operation reports bytes already released. Git and the filesystem do not share an atomic transaction.
- Phase 4 should run the command outside the project folders and require explicit consent for every ignored file. Read `keeps` for builds and `stays` for full removal.

## Phase 3 — The process of a session

- R2 → `rs/log/tests/unit/processes.rs` · `r2_two_sessions_in_a_folder_and_a_resume_with_a_reused_pid`, `r2_log_off_or_no_insight_never_asks_ps`, `r2_a_failed_or_uncertain_snapshot_keeps_only_the_event`, `r2_a_hanging_ps_cannot_hold_the_hook_or_lose_the_event`, `r2_processes_age_out_after_fourteen_days_and_writes_never_follow_links`.
- After recording a start or resume, the hook uses only the remaining time for one process snapshot. The launcher passes its parent. Only a recognized CLI through known shells is recorded. Keep the PID and its UTC start beside the session hash and event time, outside telemetry.
- For phase 4 match both session and event timestamp before testing PID and the trimmed C-locale UTC lstart string. Do not assign resource use to an individual sub-agent.
- The launcher also passes an explicit `room --root` only once. The general help line in `rs/shell/src/help.rs` was authorized separately after the dispatcher test found that all help would otherwise fail.
- Review remains with Claude. No merge or phase 4 work in this handoff.

## Phase 4 — The server

- R2 → `rs/room/tests/unit/watch.rs` · `r2_totals_include_descendants_and_identify_shared_processes`.
- R2, R3 → `rs/room/tests/unit/watch.rs` · `r3_partial_progress_never_keeps_stale_r2_samples`.
- R2, R3, R8 → `tests/bun/rs-panel-queue.test.js` · `R2 R3 R8 room measures only on an authenticated request for a listed project`. Both Git and ps stay idle before a valid request. The worker exits within five seconds of the last one.
- R4 → `rs/room/tests/unit/watch.rs` · `r4_only_explicit_removal_can_confirm_ignored_files`, and `tests/bun/rs-panel-queue.test.js` · `R4 room refuses both actions inside an order`.
- R4, R5 → `tests/bun/rs-panel-queue.test.js` · `R4 R5 room keeps a changed copy and continues with the next confirmation`.
- R8 → `rs/panel/tests/unit/act.rs` · `r8_without_room_there_are_no_assets_data_or_actions`, and `tests/bun/rs-panel-queue.test.js` · `R8 room exports its own page and guide only when selected`.
- The panel uses `rs/room` for the worker, command validation and per-copy blockers. The CLI and server share these checks. The room crate uses the existing desk crate for JSON, locking and version IDs.
- `rs/inputs` includes the embedded page in the source digest. `tests/zones.txt` selects the server and page suites for changes to room.
- The panel launches its own bootstrap from outside the copies, so its working directory cannot itself block cleanup. The common queue gives each confirmed command 15 minutes to run. The queue stops the project's scan before cleanup and releases it after the last turn.
- R3, R8 P1, P3, P7 → `rs-panel-queue.test.js` · `R3 R8 two projects finish one at a time, keep both lists and recover from a dead observer`. Starting and reaping workers happens outside the project registry lock.
- R4, R5 P2 → `R4 R5 cleanup pauses observation through both turns of the queue`. A stalled scan ends before the two actions. The unrelated copy survives.
- R2, R3 P4 → The listed project test checks first and subsequent pages, the age and a conditional poll with `since`. A matching version omits copies.
- R4, R5 P5 and m7 → The real Cargo test now builds a build script twice. The final session check covers both cleanup modes.
- First review of phases 1–3. Regressions below are in `rs/room/tests/unit/review.rs`.
- R4 M1 → `m1_real_cargo_rebuild_keeps_the_marker_and_finds_the_next_binary`, `m1_cargo_marker_survives_interrupted_cleanup`, `m1_cross_target_and_unrelated_names`. Keep the marker while anything remains. A copied executable needs a matching Cargo output.
- R4 M2 → `m2_non_cargo_links_and_inaccessible_files_are_unlinked_without_following`, `m2_failed_cleanup_can_still_recognise_the_environment`. Check with statat, keep the marker to the end.
- R5 m1, m7 → `m1_last_process_check_and_m7_last_inventory_check`, `m7_recheck_session_commit_branch_inventory_and_admin`. Repeat the process and log checks, then compare the files before calling Git. The remaining race with independent writers is documented in docs/room.md.
- R5 m2, m3, m5 → `m2_submodule_admin_prevents_partial_cleanup`, `m3_unreadable_logs_name_the_problem`, `m5_a_nested_copy_only_excludes_its_own_builds`.
- R2, R5 m4 → `m4_linux_clock_drift_crosses_midnight_but_not_pid_reuse`. Both the panel and the CLI allow two seconds of Linux boot clock drift.
- R5 m6, m7 → `m6_fetch_head_and_m7_worktree_refs_preserve_unmerged_commits`.
- For phase 5 show session IDs for blockers, separate `keeps` from `stays`, paginate ignored paths and confirm the entire list. Show freed bytes even on error. FEAT-029 must set `SMFF_TALK` in its launcher when it is implemented.

## Phase 5 — The page, and documents

- R1 → `tests/bun/rs-page-agents.test.js` · `R1 only sub-agents count, and a state filters the cards and the table`.
- R2, R3, R6, R8 → `tests/bun/rs-page-agents.test.js` · `R2 R3 R6 R8 live resources follow visibility, only a panel order can stop, and both themes fit 360 px`.
- R3, R4, R5 → `tests/bun/rs-page-agents.test.js` · `R3 R4 R5 review ignored files by page, confirm the entire list, see partial and full results and keep a copy`.
- R2, R3, R8 → `tests/bun/rs-panel-queue.test.js` · `R2 R3 R8 room measures only on an authenticated request for a listed project`.
- R8 → `tests/bun/panel-functions.test.js` · `R8 room and the panel stay within their sizes (FEAT-031, FEAT-028 R8, FEAT-027 R10)`.
- Agents counts and filters cover sub-agents, excluding their sessions. Resources opens one live project at a time. Stop requires the order ID in a successful launch action of this panel.
- The confirmation sheet uses the copy path as its key for several entries in a single project. Consent covers all ignored paths for the saved digest. Failed pages block it pending a retry.
- Review follow-up extended this phase to `rs/room/src/{busy,watch,lib}.rs`, `rs/panel/src/answers.rs` and the queue test. The panel returns 50 names and `ignoredCount`. Further pages use `digest` and `from`. CLI and panel share process start checks.
- `tests/bun/rs-page-room.js` shares the Agents suite's browser for live resource and cleanup scenarios.
- R2 P6, S1, S6 → Live resources distinguish an initial, missing and stale sample. On Linux the CPU figure is the mean since process start.
- R4 S2–S4 → `R4 identify copies while queued and after a refusal or a missing result` checks headings, consent, detached HEAD and distinct failures.
- R4, R5 S5, S7–S9 → `reviewCopies` checks tab changes, folder sizes, concurrent writes and translated reasons.
- R1 S10 → Session counts appear with several groups. `rs-page-chain.test.js` · `r4 r5 from a phase to its pieces and to its agents, from a piece to the chain, and back` checks the state filter resets.
- R8 against b7cb116a. The room crate uses 59,746 bytes and its page 22,709. The panel adds 1,889 page bytes and 1,075 Rust bytes including build.rs.
- `docs/room.md` and `docs/panel.md` cover both removal modes, blockers and partial results. A session without an end protects its copy while logged unless the process is known to have ended.

## Traceability R<n> ↔ test

From the names of the tests in the files this feature changed (`trace`); a row no
test name covers keeps what was written in it by hand.

| R | Tests |
|---|---|
| R1 | `tests/bun/rs-page-agents.test.js::R1 only sub-agents count, and a state filters the cards and the table` |
| R2 | `rs/log/tests/unit/processes.rs::r2_a_failed_or_uncertain_snapshot_keeps_only_the_event`<br>`rs/log/tests/unit/processes.rs::r2_a_hanging_ps_cannot_hold_the_hook_or_lose_the_event`<br>`rs/log/tests/unit/processes.rs::r2_log_off_or_no_insight_never_asks_ps`<br>`rs/log/tests/unit/processes.rs::r2_processes_age_out_after_fourteen_days_and_writes_never_follow_links`<br>`rs/log/tests/unit/processes.rs::r2_two_sessions_in_a_folder_and_a_resume_with_a_reused_pid`<br>`rs/room/tests/unit/watch.rs::r2_totals_include_descendants_and_identify_shared_processes`<br>`tests/bun/rs-page-agents.test.js::R2 R3 R6 R8 live resources follow visibility, only a panel order can stop, and both themes fit 360 px`<br>`tests/bun/rs-panel-queue.test.js::R2 R3 R8 room measures only on an authenticated request for a listed project` |
| R3 | `rs/room/tests/unit/mod.rs::r3_measure_ignored_files_and_shared_bytes`<br>`rs/room/tests/unit/watch.rs::r3_partial_progress_never_keeps_stale_r2_samples`<br>`tests/bun/rs-page-agents.test.js::R2 R3 R6 R8 live resources follow visibility, only a panel order can stop, and both themes fit 360 px`<br>`tests/bun/rs-page-agents.test.js::R3 R4 R5 review ignored files by page, confirm the entire list, see partial and full results and keep a copy`<br>`tests/bun/rs-panel-queue.test.js::R2 R3 R8 room measures only on an authenticated request for a listed project`<br>`tests/bun/rs-panel-queue.test.js::R3 R8 two projects finish one at a time, keep both lists and recover from a dead observer` |
| R4 | `rs/room/tests/unit/freeing.rs::r4_cargo_layout_and_hardlinks_do_not_hide_personal_files`<br>`rs/room/tests/unit/freeing.rs::r4_free_ignored_requires_confirmation_and_keeps_stash_and_branch`<br>`rs/room/tests/unit/freeing.rs::r4_main_may_free_builds_but_never_the_copy`<br>`rs/room/tests/unit/freeing.rs::r4_only_builds_keep_private_inputs_manual_builds_and_changes`<br>`rs/room/tests/unit/watch.rs::r4_only_explicit_removal_can_confirm_ignored_files`<br>`tests/bun/rs-page-agents.test.js::R3 R4 R5 review ignored files by page, confirm the entire list, see partial and full results and keep a copy`<br>`tests/bun/rs-page-agents.test.js::R4 identify copies while queued and after a refusal or a missing result`<br>`tests/bun/rs-panel-queue.test.js::R4 R5 cleanup pauses observation through both turns of the queue`<br>`tests/bun/rs-panel-queue.test.js::R4 R5 room keeps a changed copy and continues with the next confirmation`<br>`tests/bun/rs-panel-queue.test.js::R4 room refuses both actions inside an order` |
| R5 | `rs/room/tests/unit/freeing.rs::r5_a_bare_repository_inside_a_build_is_protected`<br>`rs/room/tests/unit/freeing.rs::r5_a_file_arriving_during_cleanup_survives_even_with_consent`<br>`rs/room/tests/unit/freeing.rs::r5_a_new_ignored_file_requires_a_new_inventory`<br>`rs/room/tests/unit/freeing.rs::r5_failure_in_the_middle_leaves_the_copy_and_counts_only_unlinked_bytes`<br>`rs/room/tests/unit/freeing.rs::r5_links_cannot_replace_the_copy_or_a_build`<br>`rs/room/tests/unit/freeing.rs::r5_never_release_when_in_use_or_when_a_build_is_tracked`<br>`rs/room/tests/unit/mod.rs::r5_dirty_assumed_skipped_locked_operation_and_recent`<br>`rs/room/tests/unit/mod.rs::r5_nested_repository_and_copy_even_in_cargo`<br>`rs/room/tests/unit/mod.rs::r5_no_expiry_two_names_and_reused_pid`<br>`rs/room/tests/unit/mod.rs::r5_reflog_even_after_orig_head_is_gone`<br>`rs/room/tests/unit/mod.rs::r5_verification_queue_cwd_order_and_update`<br>`tests/bun/rs-page-agents.test.js::R3 R4 R5 review ignored files by page, confirm the entire list, see partial and full results and keep a copy`<br>`tests/bun/rs-panel-queue.test.js::R4 R5 cleanup pauses observation through both turns of the queue`<br>`tests/bun/rs-panel-queue.test.js::R4 R5 room keeps a changed copy and continues with the next confirmation` |
| R6 | `tests/bun/rs-page-agents.test.js::R2 R3 R6 R8 live resources follow visibility, only a panel order can stop, and both themes fit 360 px` |
| R7 | `rs/room/tests/unit/freeing.rs::r7_an_order_or_talk_can_only_list_and_there_is_no_force` |
| R8 | `rs/panel/tests/unit/act.rs::r8_without_room_there_are_no_assets_data_or_actions`<br>`tests/bun/panel-functions.test.js::R8 room and the panel stay within their sizes (FEAT-031, FEAT-028 R8, FEAT-027 R10)`<br>`tests/bun/rs-page-agents.test.js::R2 R3 R6 R8 live resources follow visibility, only a panel order can stop, and both themes fit 360 px`<br>`tests/bun/rs-panel-queue.test.js::R2 R3 R8 room measures only on an authenticated request for a listed project`<br>`tests/bun/rs-panel-queue.test.js::R3 R8 two projects finish one at a time, keep both lists and recover from a dead observer`<br>`tests/bun/rs-panel-queue.test.js::R8 room exports its own page and guide only when selected` |

## Review
Built by Codex; reviewed in four rounds by a sub-agent of Claude Code that built nothing of it, on copies of its own. Round 4 approves 03a6c69b.
- Rounds 2 and 3 asked for changes: two pages on two projects stopped each other's list, a known session was shown as unknown, and after the yes the sheet did not say which copy each line was. All corrected.
- What deletes was tried again on other repositories: nothing went that was not shown and accepted. A file written while Git itself deletes can still go: the sheet says so.
- Can wait: few real copies are chosen by default, because some files of Cargo count as others; the list waits for the whole queue; what can be freed is not first.
