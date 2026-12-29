# Implementation log — agent-led-install (FEAT-012), phases 1 to 5

The rest is in [impl_agent-led-install.md](impl_agent-led-install.md).

## Phase 1 — Places to write

### R<n> → test (`tests/test_install.py`)
- R3 (the brief only) → `test_r3_the_brief_asks_for_every_part_and_for_who_agreed_and_when`
- R5 (skeletons and `steering/` only) → `test_r5_a_skeleton_is_headings_with_their_markers_and_nothing_of_smff`,
  `test_r5_the_files_of_steering_hold_a_marker`
- R6 → `test_r6_a_marker_has_its_file_line_and_instruction_in_every_document`,
  `test_r6_a_marker_without_an_instruction_is_still_a_place`, `test_r6_text_about_markers_is_not_a_marker`,
  `test_r6_a_steering_file_is_written_or_deleted`, the five of `HeadingTests`, the two of `FeatureListTests`,
  `test_r6_the_command_lists_what_is_left_until_there_is_nothing`,
  `test_r6_a_render_does_not_bring_back_a_steering_file_that_was_deleted`
- R7 (in part) → `test_r7_a_project_is_new_by_its_brief_or_by_its_inventory`,
  `test_r7_a_declared_steering_file_with_a_marker_fails_the_check`
- R11 (in part) → `test_r11_the_new_files_are_core`

### Deviations
- `checks/steering.sh`: a declared steering file fails with a marker too, as it did with the `TODO` line (FEAT-006 R12).
- `bootstrap-content.sh`: with a `PROJECT.md`, a render does not create the files of `steering/` again. It brought back
  a deleted one with its `TODO`, against "may be written or deleted". Without `PROJECT.md` it does as before.
- `render_export.py`: `export` leaves out `.agents/skeletons/` from this phase on, as the design says.
- `modules.json` did not change: a file no module names is core. A test asserts it for the new files.

### Decisions
- A marker under a heading counts as its text, so a section is one place. A comment, a rule or an empty code block does not.
- A heading with only empty headings under it is a place, and so is each of them.
- `pending` lists places in any project, new or not, and a file that is not there has none. Callers ask `is_new`.
- A `feature_list.json` that is not a JSON object is a `ValueError`: exit 1, never "nothing left". `is_new` raises it for an
  inventory it cannot read.
- `complete(root, **feature)` in `tests/install_support.py` fills the markers and adds one feature; shell suites run the file.

### Open
- **Decided for phase 2 (deviation from the design's "not exported themselves"):** the skeletons belong to the module `fleet` in
  `modules.json`: `export` carries them only with it. R11 asks that `update-plan` keeps working in a project with `fleet`, and
  that project exports from its own files. A source without them refuses to export and says that it needs `fleet`.
- `init --apply` with a `PROJECT.md` that was deleted (R3) is for phase 3: `pending` does not list a missing file.

### For the next phases
- Phase 2: drop the `example-feature` line of `add_feature`; `test_inventory.py` and `test_update.py` initialise nothing,
  so they did not change here.
- Core: 5,634 lines of Python; `pending.py` has 100 of the 120 this feature may add.

## Phase 2 — A new project starts clean

### R<n> → test
- R5 → `tests/test_install.py`: `test_r5_a_new_project_has_the_skeletons_and_no_document_of_smff`,
  `test_r5_the_feature_list_and_the_progress_files_hold_no_example_work`,
  `test_r5_a_source_without_the_skeletons_refuses_to_export`
- R11 (the update and the inventory) → `tests/test_update.py`: `test_r11_an_update_adds_no_brief_and_removes_nothing`,
  `test_r11_a_project_with_fleet_plans_the_update_of_another`; `tests/test_install.py`:
  `test_r11_the_list_of_places_is_core_and_the_skeletons_go_with_fleet` (before: `test_r11_the_new_files_are_core`)

### Changes in `tests/test_portable_template.sh` (FEAT-006, superseded by R5)
- R19: the payload asks for `PROJECT.md` and `.agents/LICENSE`, no longer for `LICENSE`, `SECURITY.md` and `examples/`; one new
  line checks that SMFF's own documents stay out.
- R21: the feature list has no feature and its project name is a marker. R13, R18 and R27 did not change here.

### Deviations
- `modules.json`: `.agents/skeletons/` is in `fleet`, as phase 1 decided. The folder is listed, not its three files: a file name
  such as `README.md` would become a name of the module for `test_modules_texts.py`.
- `optional.py` (`_chosen`, 2 lines): without the skeletons `export` says that it needs `fleet`, before it writes. If only
  one of them is missing, `render_export.py` names it, also before it writes.

### Decisions
- `.agents/LICENSE` comes from the one of the source when it has it, else from its `LICENSE`: only the SMFF checkout lacks it.
- `LICENSE`, `SECURITY.md` and `examples/` stay in the seed names of `inventory.py`: older projects have them.
- An update adds `.agents/LICENSE` to every project, and the skeletons to one with `fleet`. It keeps the old documents.

### Open
- An export from an installed project still carries that project's manifest, `steering/` and `hooks/on-*`, as before. It is right
  for `update-plan`, which ignores them, but it is not a clean start for another project (phase 6: `INSTALL.md` exports
  from the SMFF checkout).

### For the next phases
- Phase 4: `files` in `export_template` maps each source file to its place. Sources are checked before the destination is made.
- Phase 6: `/init` describes `fleet` without `export`, which now needs it in the source.
- Phase 7: `docs/framework-workflow.md` still draws `SECURITY.md` and `examples/` in a project, and the sizes in
  `docs/framework-overview.md` are from before. In a fresh export only the markers name SMFF outside `.agents/`, `docs/` and
  `check.sh`.
- Core: 5,636 lines of Python. `tests/test_install.py` has 18.5 KB of its 20: phase 3 may need another file.

## Phase 3 — Complete or not

### R<n> → test (`tests/test_install_complete.py`, registered as `test_install_complete`)
- R3 → `test_r3_a_brief_with_a_place_to_write_refuses_init_and_changes_no_file`, `test_r3_the_agreement_alone_refuses_init`,
  `test_r3_an_empty_section_of_the_brief_refuses_init`, `test_r3_a_brief_that_is_missing_refuses_init`,
  `test_r3_a_feature_list_nobody_can_read_refuses_init_and_changes_no_file`
- R7 → `test_r7_an_installation_with_something_left_is_not_complete_until_it_is_written`,
  `test_r7_complete_is_said_when_nothing_is_left`,
  `test_r7_a_place_that_comes_back_or_a_broken_role_does_not_hide_the_places`
- R11 (`init`, `brief`, `./check.sh`) → `test_r11_init_the_brief_and_the_check_give_their_present_results`,
  `test_r11_a_file_nobody_can_read_says_no_more_than_before`

### Deviations
- None from the requirements. The brief is asked for in a process of its own (`pending.py --new PROJECT.md`): with `.agents/lib` on
  the renderer's `sys.path`, `trace.py` would hide the standard library.

### Decisions
- The brief comes before every other refusal of `init --apply`, a bad `--clis` and an initialised manifest included, and
  `--dry-run` is refused too: R3 makes no exception.
- `pending.left` is `pending` for a new project only. An inventory nobody can read counts there as "not new": `brief` works with
  one today, and `init` and `./check.sh` already refuse it. `is_new` still raises.
- `./check.sh` asks when the state is `INITIALIZED`, also with errors in the roles, and `PARTIAL` or `FRESH` say what they said.
- "Changes no file" is tested with the bytes and modes of every file and folder, `.harness/` included.

### Compared by hand for R11
- A project exported and one initialised at `0f93cb4` (before this feature), the second also without its inventory, updated to
  phase 2 and to phase 3: `brief`, `init`, its options, `./check.sh` and `--quiet` give the same output and exit code, and the
  project's files are the same. `update-plan` too, but for its digest. Against `0f93cb4`: one more file in `python-syntax`.

### Open
- A `PROJECT.md` whose headings were deleted holds no place to write by the terms of the spec: `init --apply` accepts it. An empty
  one counts as missing (`test_r3_an_empty_brief_is_a_missing_one`).
- `init --validate` still says `/init is COMPLETE` with places left: R7 names only `init --apply`, and the terms rest on it.

### For the next phases
- Phase 5: `require_brief` is the first line of `apply_init`; the refusal for taken files goes after the plan is checked and before
  the first role file is written. `everything()` in the new test file compares a whole project.
- Phase 6: `/init` (step 5) and `INSTALL.md` must say that `ADAPTING` is a success with work left, that `COMPLETE` is not printed
  later (the end is `init --pending` and `./check.sh` at 0), and to restart the CLI then: only `COMPLETE` says it today.
- Core: 5,652 lines of Python; this feature has used 118 of its 120. Shell and `.agents/adapters/` do not count.

## Phase 4 — Existing repositories

### R<n> → test (`tests/test_install_existing.py` and `tests/test_install_halfway.py`, registered as `test_install_existing`)
- R8, it installs → `test_r8_a_repository_keeps_every_byte_and_only_gains_our_files` (the case of T9, Git's own files included),
  `test_r8_the_team_can_choose_modules_and_a_second_export_is_refused`, `test_r8_a_readme_is_kept_whatever_it_is`,
  `test_r8_a_worktree_reached_through_a_link_is_a_repository_too`, the two of a folder that is empty, the three of `IgnoreTests`
- R8, it refuses → the six of `RefusalTests`
- R8, it stops halfway or meets another export → the eight of `HalfwayTests`
- R11 → `test_r11_an_update_touches_no_file_of_the_team`

### Deviations
- The final copy is in a new file, `render_install.py`, beside `render_export.py`, which now only fills an empty folder.
- The temporary folder is the system's when nothing can be made beside the destination, as above the folder of a container: an
  export into such an empty folder worked before.
- `test_portable_template.sh` (R18 of FEAT-006, superseded) and two lines of `test_modules_install.py` asserted the old refusal,
  or a destination filled before the last step.

### Decisions (each one refuses, so it loses nothing)
- In the way too, though none of our files is there: a link where a folder goes, wherever it points; a folder that is another
  Git repository or a submodule; a name that differs only in case, on any disk, since a repository is cloned on several (a README
  is kept in any case); a folder without permission to write; a `.gitignore` that is a link, is not text or cannot be written.
- A folder in the way is listed once, without the files below it. Only the README and `.gitignore` of the root are exceptions.
- `.gitignore`: the lines go at the end, compared as Git reads them, with its line ending; what it had is never written again.
- Each file is created and never replaced, with a lock on the destination, so of two exports one refuses. Signals are noted
  and the copy undone. After `SIGKILL` or a power cut the files already copied stay, and so does the temporary folder.
- `export` says what it kept and how many lines it added. In an empty folder it says the same as before.

### Compared by hand
- Exports into a new and an empty folder, with every module, `factory` and none, before and after: same paths, bytes, modes and
  output, but for the four files of this change and their digests. The suite also passes on a disk that distinguishes case. A disk
  that fills up and 120 signals at random moments left the repository as it was, or complete.

### Open
- **For the owner, before phase 5: a render deletes files of the team.** `prune_orphans` removes the whole folder of a role of SMFF
  that the manifest does not use: after `init --apply --implementer python=...`, `.agents/subagents/implementer/NOTES.md` of the
  team is gone. The design leaves that guard as it is and R9 speaks of files written or cleaned, so it was not changed here.
- A file that Git tracks and is not on disk (a sparse checkout, one deleted and not committed) does not count as taken.

### For the next phases
- Phase 5: `state()` of `test_install_existing.py` compares a whole repository: modes, bytes and links, `.git` included.
- Phase 6: `INSTALL.md` must say how to clear each reason of the list (rename a folder in another case, a link, a submodule);
  that a team's rule, such as `/specs/` or `docs/`, can ignore files of SMFF (`git status --ignored`); that new files in
  `.agents/skills/` need `git add -f`; and that a project with `.harness/installed.json` is updated, not exported again.
- Core: 5,654 lines of Python with the merge of `main`; this phase adds none.

## Phase 5 — The settings of the team's agents

### R<n> → test (`tests/test_install_settings.py` and `tests/test_install_record.py`, registered as `test_install_settings`)
- R9 → the five of `RefusalTests`, the seven of `CleanTests` (the case of T11 is
  `test_r9_a_team_keeps_every_byte_with_and_without_a_record`) and the four of `RecordTests`
- R11 → the three of `PresentProjectTests`

### The record: `.harness/generated.json`, not versioned (`.agents/adapters/_common/render_record.py`, a new file)
- `{"format_version": 1, "clis": {"claude-code": {".claude/settings.json": "<sha256 of the bytes written>"}, "gemini-cli": {}}}`
- A CLI that is there has those generated files and no others; `{}` means that `clean` left its place to the team. One that is not
  there was never rendered with a record: the header or the exact content decides. A record with anything wrong in it, such as
  a path that leaves the project, counts as none, with a warning, and the next render writes it again.
- Any file that a renderer writes with `write_file` enters it. A digest that differs is an edited file.

### Deviations
- `check_drift` and the hygiene of `checks/adapters.sh`: `clean` no longer empties `.claude/`, so a folder with only files of the team
  made `./check.sh` fail. A CLI with `{}` is not checked; in a new project, neither is one that no render wrote there (a clone).
- `test_plugin_adapters.sh` and `test_m1_bootstrap.py` did not change: their files already came from a render.
  `test_capability_matrix.py` counted `.harness/` as an output of the adapters; now it also asks the record for the declared ones.

### Decisions
- Without a record an edit cannot be seen, and the design deletes by the header. A file with the header that is not what the
  render writes now goes to `.harness/cleaned/` instead, and `clean` says it: nothing is lost.
- The header is SMFF's whole line at the start of the file, not the word. One that names the source of another file is a copy that
  somebody made: it stays.
- An edited generated file is written again by a render, as the design says; `clean` leaves it, names it and takes it out of the
  record, so in a new project a later render refuses it. An empty one, cut short by a killed render, is deleted.
- In the way too: a link in the path, wherever it points, a file where a folder goes and the reverse. `clean` follows no link.
- The record is written before the files and corrected after them, under a lock on the project's folder.

### Compared by hand for R11
- A project that is not new, with the code before and after, in eleven states and 126 commands (each render, `--all`, `--check`, `clean`,
  `./check.sh`, `init`, `brief`, `detect`): same output, exit code and files, but for what `clean` keeps and names, the empty folders
  of Cursor that it now removes, the order of Cursor's lines and one more file in `python-syntax`.

### Open
- **For the owner: `prune_generated` still deletes a file of the team.** Each render deletes from `.claude/agents/`, `.claude/commands/`,
  `.gemini/commands/` and `.cursor/commands/` any file with the word AUTOGENERATED in its first 600 characters. The design leaves this guard as
  it is, "by the header", but it looks for the word. `HEADER` of `render_record.py` is the exact line.
- `add-agent` saves the manifest before its render, which can refuse in a new project.

### For the next phases
- Phase 6: the refusal says to move each file, for example to `docs/previous/`. Phase 7: `docs/framework-customization.md` and
  `docs/maintenance.md` can say that `clean` keeps what somebody changed.
- With `feat/panel`: its lines in `clean_adapters` go; `.codex/hooks.json` needs no list (tried in a merged copy).
