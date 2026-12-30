# FEAT-025, phases 6 and 7: the tests of the gates that stay, to bun

First half: checks, pace and flow. All call the program (`tests/bun/gates.js` makes the project). None is deleted: 22 tests are now 28.
Each rule was broken in the Rust, its test failed, and the rule was put back.

| Test of before | Test of now | What was broken |
|---|---|---|
| **test_rs_checks**: 13 | 15 | |
| checks_run: wrong_cut_linked_and_too_large_are_misses | rs-checks: a_kept_pass_that_is_wrong_cut_linked... | a cache with a second name is accepted |
| checks_run: judge_at_publish | rs-checks: what_changes_the_program_or_begins_an_update... | the judge is not asked again before it writes |
| checks_run.review: held_mmap_before_worker_dispatch | rs-checks: a_file_that_changes_between_its_digest... | the digest is not verified before the command |
| checks_run.review: fresh_full_failure_before_later_abort | rs-checks: a_failure_of_a_fresh_full_run... | the old pass is not taken from the disk first |
| checks_edit: program_is_asked_before_anything | rs-checks: the_hook_of_an_edit_asks... | the event is read before the program is asked |
| checks_edit: a_stop_ends_what_it_started_and_keeps_the_file | rs-checks-stop: a_stop_of_the_hook_of_an_edit... | the hook does not listen to the signals |
| checks_stacks: only_our_group_and_first_signal | rs-checks-stop: a_stop_while_a_service_starts... | a second signal cuts the down |
| pace_run: required_parts_and_skips | rs-pace: a_phase_needs_its_parts... | the heavy stage goes on after a failure |
| pace_run: full_and_fresh_groups | rs-pace: a_full_run_and_a_fresh_group... | a fresh group forgets the passes of the others |
| pace_run: two_runs_keep_changes_without_resurrection | rs-pace: two_runs_at_once... | each run writes the cache that it read at first |
| pace_run: full_failure_after_concurrent_pass | rs-pace: a_full_failure_takes_away... | a full failure does not take the pass away |
| pace_groups: planner_killed_sweeps_its_stacks | rs-pace-stop: a_planner_that_is_killed... | the supervisor does not stop its services |
| pace_groups: killed_supervisor_in_run_and_selector (4 ways) | rs-pace-stop: a_supervisor_that_is_killed... (3) | the planner does not see that it is gone; Cargo is not stopped |
| **test_rs_flow**, to **test_rs_flow_states**: 9 | 13 | |
| flow.safety: before_program_or_state | rs-flow-asked: an_order_never_decides... | the program is asked for before the order |
| flow.safety: reentry | rs-flow-asked: a_check_or_a_hook_that_an_order_starts... | that order is let decide |
| flow.safety: digest_read | rs-flow-asked: only_the_text_that_was_read... | the digest is not compared |
| flow.safety: program | rs-flow-asked: without_its_program_no_command... | one command believes any program |
| flow_ops.safety: decisions | rs-flow-cuts: a_decision_that_is_cut_once_written... | the approval is written in two times |
| flow_ops.safety: cut_hook | rs-flow-cuts: a_hook_that_was_cut...; a_change_of_state_that_is_cut_before_its_hook...; the_mark_of_a_hook_goes_in_the_record... | recovery leaves the mark; the change has no mark; the mark of the record is not looked at |
| flow_ops.safety: cas | rs-flow-cuts: a_start_that_finds_the_list_changed...; an_approval_or_a_block_never_writes_over... | the list is not compared with what was read |
| flow_ops.safety: proof_changed | rs-flow-cuts: a_start_that_finds_the_proof_changed... | the proof is not looked at again |
| flow_ops.review: retry (3 changes, 2 cuts) | rs-flow-cuts: a_change_of_state_that_is_cut_between... | a start that was noted is refused |
| flow_ops.safety: the lock at each cut | rs-flow-cuts: each_command_that_writes_waits... | the recovery takes no lock |

How a cut is made without a point inside the program: between the proof and the list, the system kills it by the size of the file that it
writes (`ulimit -f`); around a hook, the runner of the project kills its parent; after the last write, it is killed when the file is another.
What changes in the middle: a Git of the test edits the file when it is asked; for an approval and a block, which ask Git for nothing, a
large list and an edit while it is read, repeated until two were refused.
What no longer is: the comparison of each answer with the Python, which goes away (R2).

| Suite, alone | Before | Now | Now, four at a time |
|---|---|---|---|
| test_rs_checks | 37 s | 12 s | 16 s |
| test_rs_flow_states | 34 s | 23 s, with the 9 tests that came from test_rs_flow | 27 s |
| test_rs_flow | 44 s | 29 s: only the proofs, then in Python; below, in bun | not measured |

Second half: proofs, verification and its queue, merges, and the judge. `tests/bun/factory.js` and `merges.js` make the projects.

| Test of before | Test of now | What was broken |
|---|---|---|
| **test_rs_flow** (proofs): 9, of which 4 never ran | rs-proofs: 14, and 1 in check | |
| Cases.lost | code_that_a_merge_left_out... | what is left out is not said |
| Delivery.new_work | a_delivery_stays... | what the review lacks is not looked at |
| Corrections.fetched (2 ways) | what_was_fetched_without_... (2) | the review of any tip covers all |
| changed | a_review_never_writes_over... | the record is written without comparing it |
| places.commit_changed * | a_run_that_ends_in_another_commit... | the commit at the end is not looked at |
| places.failure * | a_run_that_fails_takes_away... | the failure is not noted; a shorter run lowers a full one |
| places.partial * | check: a part of the checks... | the two guards of a group; the two of a `--*-only` |
| places.stores (6 faults) * | a_place_for_the_passes_with_a_wrong_... (6) | the lock can be any file; the passes are read through a link |
| Records.failed_after_update | after_an_update_a_run... | the judge is asked before the pass is taken away |
| **test_rs_factory_verify**: 22 | 23 | |
| Candidates (5) | the_program_of_the_commit...; without_the_program...; who_calls...; what_a_run_of_before...; the_installation_judges... | the installation judges a commit; a launcher that failed is believed; the environment goes on; old scripts stay; the kind is not written |
| Kept (2) | a_result_counts_only...; a_failure_takes... | the kind is not looked at; a failure is written as a pass |
| Trees (3) | a_tree_of_somebody_else...; a_worktree_where...; nothing_is_written... | a folder without the mark is taken; a worktree in use is taken; it writes through a link |
| Ends (4) | a_run_that_is_killed...; a_check_that_was_stopped...; a_run_that_is_told...; a_result_that_another... | the old result stays; a stop is not looked at; no lock at the write |
| Programs; State (3); Place | the_queue_counts...; a_queue_that_is_broken...; ...only_in_part...; a_git_that_is_killed...; a_commit_that_cannot... | a short name counts; any entry is valid; it is written in place; the death of Git is a no; one failure stands for all |
| Processes (3) | a_drain_that_is_told...; a_drain_that_is_killed...; a_commit_never_waits... | the stop is not looked at; what was pending is dropped; the hook waits |
| Inside.exact_name_of_the_order * | a_check_that_an_order_left... | the name of the order goes to the check |
| **test_rs_integrate**: 31 | 35 | |
| Proofs (6) | a_pass_... (6); where_git_ignores_smff...; a_merge_that_fails...; a_tag_with... | each condition of a pass that serves; a failed check merges; the name of a tag is taken |
| Twins (13 projects) | what_it_is_asked...; the_filters_of_the_project... | an unknown name is not refused; the filter is not run |
| Git (2), Obstructions (3) | a_branch_that_does_not_merge...; a_repository_that_refuses...; a_file_that_... (3) | no `merge --abort`; no words to go back; each kind of file is not looked at |
| Receive (2) | a_merge_that_ran_only_its_zones...; a_checkout_that_goes... | zones count as a whole pass; the branch of the checkout is not looked at |
| Queue (3) | the_queue_goes_in_order...; an_integration_that_is_killed / told... | a branch stays in it; the guard does not kill; the stop is not looked at |
| Races (5) | a_main_line_that_never_stops... / that_moves...; a_pass_that_changes...; a_file_that_is_written...; a_kill_while_git... | five attempts; the old commit is not compared; the pass is not read again; `read-tree --reset`; the result is kept after the move |
| Cuts (9 points) | a_drain_that_is_killed_..._can_be_repeated (9) | it leaves the queue before the merge; it tells before the move |
| **test_rs_judge**: 10 | rs-gates: 5, and 6 of Cargo | |
| gates (3) | a_file_that_changed_since...; no_gate_answers_... (2) | any kept digest is the same; any program is right; a cut update is whole; a refused run keeps its pass |
| judge.programs | kernel: r5_only_the_program... | any program is right |
| judge.cut in each point | update: r10_an_update_that_is_killed_at_any_write... | a cut update is whole |
| judge.journal | a_journal_of_an_update_that_nobody_can_read... | another state is an end |
| unseen: a part of the history | kernel: r4_a_clone_with_a_part... | it is not asked to Git |
| base: hook, filters | base: r10_a_read_runs_no_hook..., no_filter... | its two guards (the hooks and the lock of the index); filters are not off |
| log | nothing_that_a_session_says... | the identifier is written, and not its hash |

`*`: these tests were not run by their suite (a file without `unittest.main()`, and a `load_tests` that left one out). Now they are.

Points held from outside: a false `git` that waits in a pipe or dies, a lock that the test has, a file size limit, a check that kills its
parent, a hook of Git on the transaction. No test waits for a moment of the clock to kill.
The answers of the merges are no more compared with the Python (R2): what it did in each of those projects is asked to the program.
Gone with them: `tests/factory_support.py`, the comparisons of `tests/twins/`, and the probes of six crates, which nobody built.

| Suite, alone | Before | Now | Now, two at a time |
|---|---|---|---|
| test_rs_flow (the proofs) | 34 s | 13 s | 14 s |
| test_rs_factory_verify | 78 s | 16 s | 17 s |
| test_rs_integrate | 120 s | 35 s | 34 s |
| test_rs_judge | 36 s | 6 s, and what went to Cargo is in test_rust_code | 6 s |

Third part: the whole story. `tests/bun/story.js` makes the project, by an export, and has its steps; `switch.js` is the rehearsal of the switch.

| Test of before | Test of now | What was broken |
|---|---|---|
| **test_rs_story**: 3 | rs-story: 4 | |
| project | a_feature_goes_from_pending_to_done... | a change of state is told as another; a part of `check.sh` still calls the Python |
| revocation | a_run_that_fails_takes_the_pass_away... | a failure keeps the pass (Rust); the shell does not delete it when the program is gone (entry) |
| missing_candidate | a_branch_that_asks_for_another_program... | its two guards: the program of here answers for it, and any answer is right |
| what each project looked at when it was made | each_entry_calls_the_program... (17 commands, the hook and `check.sh`) | `verify` still calls the Python; the hook has no `{}` |
| **test_rs_story.mixed**: 1 | rs-story-mixed: 1 | the queue does not say the whole folder |

New in the story: without the merge the feature cannot be `done`; before, only the mixed one looked at it.

What stage C changes in `switch.js` (T48): the entries themselves change, so `switchChecks` and `switchAll` go, and `prepare` only exports; `poison` then
puts a `python3` in the PATH that leaves its name, for no entry may start any. Today 22 gates are poisoned, and `inventory.py`, `optional.py`,
`next-phase`, `spec-check` and `export` are still Python. The tests and `rs-story.json` stay as they are. `rs-story-mixed` and its suite go with the Python.

Not moved, by the owner (2026-12-30: no test of the Python is of the migration), and they go whole at the switch: `tests/test_unseen.{sh,py}`,
`tests/unseen.py`, `tests/twins/`, `tests/test_ported.{sh,py}`. Gone, for nobody uses them: `tests/rs_probe.py`, `tests/rs.sh`, `rs/smff/tests/interfaces/`.

| Suite | Before | Now |
|---|---|---|
| test_rs_story | 80 s | 33 s |
| test_rs_story.mixed | 48 s | 28 s |

All the suites of the gates, one after another: checks and pace 23 s (limit 180); states 22, proofs 14, verification 18, merges 35, judge 6, story 33
and mixed 28, 156 s (limit 300). `test_unseen` (38 s, Python) is not in the sum. With other work that filled the computer (load 25 to 33) the same took 39 s and 303 s.
