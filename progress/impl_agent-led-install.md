# Implementation log — agent-led-install (FEAT-012)

Phases 1 to 5 are in [impl_agent-led-install-start.md](impl_agent-led-install-start.md).

## Phase 6 — The page for the agent

### R<n> → test (`tests/test_install_texts.py`, run by `tests/test_install.sh`)
- R1 → `test_r1_the_page_is_core_so_that_init_finds_it_in_every_project_and_is_read_at_once`, `test_r1_the_steps_are_numbered_and_each_says_how_to_know_that_it_worked`,
  `test_r1_the_steps_go_from_the_folder_to_a_complete_installation_in_this_order`, `test_r1_every_command_and_option_it_names_exists`,
  `test_r1_every_cli_the_renderer_knows_is_named_and_no_other`, `test_r1_what_it_says_a_command_prints_is_what_the_code_prints`,
  `test_r1_every_reason_for_a_file_in_the_way_has_what_to_do`, `test_r1_it_never_tells_to_delete_or_overwrite_a_file_of_the_team`,
  `test_r1_its_links_resolve`, `test_r1_the_readme_gives_one_sentence_and_init_sends_the_agent_to_the_page`
- R2 → `test_r2_one_block_of_at_most_six_questions_without_the_words_of_the_framework`,
  `test_r2_they_are_asked_in_the_language_of_the_person_and_i_do_not_know_gets_a_proposal`, `test_r2_the_forbidden_words_are_found_in_any_case_and_number`
- R4 → `test_r4_the_brief_is_shown_whole_then_the_answer_awaited_then_the_agreement_written_before_init`, `test_r4_the_agreement_line_is_forbidden_before_a_yes`
- R10 → `test_r10_the_answers_decide_every_module_of_the_catalogue`, `test_r10_the_answers_decide_the_implementers_and_the_checks`,
  `test_r10_the_person_hears_each_choice_in_one_plain_sentence`

### Deviations
- `tests/test_modules_texts.py` (FEAT-011): `MADE = ('docs/previous',)`. Its scan took `docs/previous/`, where the page moves a file of
  the team, for a missing document of the core. The design names that folder, and the page is core, so the scan reads it.

### Decisions
- `INSTALL.md` is core, so `/init` finds it in every project; fleet's names in it go under "if `.agents/lib/update.py` exists".
- Twelve numbered steps, the design's flow plus "Prepare the folder", each with "Done when" and, if it runs something, a fenced block.
  The table of choices, the reasons of a refusal, ignored files and "Already installed" are unnumbered sections.
- The CLI restarts in step 12, not after `init --apply`: a new session would not go on, as the exported `AGENTS.md` sends only `FRESH`
  and `PARTIAL` to `/init`. `/init` sends the agent to the step that the brief shows.
- `.harness/installed.json` is committed with `git add -f`, as `docs/maintenance.md` says; SMFF's `.gitignore` ignores `/.harness/`.

### Open
- `docs/framework-map.md` §0.5 still counts `init --validate` for "complete"; the exported `AGENTS.md` §1 does not name `ADAPTING`.
- `init --plan` never proposes `codex` (none in `CLI_SIGNS`): the agent names its own CLI. A folder inside another repository is not handled.

### For phase 7
- The commands in order are the fenced blocks of steps 1, 3, 4 and 7–11, with `<smff>`, `<project>`, `<cli>[,<cli>]` and
  `'<language>=<glob>[,<glob>]'` to fill. Done by hand on an empty folder and on a repository with `AGENTS.md`, `CLAUDE.md`,
  `.claude/settings.json` and a `/specs/` rule: both end with `init --pending` and `./check.sh --quiet` at 0.
- R12: the page tells the agent not to name SMFF in the project's own files; the trial checks what the agent wrote there.

## Phase 7 — From start to end

- R12 → `tests/test_install_e2e.py`: `test_r12_from_an_empty_folder_the_page_ends_complete_and_names_smff_in_no_file_of_the_project`,
  `test_r12_from_a_repository_the_page_ends_complete_and_every_byte_of_the_team_is_kept_or_moved`. About 10 s; in
  `run-suites.sh` as `test_install_e2e`; skipped with its reason without Git or Bash.
- R1 → `docs/framework-workflow.md` and `docs/framework-customization.md` send to `INSTALL.md`.
- The commands, the options and what each step promises are read from the page: five broken copies of it (an unknown option,
  a wrong promise, no `git add -f`, two steps with one number, a `git rm` instead of the move) each fail the test.
- The test writes the texts of two invented projects and says yes for the person: it proves the page, not an agent.
- `test_r8_a_signal_stops_the_copy_and_nothing_stays` failed whenever the suite ran in the background, because a shell starts
  such a process with SIGINT ignored and the export respects that. The test now sets its own handler, and
  `test_r8_a_signal_that_the_caller_ignores_does_not_stop_the_copy` covers the other case. The code did not change.
- Out of date and not in this phase: `docs/framework-map.md` §0.5 counts `init --validate` as complete; the exported
  `AGENTS.md` §1 does not name `ADAPTING`; `.gitignore` hides `.harness/installed.json`, which `docs/maintenance.md` commits.
- For the Closure: the two trials (T16) must look at what the agent wrote in the project's own files and whether it waited
  for the yes; the review takes phases 4 and 5 with the security lens.

## Closure — Two installations by a new agent (T16)

Two agents had only the sentence of the README and the answers of an invented person: an empty folder, in Spanish, with a person
who is not technical; and a repository with code, its own `AGENTS.md`, `CLAUDE.md`, Claude Code settings and a `/progress/` rule.
Both ended with `check.sh` and `init --pending` at 0, no name of the framework, and every file of the team kept or moved.
Neither wrote before a yes; "I suppose so" was not taken as one, and the page was shown whole again after a change.

Corrected, each found by them:
- The conventions written in `steering/` reached no agent: the page now registers them with `add-steering`, the end-to-end test
  asks `brief` for them, and `check.sh` warns of one that is written and not registered.
- `AGENTS.md` §6 kept a table of examples that `init --pending` did not see: it now points to `PROJECT.md`.
- Unit tests only on `phase` did not run in `check.sh`: the page says `phase` and `delivery`.
- `.claude/settings.local.json` is ignored by Git, so the rest of the team lost its rules: the page says to add it.
- Also in the page: headings and agreement in the person's language, the name for the agreement, how to show its empty line, `team`
  is off until its rules are agreed, what a second person runs, and the commit in a folder that was empty.

Left as they are:
- What is in the way is found in two rounds (`export`, then `init --apply`), because the CLIs are not known in the first.
- A team's ignore rule on `progress/` hides the files that come later too. `suggest-checks` proposes `phase` alone.
- The example for one role applies to `implementer`, a name that no longer exists when the role is of a language.

## Traceability R<n> ↔ test

From the names of the tests in the files this feature changed (`trace`); a row no
test name covers keeps what was written in it by hand.

| R | Tests |
|---|---|
| R1 | `tests/test_install_git.py::test_r1_the_way_back_of_the_page_leaves_the_branch_of_the_team_as_it_was`<br>`tests/test_install_texts.py::test_r1_every_cli_the_renderer_knows_is_named_and_no_other`<br>`tests/test_install_texts.py::test_r1_every_command_and_option_it_names_exists`<br>`tests/test_install_texts.py::test_r1_every_reason_for_a_file_in_the_way_has_what_to_do`<br>`tests/test_install_texts.py::test_r1_it_never_tells_to_delete_or_overwrite_a_file_of_the_team`<br>`tests/test_install_texts.py::test_r1_its_links_resolve`<br>`tests/test_install_texts.py::test_r1_the_page_is_core_so_that_init_finds_it_in_every_project_and_is_read_at_once`<br>`tests/test_install_texts.py::test_r1_the_readme_gives_one_sentence_and_init_sends_the_agent_to_the_page`<br>`tests/test_install_texts.py::test_r1_the_steps_are_numbered_and_each_says_how_to_know_that_it_worked`<br>`tests/test_install_texts.py::test_r1_the_steps_go_from_the_folder_to_a_complete_installation_in_this_order`<br>`tests/test_install_texts.py::test_r1_what_it_says_a_command_prints_is_what_the_code_prints` |
| R2 | `tests/test_install_texts.py::test_r2_one_block_of_at_most_six_questions_without_the_words_of_the_framework`<br>`tests/test_install_texts.py::test_r2_the_forbidden_words_are_found_in_any_case_and_number`<br>`tests/test_install_texts.py::test_r2_they_are_asked_in_the_language_of_the_person_and_i_do_not_know_gets_a_proposal` |
| R3 | `tests/test_install.py::test_r3_the_brief_asks_for_every_part_and_for_who_agreed_and_when`<br>`tests/test_install_complete.py::test_r3_a_brief_that_is_missing_refuses_init`<br>`tests/test_install_complete.py::test_r3_a_brief_with_a_place_to_write_refuses_init_and_changes_no_file`<br>`tests/test_install_complete.py::test_r3_a_feature_list_nobody_can_read_refuses_init_and_changes_no_file`<br>`tests/test_install_complete.py::test_r3_an_empty_brief_is_a_missing_one`<br>`tests/test_install_complete.py::test_r3_an_empty_section_of_the_brief_refuses_init`<br>`tests/test_install_complete.py::test_r3_the_agreement_alone_refuses_init` |
| R4 | `tests/test_install_texts.py::test_r4_the_agreement_line_is_forbidden_before_a_yes`<br>`tests/test_install_texts.py::test_r4_the_brief_is_shown_whole_then_the_answer_awaited_then_the_agreement_written_before_init` |
| R5 | `tests/test_install.py::test_r5_a_new_project_has_the_skeletons_and_no_document_of_smff`<br>`tests/test_install.py::test_r5_a_skeleton_is_headings_with_their_markers_and_nothing_of_smff`<br>`tests/test_install.py::test_r5_a_source_without_the_skeletons_refuses_to_export`<br>`tests/test_install.py::test_r5_the_feature_list_and_the_progress_files_hold_no_example_work`<br>`tests/test_install.py::test_r5_the_files_of_steering_hold_a_marker` |
| R6 | `tests/test_install.py::test_r6_a_feature_list_that_cannot_be_read_never_means_nothing_left`<br>`tests/test_install.py::test_r6_a_heading_with_its_marker_is_one_place`<br>`tests/test_install.py::test_r6_a_heading_without_text_is_a_place_in_the_brief_and_the_design_only`<br>`tests/test_install.py::test_r6_a_line_with_a_hash_in_a_code_block_is_not_a_heading`<br>`tests/test_install.py::test_r6_a_marker_has_its_file_line_and_instruction_in_every_document`<br>`tests/test_install.py::test_r6_a_marker_without_an_instruction_is_still_a_place`<br>`tests/test_install.py::test_r6_a_render_does_not_bring_back_a_steering_file_that_was_deleted`<br>`tests/test_install.py::test_r6_a_rule_or_a_comment_is_not_text_and_a_diagram_is`<br>`tests/test_install.py::test_r6_a_steering_file_is_written_or_deleted`<br>`tests/test_install.py::test_r6_text_about_markers_is_not_a_marker`<br>`tests/test_install.py::test_r6_the_command_lists_what_is_left_until_there_is_nothing`<br>`tests/test_install.py::test_r6_the_name_of_the_project_and_the_first_features_are_places`<br>`tests/test_install.py::test_r6_the_text_under_a_deeper_heading_is_text_of_the_ones_above`<br>`tests/test_install_git.py::test_r6_a_long_line_of_spaces_takes_no_time` |
| R7 | `tests/test_install.py::test_r7_a_declared_steering_file_with_a_marker_fails_the_check`<br>`tests/test_install.py::test_r7_a_project_is_new_by_its_brief_or_by_its_inventory`<br>`tests/test_install_complete.py::test_r7_a_place_that_comes_back_or_a_broken_role_does_not_hide_the_places`<br>`tests/test_install_complete.py::test_r7_an_installation_with_something_left_is_not_complete_until_it_is_written`<br>`tests/test_install_complete.py::test_r7_complete_is_said_when_nothing_is_left` |
| R8 | `tests/test_install_existing.py::test_r8_a_destination_that_is_no_folder_or_is_the_source_is_refused`<br>`tests/test_install_existing.py::test_r8_a_folder_whose_parent_admits_nothing_new_can_still_be_used`<br>`tests/test_install_existing.py::test_r8_a_link_a_file_or_a_folder_in_the_wrong_place_is_in_the_way`<br>`tests/test_install_existing.py::test_r8_a_readme_is_kept_whatever_it_is`<br>`tests/test_install_existing.py::test_r8_a_repository_keeps_every_byte_and_only_gains_our_files`<br>`tests/test_install_existing.py::test_r8_a_worktree_reached_through_a_link_is_a_repository_too`<br>`tests/test_install_existing.py::test_r8_an_empty_folder_gets_everything_and_its_inventory_lists_it`<br>`tests/test_install_existing.py::test_r8_an_ignore_file_receives_only_the_lines_it_lacks`<br>`tests/test_install_existing.py::test_r8_an_ignore_file_that_lacks_nothing_is_not_touched`<br>`tests/test_install_existing.py::test_r8_files_in_the_way_are_all_listed_and_nothing_is_written`<br>`tests/test_install_existing.py::test_r8_git_reads_the_new_lines_after_the_old_ones`<br>`tests/test_install_existing.py::test_r8_nothing_is_written_in_another_repository`<br>`tests/test_install_existing.py::test_r8_the_same_name_in_another_case_is_in_the_way_on_any_disk`<br>`tests/test_install_existing.py::test_r8_the_team_can_choose_modules_and_a_second_export_is_refused`<br>`tests/test_install_existing.py::test_r8_what_cannot_be_read_or_written_is_known_before_anything_is`<br>`tests/test_install_halfway.py::test_r8_a_disk_that_fails_leaves_everything_as_it_was`<br>`tests/test_install_halfway.py::test_r8_a_disk_without_room_is_known_before_the_copy`<br>`tests/test_install_halfway.py::test_r8_a_new_folder_goes_with_what_was_in_it`<br>`tests/test_install_halfway.py::test_r8_a_signal_stops_the_copy_and_nothing_stays`<br>`tests/test_install_halfway.py::test_r8_a_signal_that_the_caller_ignores_does_not_stop_the_copy`<br>`tests/test_install_halfway.py::test_r8_an_export_waits_for_the_one_that_is_writing`<br>`tests/test_install_halfway.py::test_r8_two_exports_at_once_leave_one_installation`<br>`tests/test_install_halfway.py::test_r8_what_cannot_be_removed_is_named`<br>`tests/test_install_halfway.py::test_r8_what_someone_else_writes_during_the_copy_stays` |
| R9 | `tests/test_install_git.py::test_r9_a_generated_file_that_another_machine_rendered_is_no_file_of_the_team`<br>`tests/test_install_git.py::test_r9_add_agent_changes_nothing_when_a_render_would_refuse_and_works_after`<br>`tests/test_install_git.py::test_r9_init_apply_says_what_was_moved_or_left_and_what_it_warns_of`<br>`tests/test_install_git.py::test_r9_r11_after_clean_on_a_branch_the_drift_of_another_is_still_found`<br>`tests/test_install_git.py::test_r9_what_clean_leaves_to_the_team_is_theirs_with_our_header_too`<br>`tests/test_install_record.py::test_r9_a_render_that_is_killed_leaves_nothing_that_it_would_not_write_or_clean`<br>`tests/test_install_record.py::test_r9_a_render_that_stops_halfway_records_what_it_wrote`<br>`tests/test_install_record.py::test_r9_renders_at_the_same_time_leave_a_whole_record`<br>`tests/test_install_record.py::test_r9_the_record_holds_the_cli_and_the_digest_of_each_file_a_render_wrote`<br>`tests/test_install_settings.py::test_r9_a_clone_with_settings_of_the_team_passes_its_check`<br>`tests/test_install_settings.py::test_r9_a_file_with_our_header_at_the_place_of_a_new_command_is_never_lost`<br>`tests/test_install_settings.py::test_r9_a_generated_file_that_someone_edited_is_not_deleted_and_stops_being_ours`<br>`tests/test_install_settings.py::test_r9_a_link_or_something_else_in_the_way_is_refused_and_never_followed`<br>`tests/test_install_settings.py::test_r9_a_record_that_is_broken_or_leaves_the_project_is_no_record`<br>`tests/test_install_settings.py::test_r9_a_render_writes_its_own_files_again`<br>`tests/test_install_settings.py::test_r9_a_team_keeps_every_byte_with_and_without_a_record`<br>`tests/test_install_settings.py::test_r9_clean_deletes_what_a_render_wrote_and_the_folders_that_this_leaves_empty`<br>`tests/test_install_settings.py::test_r9_each_render_changes_nothing_when_it_would_replace_a_file_of_the_team`<br>`tests/test_install_settings.py::test_r9_init_apply_changes_nothing_when_it_would_replace_files_of_the_team`<br>`tests/test_install_settings.py::test_r9_no_link_is_followed_to_delete`<br>`tests/test_install_settings.py::test_r9_without_a_record_an_edit_cannot_be_seen_so_nothing_is_lost` |
| R10 | `tests/test_install_texts.py::test_r10_the_answers_decide_every_module_of_the_catalogue`<br>`tests/test_install_texts.py::test_r10_the_answers_decide_the_implementers_and_the_checks`<br>`tests/test_install_texts.py::test_r10_the_person_hears_each_choice_in_one_plain_sentence` |
| R11 | `tests/test_install.py::test_r11_the_list_of_places_is_core_and_the_skeletons_go_with_fleet`<br>`tests/test_install_complete.py::test_r11_a_file_nobody_can_read_says_no_more_than_before`<br>`tests/test_install_complete.py::test_r11_init_the_brief_and_the_check_give_their_present_results`<br>`tests/test_install_existing.py::test_r11_an_update_touches_no_file_of_the_team`<br>`tests/test_install_git.py::test_r11_a_place_that_clean_left_to_the_team_has_no_drift_in_an_installed_project`<br>`tests/test_install_git.py::test_r11_a_strange_or_unregistered_file_in_steering_fails_no_check`<br>`tests/test_install_git.py::test_r9_r11_after_clean_on_a_branch_the_drift_of_another_is_still_found`<br>`tests/test_install_record.py::test_r11_a_render_replaces_what_is_there_as_always`<br>`tests/test_install_record.py::test_r11_a_render_works_where_the_record_cannot_be_written`<br>`tests/test_install_record.py::test_r11_init_apply_replaces_what_is_there_as_always`<br>`tests/test_update.py::test_r11_a_project_with_fleet_plans_the_update_of_another`<br>`tests/test_update.py::test_r11_an_update_adds_no_brief_and_removes_nothing` |
| R12 | `tests/test_install_e2e.py::test_r12_a_convention_that_somebody_wrote_and_did_not_register_is_said_by_the_check`<br>`tests/test_install_e2e.py::test_r12_from_a_repository_the_page_ends_complete_and_every_byte_of_the_team_is_kept_or_moved`<br>`tests/test_install_e2e.py::test_r12_from_an_empty_folder_the_page_ends_complete_and_names_smff_in_no_file_of_the_project` |
