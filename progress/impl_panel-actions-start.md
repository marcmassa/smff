# Implementation log — panel-actions (FEAT-014), phases 1 and 2

The rest is in `progress/impl_panel-actions.md`.

## Phase 1 — Updates that lose nothing

### R<n> → test (`tests/test_update_{safe,journal,turn,removal,render,render_safe}.py`; in `test_update.sh`)
- R4 → `FailureTests`, `test_r4_two_updates_at_once_are_refused`, `test_r4_a_folder_that_was_cut_…`, `PlanTests`
- R5 → `ApplyTests` `test_r5_*`, `test_r5_a_project_that_never_rendered_gets_no_adapter`
- R6 → `KilledTests`, `UndoTests` `test_r6_*`; with the render, `ApplyTests` and `FailureTests` `test_r6_*`
- R7 → `test_r7_accepting_that_fails_changes_nothing`, `test_r7_a_file_that_is_only_the_projects_can_be_kept_for_good`,
  `test_r6_undoing_by_its_name_takes_what_was_accepted_after_and_leaves_what_was_kept`
- Two reviews (2026-12-23), each finding seen failing before → `test_update_{removal,turn,journal,render_safe}.py`, `StoppedTests`,
  `RecheckTests`, `test_r4_a_missing_hook_example_is_created_whole`, `test_panel_framework.py` (a damaged journal)
- Second review: R6, undoing after a render by hand says it, with its command → `UndoneTests` of `test_update_modules_render.py`

### Deviations
- Two files, `update_journal.py` (apply, undo) and `update_render.py` (`--render`), both in `fleet`; the core gains 0 lines.
- The generated files are copied just before the render of each CLI, and the journal is written again before each one starts.
- `--render` enters the digest (CLIs and edited files). `update-keep` also takes a file at a path where the release has a new one (R7).
- The code of T1 was written before its tests; 19 of the 23 of `test_update_safe.py` fail on the code of before.

### Decisions
- The record of FEAT-012 says which files a render wrote; another text is an edit unless the record has its digest.
- What each render would change is what the project's own `<cli> --check` says; a renderer that cannot say it, or that writes through
  a link, is refused in the plan. What the plan names as edited is always copied.
- What somebody edits while an update runs stays, and the failure names it. `--overwrite-edits` leaves a copy in `edited/`.
- One update at a time in a project: a lock on `.harness`, which a render that outlives its update keeps. A removal goes the same way.
- Without `--id`, undoing returns the inventory of then: later `update-keep` choices go. With `--id` they stay.
- A journal without `order`, of the version before, takes its place by its date.

### Open
- An edit of a generated file while its CLI renders, between the copy and the write of that file, is lost, as in any render.
- What a renderer changed by the project writes without naming it in its `--check` is neither copied nor undone.
- Undoing an update made without `--render`, after one by hand, leaves the files that only that render created, and its record.
- After a render that is killed, what it created is named as perhaps edited, and undoing asks for `--overwrite-edits`.
- On Python 3.9 no render works, here or before: `render_record.py` slices `parents`. The update itself works.

### For the next phases
- Phase 3: `update-plan --json --render` gives `render: {clis, edited: {path: state}}`; `update-apply --render` adds
  `rendered: {clis, changed, replaced}`; `update-restore` gives `accepted` when it undid any. The id is `applied`.
- Phase 5: an action of `run()` copies from the release; the manifest with `--modules` needs another source.

## Phase 2 — Confirm and run

### R<n> → test (`tests/test_panel_{actions,acting,run}.py`, with `panel_act.py`; in `test_telemetry.sh`)
- R1 → `CodeTests`, `AsItWasTests`; `TurnTests` `test_r1_*`; `test_r1_the_limit_is_of_each_row_and_is_shown`
- R2 → `TableTests`; `EndTests` `test_r2_*`; `test_r1_r2_what_would_not_be_seen_is_shown_and_the_command_is_the_same_in_a_terminal`
- R3 → `RequestTests`, `NameTests`, `ClosingTests`; `test_r3_*` of `TurnTests`, `KnownTests` and `AsItWasTests`
- R4 (in turn, several at once, limits) → `LimitTests`, `TogetherTests`, `test_r4_the_actions_of_several_projects_run_one_after_another`
- R19 → `EndTests` `test_r19_*`, `LogTests`; the event → `test_panel_now.py`, `test_activity_format.py`, `test_activity_file.py` (links)
- Review (2026-12-23): each finding reproduced first; each protection was taken out and a test noticed

### Deviations
- `ACTIONS` is empty until later phases; `confirm` and `run` are methods of `Actions`, one for each panel.
- `run` answers at once, and takes a list of codes; a used code gives how its action is, and never runs again.
- `panel_run.py`, one process for each command, holds the turn, applies the limits and writes the line: a panel that is killed changes
  none of it. The command has the handle of the turn too, so if that process is killed the command goes on whole and keeps it.
- `Projects` is in `panel_projects.py`. `GIT_LOCATION` went from `verify.py` to `git_state.py` (core: +2 lines).

### Decisions
- An action takes its place in the line, then checks that its project is listed and is the same folder, and then takes the turn.
- A row has 15 minutes unless it says another limit. Then its group gets SIGINT, 120 s to restore, and SIGKILL.
- The output is a file cut to its last 200 KB when it passes 8 MB. A pipe would break the command if its reader were killed.
- The file of a turn has what runs and when each thing ended (by digest, 10 minutes): one confirmed before the same thing ended is `done`.
- The turn is freed by unlocking it, which counts also for what the command left behind; the line of the log is written after.

### Open
- If `panel_run.py` itself is killed, that command has no limit of time nor disk and no line, and its result is `lost`.
- The disk can pass 8 MB by what is printed in 50 ms. A process that leaves the group of its command escapes the limit.
- Between the check of the folder and the start there is an instant. A value of `--name=value` is seen by `ps`.
- A panel whose copy has no `insight` writes no line; nor does a project without `insight` whose log another program writes.

### For the next phases
- `POST /act` `{action, project, ...}` → `{code, action, project, command, text, minutes}`; `{"codes": [...]}` (1 to 100) → `{"actions": [...]}`.
- `/data` has `actions`: `{id, action, project, feature, state, why, since, seconds, pid}`; `/action?id=<code>` adds `command` and `output`.
- `state`: `waiting running pass fail limit lost refused`; `why`: `gone busy done turn system closing`. 409: `request action name value code
  gone closing system`. `Action(needs, command, whose, minutes)`; a new kind of name goes in `Projects.listed`.
- Phase 8: an order takes neither the turn nor the line, and `HARNESS_AGENT` leaves the environment of its CLI.
