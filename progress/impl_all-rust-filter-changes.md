# FEAT-025, phase 8 (T10): the tests of `changes`, to bun

245 tests of 17 Python files are 243 tests of 17 bun files, with the same names: `tests/test_changes_X.py` is `tests/bun/changes-X.test.js`.
Three names of a folder (capitals, a line break, bytes with a meaning for the shell) are one test, `ways: r11_a_folder_with_an_odd_name`, with a
case for each. Nothing else was joined or taken out. Each rule below was broken in `rs/changes/src`, its test failed, and it was put back.
A name is given by its beginning, and what was broken is behind it.

| File, tests | Test and what was broken |
|---|---|
| limit, 1 | r3_a_git_that_takes_too_long: 60 seconds, not 20 |
| runs, 15: what others wrote does not run | r12_a_monitor: `core.fsmonitor` is not off · r12_a_hook_of_the_folder: `core.hooksPath` is not off · r12_a_hook_of_the_settings: it stays enabled |
| | r12_a_merge_driver: its program is left · r12_a_filter_is_also_off: the program of the filter is left · r12_r13_an_object: Git can ask the server |
| | r12_the_folder_that_is_looked_at: `core.worktree` is believed |
| shown, 24: what is read | r3_a_replaced_commit: both walls against `git replace` · r3_the_ends_of_line: `safecrlf` is on · r3_a_file_that_git_left_out: it counts as gone |
| | r3_what_is_not_text: another size · r3_a_file_with_a_filter_that_changed: no filter is known · r3_a_repository_inside: it is not named |
| | r9_one_with_the_name_of_a_secret: no name is · r6_the_remarks_are_not_in_it: they are |
| | r5_with_part_of_the_history: it merges · r5_the_attributes_of_this_computer: they are not taken · r5_a_driver_decides: it is not said |
| hidden, 28: what Git hides | r3_a_submodule_says: all are the same · r3_a_repository_inside_that_says: only one side of a worktree is asked |
| | r3_what_is_only_prepared: it is not looked for · r3_what_a_rule_that_nobody_sees: it is not named · r5_a_submodule_at_another: a plain conflict |
| | r5_a_file_of_commits: it is read · r12_nobody_else: the folder is 755 · r12_only_the_commands: any command is let |
| list, 17: what waits | r2_two_versions: that of the server is hidden · r1_the_folder_of_verify: it is listed · r1_work_that_is_in: it is not seen as received |
| | r1_a_squashed_branch: the past of the line is not asked · r1_r2_work_that_only: the line of the server does not count · r1_the_head_of_the_server: it is a branch |
| | r12_names_of_others: no quotes · r12_a_text_of_a_commit: raw · r1_two_things: no other name · r1_which_is_the_main_line: the first of two |
| | r1_what_cannot_be: no commit is not said; gone is not said · r1_what_nobody_read: it is not said · r1_a_copy_with_part: no notice |
| | r2_the_main_line_of_the_server: the fetch goes the other way |
| said, 20: how it is said | r2_how_many: another count · r3_what_is_saved_and_then: the saved one is not said · r5_with_something: it says "this version" |
| | r5_which_main_line: both · r1_a_conflict_that_leaves: a conflict counts as received · r1_a_work_that_brings: no date is looked at |
| | r1_the_names_that: "and more" is lost · r2_r12_the_folder: the folder is not quoted |
| one, 9: one change | r3_what_is_saved: only the commit · r3_each_kind: no "another kind" · r3_work_without: it is not said · r3_a_file_of_rules: what it leaves out is lost |
| | r4_each_file: no order; no reason · r5_a_run: another code · r5_a_review_counts: of any version · r5_a_review_that_came: it is not said · r5_the_conflicts: no names |
| between, 23: a save and others | r8_no_other_git: no lock · r8_a_branch_that_comes: the last commit is not asked again · r8_one_that_comes: what is undone is not found |
| | r8_a_branch_at_the_same: it is not said · r8_git_ends_badly: it is not said · r8_no_command: a command is given · r8_what_the_commit_runs: its hooks are not said |
| | r9_two_that_save: no exclusion · r9_after_a_cut_only: any lock is ours · r10_no_commit_says: it saves · r10_the_main_line_with: capitals count |
| | r10_a_folder_in_the_place: it is not said · r10_the_command_for_the_lists: `git add` of what is gone |
| ways, 9: the commands | r11_a_folder_with_an_odd_name: no quotes · r11_the_name_of_the_main_line: no quotes · r11_a_branch_with_the_name: no `^0` |
| | r9_a_secret_that: the command forgets it · r11_a_conflict_..._looks_like_an_option: no `--` · r11_a_conflict_..._only_the_server_has: a name, not the commit |
| | r8_the_message: no message is piped · r11_a_feature_whose_start: it is not said · r11_what_was_left_out: it is not said |
| module, 3 | Nothing of it is in `rs/changes`: they look at the launcher and the list of modules, and nothing was broken there |
| save, 20 | r8_what_changed_after: the tree is not compared · r8_a_file_that_changes: nor when it is made · r8_a_hook_that_changes: it is not said |
| | r8_the_files: what is prepared is not put right · r9_what_is_not_in_it: all of it is · r8_a_hook_that_fails_after: the second commit is not said |
| | r8_a_hook_that_fails_leaves: the index stays · r9_an_order: it saves · r9_what_is_half_done: it saves · r9_without_a_branch: it saves |
| | r9_killed_after: the cut is not seen · r9_cut_before: an empty index is read · r9_the_lock_of_git: it is not said · r9_a_secret_is_saved: never |
| | r10_in_the_main_line: all of it · r8_no_message: an empty one passes |
| lost, 19 | r11_a_file_in_the_place, r11_by_hand_..._over_a_file: what is in the way is not looked at · r11_by_hand_..._is_prepared: Git is not asked |
| | r13_the_way_back: `switch` writes over what Git ignores; nobody looks before · r11_what_is_not_known: it counts as clear · r11_what_git_replace: a command is given |
| | r11_two_records: the last one wins · r11_another_feature: the names are not compared · r13_a_folder_with_remarks, _with_another, _with_a_rebase: it goes |
| | r13_commits_without_a_branch: they go |
| killed, 6 | r12_nothing_stays: the folder stays · r12_nothing_is_printed: it is · r12_what_a_killed_process_left: it stays · r12_what_was_cut: it stays |
| | r12_a_folder_that_another_made: its mark is not read; its rights are not looked at |
| next, 15 | r11_from_files: no next step · r11_without_a_review: all are reviewed · r11_waived: no `--only-records` · r11_a_conflict: it is let in |
| | r11_a_tag: a name, not the commit · r11_without_the_module_factory: `integrate` is given · r11_a_name_that_is_a_command: no quotes |
| | r13_what_a_server_squashed: it is not said · r13_no_folder_goes: the order is not looked at |
| planted, 11 | r6_a_name_is: the second is lost without a word · r6_with_the_main_line: it is not said · r6_many: no limit · r6_a_secret: it is quoted |
| | r6_the_remarks_of_a_branch: they are not counted · r7_remarks_that_only: not said · r6_remarks_that_only: not read · r6_a_file_with_no_more_room: it writes |
| | r6_one_that_nobody: it is shown · r6_a_long_line: whole · r7_two_copies: it is not said |
| remarks, 14 | r6_a_remark_keeps: the next line · r6_with_one_folder: they are in the change · r7_two_copies: no union · r6_a_line_that: not counted |
| | r6_a_link: it is followed · r6_a_remark_of_an_older: it is not said · r6_the_version_of_the_server: another file · r7_an_order: it solves · r7_what_only: it solves |
| | r7_the_request: no mark · r6_what_is_in_the_place, r7_remarks_that_git_ignores: not said · r6_many: no lock · r6_a_person: nothing is read |
| team, 9 | r11_what_was_proved: it is saved first · r11_code_that: it is not · r11_only_a_person: any role · r11_light: no evidence is asked |
| | r11_the_review_is: the commit is not compared · r11_a_policy, r11_a_change_does_not: they are not compared · r11_a_refusal, r11_done_is: it does not count |

Three tests ask more than before, because a rule could be broken and nothing failed: the rights of a folder that another made; a refusal in the
main line against an approval in the change; and a file that comes after the command to go back was given.

- The program and its probe are built once for a suite, and a project once for a process: each test has a copy. Four files run at once (`bun_beside`).
- What only the inside says is asked of the probe that was there, not of new unit tests of Cargo.
- `changes-work.js` takes the launcher and its library of this checkout, so the tests of steps and of a team use what it has at each moment.
- Not moved, and not run by its suite: `tests/test_changes_rules.py`, 10 tests, with what it needs of `tests/test_changes_support.py`. It compares
  with the Python; `test_changes_state.sh rules` runs it.

| Suite, alone | Before | Now |
|---|---|---|
| test_changes | 44 s | 25 s, of which 20 are the limit of a Git that hangs |
| test_changes_state | 301 s, with the 10 rules | 100 s, without them |
