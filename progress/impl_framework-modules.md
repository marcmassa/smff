# Implementation log — framework-modules (FEAT-011)

## Phase 1 — Catalogue, the one way in, and the modules without a policy

### R<n> → test (`tests/test_modules.py` unless named)
- R1 → `test_every_exported_file_is_core_or_of_exactly_one_module`, `test_every_catalogue_path_is_exported`,
  `test_a_file_the_project_owns_is_core`, `test_an_entry_has_a_one_line_purpose_and_real_commands_of_its_own`
- R2 → `test_the_core_imports_no_module_and_no_module_imports_another` (list `PENDING`, 15 `team` imports),
  `test_only_optional_imports_by_name`, `test_a_shell_file_reaches_a_module_through_optional`,
  `test_report_gives_nothing_and_gate_refuses_without_the_module`,
  `test_a_name_the_catalogue_does_not_give_the_module_is_refused`, `test_the_command_line_runs_the_file_or_nothing`
- R3 (the function only) → `test_no_list_means_every_module_and_a_list_is_taken_as_it_is`,
  `test_a_malformed_selection_is_refused_and_names_the_valid_modules`,
  `test_an_unreadable_manifest_is_not_read_as_no_selection`
- R6 (in part) → `test_a_module_with_any_of_its_paths_missing_is_not_installed`,
  `test_a_required_full_verification_is_never_skipped_without_factory`
- R7 → `test_core_commands_give_the_same_result_without_insight`; with the module, `tests/test_telemetry.py`
  `test_the_result_block_sends_the_event_and_keeps_the_result`

### Deviations
- New core file `run_end.py`, not in the design: `on-run-end` is a core command but ran `digest.py`, so without
  `insight` it printed an error and skipped the project's own hooks (R7). The part that runs those hooks and reads
  the event moved there from `digest.py`, unchanged.
- `optional.py --report MODULE NAME [ARG ...]`, not in the design: `checks/result.sh` is shell and needs `report`.
- `tests/test_telemetry.py` changed more than an import: one assertion quoted the direct call in `result.sh`.

### Decisions
- `"modules": null` is malformed, `[]` is the core alone. A missing manifest reads as no list.
- `gate` names the Python file (`verify needs the module 'factory'`); naming the setting is `require_configured`'s.
- `insight` present in part now stops telemetry and digests in silence, until phase 4 reports it in `check.sh`.

### For the next phases
- Phases 2 and 3 delete entries of `PENDING` as they cut each import; a stale entry fails the test too.
- A new file of a module goes in `modules.json` in the phase that creates it: `workflow_managed.py` (3), `docs/factory.md` (7).
- Phase 4: `optional.missing(module)` gives the files to name, `_needs(what, module)` the shared message.
- `bootstrap.sh` still calls module files directly for the commands the modules provide: phase 4 guards them.
- Lines of Python under `.agents/lib` in the core: 5,550 (`optional.py` 124, `run_end.py` 83); the limit is 5,900 (R10).

## Phase 2 — What the core needs from the team files

### R<n> → test
- R11 → `tests/test_workflow_characterization.py` (without a policy) and `tests/test_workflow_characterization_team.py`
  (with one), run by `tests/test_m3.sh`: `test_every_transition_of_a_full_feature`,
  `test_every_transition_of_a_lightweight_feature`, `test_a_refused_transition_for_each_reason`,
  `test_a_refused_start_for_each_reason`, `test_the_gates_of_closure_in_their_order`,
  `test_a_work_record_needs_the_policy`, `test_approval`, `test_a_refused_approval_for_each_reason`,
  `test_an_approval_in_repository_mode_waits_for_the_provider`, `test_recovery_of_a_failed_hook` (both files),
  `test_hooks_that_warn_and_hooks_of_a_command` (both files), and the tasks and requirements the gate cannot read
- R2 → `tests/test_modules.py` `test_the_core_imports_no_module_and_no_module_imports_another`: `spec_text.py` and
  `workflow_state.py` are core and import no module; `PENDING` still has its 15 entries

### Deviations
- T5 is in two files: one would pass the 20,000 bytes a file may have.
- `PENDING` did not get shorter. What moved shared its import with something that stays until phase 3: `workflow`
  takes `validate_evidence`, `validate_checks` and `validate_closing_review` from `evidence`, `workflow_ops` takes
  `managed` from `workflow_io` and the record operations from `workflow_updates`.

### Decisions
- `record_approval` and `recover_hook` stay in `workflow_updates.py` (`team`): each already branches on
  `load_active_policy`, and the branch without a policy (`_approve_unmanaged`, `_recover_unmanaged`) is what moved.
  Moving the choice too would have made the core import `team_policy` from one more file.
- The moved names keep their leading underscore, so no line of a body or a call changed.
- T5 calls `bootstrap.sh workflow-*` only and compares the stored state too. The digests of the fixture's specs are
  literals: an approval that binds other bytes, or a changed digest format, fails it.

### For phase 3
- T5 must pass without edits. Its setup uses `create_record`, `record_approval` and `mutate_transition` of `workflow_ops`.
- `workflow_ops` (core) still gets `record_approval` and `recover_hook` from `workflow_updates`: without `team` there
  is no approval or recovery at all until the choice between the two paths moves to the core.
- `_recovery` is in `workflow_state.py` and both paths use it.
- `tests/test_workflow_safety.py` replaces `workflow_io.read_record_text`, so `update_record` must keep that name there.
- Without a policy, `workflow-approve` accepts a feature that has a work record, though a transition refuses it. T5
  records it as it is.
- Lines of Python under `.agents/lib` in the core: 5,688 (`spec_text.py` 58, `workflow_state.py` 79); the limit is 5,900.

## Phase 3 — The managed path leaves the core

### R<n> → test (`tests/test_modules_policy.py` unless named)
- R2 → `tests/test_modules.py` `test_the_core_imports_no_module_and_no_module_imports_another` (no exception left),
  `test_the_whole_path_works_without_the_module`, `test_a_failed_hook_is_recovered_without_the_module`,
  `test_every_gate_refuses_a_declared_policy_without_the_module`, `test_a_command_of_the_module_refuses_without_it`,
  `test_no_value_of_the_key_and_no_missing_file_falls_back_to_the_path_without_a_policy`,
  `test_a_manifest_that_cannot_be_read_is_not_a_project_without_a_policy`,
  `test_the_core_and_the_module_agree_on_what_declares_a_policy`
- R11 → `test_a_work_record_fails_as_it_does_with_the_module`,
  `test_an_approval_without_a_policy_still_binds_the_spec`, `test_an_approval_under_a_policy_still_binds_the_spec`
  (digests stored by the code of `main`), and T5, which passes without edits

### Deviations
- Two `team` files instead of one: `approval_managed.py` has the verification of an approval, `workflow_managed.py`
  what judges a transition and the repository. `create_record` went to `workflow_updates.py`, which changes records.
- `repository_path` moved from `team_policy.py` to `workflow_store.py`: `spec-digest` is core and needs it.
- New test file `test_modules_policy.py`, not in the design: `test_modules.py` had no room for it.

### Decisions
- `workflow.active_policy(root)` is the only place where the core decides: None when the manifest declares nothing,
  else the policy, loaded through `gate`. It replaced `load_active_policy` in each caller, so the order of the checks
  and their messages did not change.
- The core reads the key and then the module reads it again; if it is gone by then, the command fails.
- `_settle_hooks` and `run_lifecycle_hook` keep their lines for a work record in the core: without a policy, a command
  hook of a feature that has a record writes to it today. `commit_transition` and the journal stay in `workflow_store`.
- In the tests `ops` is one namespace over `workflow_ops` and `workflow_updates` (`workflow_support.py`).

### For phase 4
- Without `team`, a transition says `workflow_managed needs the module 'team'`; `require_configured` runs before it
  and names the setting.
- `workflow_cli.py` reaches the `team` commands through `_records()` and `_handoffs()`: exit 1 after `argparse`.
  `test_a_command_of_the_module_refuses_without_it` calls that file directly, so the guard in `bootstrap.sh` does not
  change it.
- `bootstrap.sh` refuses a manifest that is not JSON before any command; the gates refuse it on their own too.
- Lines of Python under `.agents/lib` in the core: 5,362; the limit is 5,900. `team` has 2,113.

## Phase 4 — Settings and commands of a missing module

### R<n> → test (`tests/test_modules_missing.py` unless named)
- R6 → `test_each_setting_without_its_module_fails_in_check_and_in_a_transition`,
  `test_a_setting_asks_for_its_module_only_where_the_code_that_reads_it_is_on`,
  `test_the_settings_are_every_key_the_code_of_a_module_reads`,
  `test_a_manifest_that_cannot_be_read_never_means_nothing_configured`,
  `test_a_module_with_one_file_missing_is_not_installed_and_the_file_is_named`,
  `test_the_gate_refuses_a_required_full_verification_on_its_own`; `tests/test_modules_policy.py`
  `test_every_gate_refuses_a_declared_policy_without_the_module`
- R3 (check and transition) → `test_a_malformed_selection_fails_in_check_and_in_a_transition`
- R8 → `test_every_command_is_of_the_core_or_of_exactly_one_module`,
  `test_each_command_of_a_missing_module_says_so_and_emit_says_nothing`, `test_a_core_command_is_never_refused_for_a_module`,
  `test_with_its_module_a_command_runs_as_before`, `test_no_adapter_gets_a_command_without_its_body`

### Deviations
- `on_by_default` in `modules.json`, not in the design: `context_digest` without `enabled` is on today, even `{}`. By
  the design's rule (absent or empty needs nothing) it would have stopped in silence without `insight`.
- `emit` does not use `--command`: it runs through `--report insight telemetry`, one process instead of two.
- Three tests of phases 1 and 3 expected a transition to name the Python file; with the coordinator's approval only that
  text changed: `test_a_required_full_verification_is_never_skipped_without_factory`,
  `test_every_gate_refuses_a_declared_policy_without_the_module`,
  `test_no_value_of_the_key_and_no_missing_file_falls_back_to_the_path_without_a_policy`.

### Decisions
- An object setting is on when a member is: `telemetry: {"posthog": {}}` is on, `{"posthog": null}` is off, as `telemetry.py` reads it.
- `require_configured` names the first setting it finds. `gate` keeps its own message and still refuses by itself.
- The line in `check.sh` comes first and has no section of its own. `bootstrap.sh` asks only for names the catalogue holds.
- A slash command is skipped when its module is not installed, even if its body file is there.

### For phase 5
- `require_configured` reads the manifest, not the selection: `export --modules none` of a manifest with a setting on
  gives a project whose `check.sh` fails. The template's own manifest turns none on.
- A setting left on when its module is deselected is reported after the update, not by the plan.
- `require_configured` needs `on_by_default` in the catalogue; `catalogue()` still returns the modules only.
- `bootstrap.sh` has 16,520 bytes; the export step has room there. `selection()` now fails on any manifest it cannot read.
- Lines of Python under `.agents/lib` in the core: 5,422; the limit is 5,900.

## Phase 5 — Install and update by selection

### R<n> → test (`tests/test_modules_install.py` for R4, `tests/test_modules_update.py` for R5)
- R4 → `test_an_export_holds_the_core_and_the_modules_named_only`,
  `test_without_the_option_every_module_comes_and_no_selection_is_recorded`, `test_a_refused_selection_writes_nothing`,
  `test_a_module_that_the_source_lacks_cannot_be_chosen`, `test_only_the_files_of_the_catalogue_go`,
  `test_nothing_goes_through_a_symlink`, `test_only_a_copy_that_was_just_made_is_changed`,
  `test_the_manifest_loses_only_what_needs_a_missing_module`
- R5 → `test_a_project_without_a_list_gets_the_plan_of_before` (digest given by the code of phase 4),
  `test_the_files_of_a_module_left_out_are_removed_or_conflicts`, `test_the_catalogue_of_the_release_decides`,
  `test_a_selection_the_release_cannot_read_stops_the_plan`, `test_the_plan_says_which_setting_still_needs_a_module_it_removes`,
  `test_apply_and_restore_bring_back_every_byte`, `test_a_selection_and_back_ends_with_the_same_files`,
  `test_a_module_added_to_an_export_brings_its_files_only`
- R6 (module in part) → `test_a_module_in_part_is_a_warning_and_a_failure_only_when_a_setting_needs_it`

### Deviations
- New `fleet` file `update_modules.py`, and the tests in two files: `update.py` and one test file would pass 20,000 bytes.
- `export` refuses an argument it does not know. Before, a third argument was ignored and `-x` became a folder.
- A release without the files of a module the project selects stops the plan: an export can now be a partial one, and
  its gaps would have been planned as `remove`.

### Decisions
- The copy loses the settings that are on (their whole top-level object) and the commands of `commands[]` whose body
  goes; today only `/fix`. `export` prints them. `context_digest` stays, because the template has it off.
- `optional.py --select` refuses a place with an inventory or `.git`, its own checkout, and one without a manifest.
- A folder of the catalogue never makes a module "in part": an update leaves it empty and a project may keep its own
  files there. An empty folder counts as missing. A symlink at an installed path keeps the reason `symlink in path`.
- The note on a setting needs at least one `remove` in the plan; with `--json` it is the key `notes`.

### Open
- `apply` refuses a second identical plan: selection, back, and the same selection again at one version says `already
  applied` and changes nothing. Moving `.harness/backups/<id>` away lets it pass. Apply was not to change here.
- A project exported without `factory` that adds it later gets the files, but must add `/fix` to `commands[]` itself.

### For phase 6
- `InstallTest` has `run_export(dest, '--modules', ...)`, `check` (whole `check.sh`), `tree` and `differ`.
- The core-only export passes `check.sh`, but these core texts name module files or commands (R9): `README.md`, `AGENTS.md`,
  `specs/README.md`, `docs/{workflow-contract,quality-checks,sdd,framework-map}.md`, `commands/done.md`, three adapter READMEs.
- Lines of Python under `.agents/lib` in the core: 5,511; the limit is 5,900.

## Phase 6 — The core alone and its limit

### R<n> → test (`tests/test_modules_core.py` unless named)
- R9 → `test_a_feature_goes_from_pending_to_done_with_the_core_alone`; `tests/test_modules_texts.py`
  `test_what_a_module_owns_is_named_only_under_its_condition` (it renders every CLI too),
  `test_the_scan_finds_a_name_without_its_condition`
- R10 → `test_the_core_is_within_its_limit`, `test_a_line_over_the_limit_fails_and_names_the_largest_files`,
  `test_an_installed_project_has_no_limit`

### Deviations
- New test file `test_modules_texts.py`, not in the design: one file would pass 20,000 bytes.

### Decisions
- `CONDITIONS` in that file is the closed list of wordings, by module. The condition stands before the end of the
  sentence that has the name, in the same paragraph, list item or row; the condition of another module does not count.
- `implement.md` sent changed task text to `workflow-scope-change`, which a project without a policy does not have: it
  now asks for a new approval there. `emit` in `done.md` depends on `telemetry` being declared.
- `AGENTS.md`: the `/fix` line left the diagram for a sentence with its condition (85 bytes more in all).
- The limit counts the files of the checkout, not of an export; `check.sh` reaches it through `test_modules`.

### Open (none depends on a module; not changed)
- `add-hook` adds the hook and then prints a `NameError` (its last `print`), with exit 0. `--help` prints lines 2-20 only.
- `clean` leaves an empty `.cursor/commands`, and `check.sh` warns about it from then on.

### For phase 7
- Names without a condition, by line: `README.md` 68-71 (links), `docs/framework-map.md` 37-38, `docs/quality-checks.md`
  65-121, 243 (link), 285, 301, `docs/sdd.md` 36, 169, 178, 200 (link), `docs/workflow-contract.md` 26-29, 49-96, 105,
  118-139, 155, 171, 204, links 57 and 194, `specs/README.md` 41, adapter READMEs: claude-code 47, gemini-cli 46, opencode 56.
- `docs/sdd.md` 169 needs the correction of `implement.md`. Add each file to `TEXTS` in `test_modules_texts.py` once it is right.
- Also: the header of `bootstrap.sh` (15-52) and `version` (`inventory-adopt`) name commands of modules.
- Lines of Python under `.agents/lib` in the core: 5,511; the limit is 5,900. This log has little room below 20,000 bytes.

## Phase 7 — Documentation (light)

- R1 → `test_modules.py` (catalogue owns `docs/factory.md`); R3 → `test_modules_install.py` unchanged; R9 →
  `test_what_a_module_owns_is_named_only_under_its_condition` now covers README, the adapter READMEs, `specs/README.md`
  and five docs; `test_the_scan_finds_a_name_without_its_condition` has three cases for the section rule.
- Moved to `docs/factory.md` (owned by `factory`, copied by `export`): "Full verification on this machine" and "Local merge queue".
- Rule extended: a condition in the first sentence after a heading covers the section; `fleet` got two wordings.
- Deviation: the `_generic` adapter README also changed (`# verify no drift`); links to module files became code paths.
- Export sizes now: none 680 KB and 150 files, `factory` 716 and 154, `factory`+`insight` 786 and 163, all 1,011 and 190.
- Not changed: the header of `bootstrap.sh` and `version`.

## Traceability R<n> ↔ test

By hand: the tests are named for what they do, so `trace` finds only the fixture of the end-to-end test.
Files are under `tests/`; the sections above list the rest.

| R | Tests |
|---|---|
| R1 | `test_modules.py`: `test_every_exported_file_is_core_or_of_exactly_one_module`, `test_every_catalogue_path_is_exported` |
| R2 | `test_modules.py`: `test_the_core_imports_no_module_and_no_module_imports_another` |
| R3 | `test_modules.py`: `test_no_list_means_every_module_and_a_list_is_taken_as_it_is`; `test_modules_missing.py`: `test_a_malformed_selection_fails_in_check_and_in_a_transition` |
| R4 | `test_modules_install.py`: `test_an_export_holds_the_core_and_the_modules_named_only`, `test_without_the_option_every_module_comes_and_no_selection_is_recorded`, `test_a_refused_selection_writes_nothing`, `test_only_the_files_of_the_catalogue_go` |
| R5 | `test_modules_update.py`: `test_the_files_of_a_module_left_out_are_removed_or_conflicts`, `test_a_project_without_a_list_gets_the_plan_of_before`, `test_a_module_added_to_an_export_brings_its_files_only`, `test_apply_and_restore_bring_back_every_byte` |
| R6 | `test_modules_missing.py`: `test_each_setting_without_its_module_fails_in_check_and_in_a_transition`, `test_a_module_with_one_file_missing_is_not_installed_and_the_file_is_named`; `test_modules_policy.py`: `test_every_gate_refuses_a_declared_policy_without_the_module` |
| R7 | `test_modules.py`: `test_core_commands_give_the_same_result_without_insight` |
| R8 | `test_modules_missing.py`: `test_each_command_of_a_missing_module_says_so_and_emit_says_nothing`, `test_no_adapter_gets_a_command_without_its_body` |
| R9 | `test_modules_core.py`: `test_a_feature_goes_from_pending_to_done_with_the_core_alone`; `test_modules_texts.py`: `test_what_a_module_owns_is_named_only_under_its_condition` |
| R10 | `test_modules_core.py`: `test_the_core_is_within_its_limit`, `test_a_line_over_the_limit_fails_and_names_the_largest_files` |
| R11 | `test_workflow_characterization.py`: `test_every_transition_of_a_full_feature`, `test_approval`; `test_workflow_characterization_team.py`: `test_the_gates_of_closure_in_their_order`; `test_modules_policy.py`: `test_an_approval_without_a_policy_still_binds_the_spec`, `test_an_approval_under_a_policy_still_binds_the_spec` |
