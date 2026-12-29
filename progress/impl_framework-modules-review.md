# Implementation log — framework-modules (FEAT-011), fixes after the review

Round 1 of the independent review: CHANGES REQUESTED, no major finding. The log of the feature is
`progress/impl_framework-modules.md`. Test files are under `tests/`.

## Findings

1. **`export` ignored the `modules` list of its source** (R3, R4). `optional.py --names` now runs in every export, before
   anything is written, and refuses a malformed list, with or without `--modules`. `--select` runs in every export too:
   without `--modules` it takes the list out of the copy. A source that lacks a module cannot give the "every module" of
   R4, so a plain export of it is refused; `--modules` with the ones it has works.
   → `test_modules_install.py`: `test_the_list_of_the_source_must_be_valid_and_is_not_copied`,
   `test_a_module_that_the_source_lacks_cannot_be_exported`
2. **The message on a missing module gave advice that did not work.** With no list, or with the module in the list, it now
   says to restore the files from git or with `update-accept`. When the list leaves the module out it stays as it was.
   `gate` names the missing files too, because it asks for them.
   → `test_modules_update.py`: `test_what_is_said_of_a_missing_module_brings_it_back` follows each advice in a real project
3. **`export` stopped halfway without `team` when `scenarios.json` was still there.** That step runs only with `team`
   complete; otherwise the file stays out of the export.
   → `test_modules_install.py`: `test_the_scenarios_of_a_source_without_team_stay_there`
4. **`optional.py --select` run by hand could delete a project's own files.** It needs the mark `.harness-export`, which
   `export` writes just before that step. The step takes it away, and `export` does when the step fails.
   → `test_modules_install.py`: `test_the_last_step_run_by_hand_deletes_nothing`,
   `test_the_mark_of_an_export_never_stays`, `test_only_a_copy_that_was_just_made_is_changed`
5. **A project's own `/fix` disappeared without a word when `factory` is absent.** The renderers still skip it (R8) and
   print one line with the command and the module. `AGENTS.md` and `docs/sdd.md` depend on `.agents/lib/verify.py`; the
   existence of `fix.md` is no longer a condition the text test accepts.
   → `test_modules_missing.py`: `test_a_command_of_the_project_at_the_path_of_a_module_is_skipped_with_a_line`;
   `test_modules_texts.py`: `test_what_a_module_owns_is_named_only_under_its_condition`
6. **An installed package named `optional` won over the framework's file in the renderers.** They load it by its path, and
   `sys.path` does not change. `optional.py` imports `inventory` and `safe_fs` inside `select`, the only place that uses
   them, so that they cannot be taken from a package either.
   → `test_modules_missing.py`: `test_the_renderers_load_the_file_of_the_framework_and_hide_no_other`
7. **`brief` with digests off and a fresh digest left over: not changed.** See "Left out".
8. **`on-run-end --no-hooks` was refused.** `run_end.py` takes it again, with and without `insight`.
   → `test_modules.py`: `test_a_run_end_can_skip_the_hooks_of_the_project`

## Mutations nobody caught

Each was applied to a copy of the tree, made its test fail, and was undone.

- `record_approval` and `recover_hook` without the lock, and with the decision taken before it →
  `test_workflow_safety.py`: `test_without_a_policy_an_approval_and_a_recovery_are_decided_under_the_lock`
- `_is_on` answering "off" for a holder that is not an object →
  `test_modules_missing.py`: `test_a_setting_whose_object_is_something_else_counts_as_on`

## Decisions

- A module in part that the project's list leaves out keeps the advice to add it to the list, with the missing files.
  `update-accept` refuses them there ("is not a conflict with an incoming version"), and the next update adds them.
- The existing tests whose project has no list now expect the new message, through the constant `NOT_INSTALLED`. The
  refusals, exit codes and unchanged files they check are the same.
- `test_an_export_holds_the_core_and_the_modules_named_only` looked for `/fix` anywhere in the output, so it failed in a
  temporary folder whose name starts with `fix`. It now looks at the end of the line that lists what was taken out.

## Left out

- Finding 7. On `main`, `brief` prints the line for a fresh digest even with `context_digest.enabled: false`. Printing it
  only when digests are enabled would satisfy R7 and break the letter of R11 (with every module installed, each command
  keeps its present output). `phase-brief` and `review-brief` have the same difference. It needs a decision on the spec.

## Note

- `maxConcurrent` went from 1 to 2 in this repository's `feature_list.json` because the owner authorised FEAT-010 and
  FEAT-011 at the same time on 2026-12-21; exports still carry 1.

## Round 2 — APPROVED at d9ef44f

Independent reviewer, on a copy. The fixes were undone one at a time: 24 mutations, all caught. With every module
installed, `export`, the six renderers, `check.sh` and 14 other commands keep their exit status against 0e3ca46; the
output differs only in counts, hashes and this feature's own line.

- Minor, fixed apart with `/fix`: with a module already in the list but the update not applied yet, the message says
  "restore from git or `update-accept`", and the remedy is `update-apply`.
- Minor, older than the fixes, left: `export` checks the modules of the checkout that holds the script, not of `ROOT_DIR`.
- Finding 7 stays as an exception to R7, reported to the owner: with digests disabled and a leftover digest that still matches its
  log, the briefs print one advisory line that is missing without `insight`. R11 protects the projects already in use.
