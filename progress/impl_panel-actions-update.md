# Build log — FEAT-014 panel-actions, phases 3 to 5

Updating from the panel, its page, and changing the modules. The rest is in `progress/impl_panel-actions.md`.

## Phase 3 — Updating from the panel

### R<n> → test (`tests/test_panel_{update,shown,difference,open,framework}.py`, with `panel_updates.py`; in `test_telemetry.sh`)
- R4 → `PlanTests`; `ApplyTests` `test_r4_*`; `PrivateTests` (the releases). R5 → `test_r2_r5_r6_one_project_…`, `test_r5_a_version_…`
- R6, R7 → `ChoiceTests`, `TextTests`, `LimitTests`; R8 → all of `test_panel_open.py`; in `fleet` → `test_update_{turn,render,render_safe}.py`
- Review (2026-12-23), each finding reproduced first: R1, R4 → `AskedTests`; R6, R7, R8, R19 → `SameTests`, `ShownTests`, `StoppedTests`,
  `test_r8_a_journal_…`, `test_r8_a_record_…`, `test_r4_a_folder_for_the_cache_…`, `test_r19_a_command_that_ends_well_…`
- Found while proving it: an interruption just as a render began left it running, and two panels could spoil the release that they made at
  once → `test_r4_an_interrupt_while_…`, `test_r4_a_panel_waits_…`. 28 protections were taken out one by one: a test noticed each
- Second review: R4, a newer project is refused in the plan, when asked and with its turn; without the whole history, `unsure`; R5, R7, every note →
  `test_panel_newer.py`. 2 of its 10 tests passed before: what repairs a newer project, and the note of a file that is taken

### Differences from the design
- An action more than in its table: `plan`, which is `update-plan <project> --release= --render --json`. To look runs nothing of a project.
- `update-accept --current=<digest or absent>` and `update-restore --through=<last>`: what is no longer as it was shown exits 3.
- What is open is in `panel_open.py`, not in `panel_read.py`: it asks git for no file, so no filter of a project runs before an action.
- `update-apply --render` says in `version` whether the project's `version` accepts it. It exits 3 when the plan is no longer the reviewed one.
- `update_files.py` and `panel_lines.py` came out of `update_journal.py` and `panel_git.py`, which were at the limit of a file.

### Decisions
- `plan` leaves no line in the log, because it changes nothing. It has 2 minutes. It counts for 10, and until something else is done there.
- A plan is used only if its digest is that of the project now with what the program said; one over 200 KB is `large`, and never used.
- A release is in `<cache>/smff/releases/<commit>/release`, 0700, with a digest beside it. One panel makes it at a time, and again if altered.
- An action is checked when it is asked for and again with its turn. What cannot be known stops it as `unknown`, with the file and the way out.
- `keep` needs no digest: it changes no text. A program of the project has 8 MB of output, and one it leaves behind holds nothing.

### Open
- A program of the person that changes a release, its list and its digest together, while no panel is open, is not noticed.
- The code that applies is that of the working tree of the checkout, whatever its branch; only the files come from main. A session is known only for the CLIs whose hooks write the log; a verification with `HARNESS_VERIFY_DIR`, only by the log.
- A newer version that only took files out looks like an older one. A different file whose name is not Unicode cannot be asked by address.

### For the next phases
- `/plan?project=`: `{project, why, said, open, commit, release, plan, from, to, files: {change, new, gone, different}, clis, edited, notes, unsure}`.
  `why` and `plan` null: ask for the action `plan {release}`, and then again. `edited` is null until then. Show `shown`; send `path`.
- `/update?project=`: `{…, last: {id, through, shown, state, at, from, to, files, generated, accepted} or null, different: [{path, shown, reason,
  take, keep}]}`. `/difference?project=&file=`: `{kind: text binary large blocked, text, cut, ours, smff, take, current}`.
- `why` of a look: `checkout release origin record ahead plan`. Actions: `plan {release}`, `update {release, plan}`, `undo {update, through}`,
  `take {release, file, current}`, `keep {file}`. New `why`: `moved release order verification unfinished unknown` (409, `refused`), `changed large` (`fail`).
- `open`: `[{what, who, since, why}]`, also in each action, as it was when it began; `order verification unfinished unknown` stop. Phase 5: `_mutate`
  takes a file only from the release. Phase 8: `orders/<id>/order.json` needs `result`, `pid`, `since` from its first write.

## Phase 4 — The page of the update

### R<n> → test (`tests/test_panel_{sheet,choice,button}.py`, with `panel_sheet.py`)
- R1 → `AskedTests`, `test_r1_*` of `EndTests` and `ToldTests`; R2, R4, R8 (every word of the server has its text) → `test_panel_page.py`
- R4 → `SeveralTests`, `EndTests`; R5 → `test_r5_*`; R6 → `test_r6_*`; R7 → `test_r7_*`; R8 → `StateTests`, `ToldTests` `test_r8_*`
- R4 to R7 with the real server, from the button of two projects to every byte back → `test_panel_button.py`
- R20 → `LookTests` (contrast of the new pair, sizes), `test_r20_the_focus_…`, and the look in a browser below
- `act.js` was drafted before its tests: they were written from the requirements with it out of the tree, and failed because it was not
  there. The later ones (the wait for all the plans, the command of `record`, completing the plan of one) failed first for their own reason
- 49 protections of the page were taken out one by one. Twelve were not noticed: they have a test now, and all are
- Review (2026-12-23), each finding reproduced first → `test_panel_sure.py`: R1 → `PressTests` (a yes waits until the confirmation was drawn, still
  and without a press for a second), `NameTests`; R1, R4 → `StoppedTests`; R4 → `CheckedTests`, `ChooseTests`,
  `test_r4_a_project_whose_folder_is_gone_…`; R6 → `test_r6_only_undoing_…`; R20 → `test_r20_*`. 48 protections were taken out: a test notices each
- Second review → `test_panel_left.py`: R4 → `NewerTests`; R5, R6, R7, R20 → `NoteTests`; R1 → `LeaveTests`, `KeyTests`, `LongTests`; and
  `test_r4_only_a_project_that_is_known_to_be_behind_…`. 3 of the 20 passed before. 32 protections of the three were taken out: a test notices each

### In a browser
- Copies of two real projects (30 and 47 different files): plan, both updated from the button, every difference read, one taken and one kept in
  each, undone. Every file returned, byte and mode; `installed.json` differs only in the file that was kept, as it must
- 360, 768, 1440 and 1920 px, light and dark, Spanish and English; keyboard, focus in and back, a double press, a reload and a second tab while
  three updates ran: one request to run. Corrected there: the bar was 7 px too wide at 768; a list of 94 files seemed to end at 11; after
  completing the plan of one, the others were left out; the button of several counted before all the plans were read; and for some seconds after undoing,
  the project still said that it was up to date → `ComparedTests` in `test_panel_slow.py`: the end of an action drops what was compared before it
- With the real server: just after its plan ended, a project was left out of Update until the next answer → `test_r4_what_ended_does_not_wait_…`

### Differences from the design
- `act.js` has its pieces in `act-parts.js` and its words in `text-act.js`: a file has 20,000 bytes at most
- Before sending, the page asks for each confirmation again; if the command or what is open is another, it shows it and sends nothing
- With `why: record`, `/plan` gives also `command`. The tests of the panel are in `test_panel{,_actions,_update}.sh`; a test checks that each runs once

### Open
- The module is at 454,031 of its 460,000 bytes, a third of them words in two languages: the next phases do not fit
- What is left to do in a project is known only while the panel that did it is open, and is shown until it is undone or updated
- When `panel_run.py` is killed, its command goes on: what the page checked just then can change until all the others end
- A file that was taken comes back with undoing; one that was kept stays kept, and the page does not offer to change that choice
- After the panel is closed, what it did is no longer in Changes; each project still shows its last update

### For the next phases
- An action more: its texts `act.name.<action>` and `act.sure.<action>`, `prepare(action, projects, given)`, and its ending in `outcome`

## Phase 5 — Changing the modules

### R<n> → test (`tests/test_update_{modules,manifest,notes,modules_render}.py`; in `test_update.sh` and `test_update_render.sh`)
- R9, what comes and leaves, no list, the same list, `none` → `ListTests`; another list, or a change after the plan → `DigestTests`; needed → `NeededTests`
- R9, the text of the manifest → `TheirsTests`, `DamagedTests`; with R4 and R6 → `UndoTests`; with R5, on a real export → `test_update_modules_render.py`
- The first tests failed because the option did not exist, which says little: 28 protections were taken out, two were not noticed and have a test
  now. 40,000 invented manifests found a style with the commas at the start of the line → `test_r9_a_list_with_its_commas_…`
- Review (2026-12-23), each finding reproduced first: R5, Codex lost with `insight` → `HadTests`, `test_r5_codex_leaves_…`; R5, drift without
  `--render` → `RenderedTests`, `test_r5_without_the_render_…`; R9, a command that does not come → `ArriveTests`; R9, a kept file, a check that
  runs a module, `./` in a path → `LeaveTests`; R7, R9, what is missing → `IncompleteTests`; R9, too deep, BOM → `ManifestTests`
- 52 of its protections were taken out; ten had no test and have one now. In the 64 selections the note is there only when `check.sh` fails

### Differences from the design
- "As `export` does" but for a command that somebody changed: it stays, and is named. `export` deletes it, in a copy that nobody has edited
- The plan and the result have `notes`, out of the digest: what no action says. `update_text.py` came out of `update.py`, at the limit of a file
- `update_journal.run` takes `made`, {path: bytes}: the new manifest goes to `after/` in the folder of the update, and is copied from there

### Decisions
- The manifest is edited as text (`_inside`, `_with`, `_without`), never written again from its data. The list keeps the person's order
- Codex has one file, of `insight`. It is still had when the record has it empty, the project declares it (or declares none) and the module is not
  here. If another CLI is empty too, `clean` did it: neither is rendered, and a note names them
- A module leaves if its list had it or the plan removes files of it. One already out, and that a setting needs, does not stop another change
- Its command comes only with a module that comes, also when the list had it and the inventory no file of it. One that the person deleted stays out
- All the modules in a project without a list write none; returning the last one to a list keeps it
- `modules` or `commands` twice in the manifest, a link or no manifest at all: refused

### Open
- A command of an older version, with another description, counts as changed and stays in the manifest; a render leaves it out and says so
- `insight` returned without `--render` and its note not followed: from then on Codex looks as `clean` leaves it, and only the note names it
- Folders that a module leaves empty stay. Git hooks that `verify --install-hooks` made are not touched when `factory` leaves

### For the next phases
- `update-plan <project> --release= --modules=<a,b or none> --render --json`; `update-apply` with the same and `--plan=`. The list is the whole selection
- The plan has `modules`: `{list, come, leave, commands: {add, take, kept: [{name, reason}]}}`. Files: action `add`, reason `module X selected`; `remove` or
  `conflict`, `module X not selected`; the manifest, `replace`, `its modules and their commands`. The output of `update-apply` and `journal.json` have `modules` too
- `notes: [text]`, when there are any, in the plan and in the output of `update-apply`, `update-accept` and `update-keep`; from Python, `update.notes(root,
  release, plan)`; `update_modules.notes` has only the ones of the modules. The command to copy is after `run after this: `, at the end
- From Python: `plan_update(root, release, render, modules=[names])`. A refusal is a ValueError, exit 1; another plan, exit 3.
  To mark beforehand what cannot leave: `optional.needs(root, module, release)`; what the project has: `optional.selection(root, release)`, None for all
- `Updates.plan` computes its plan without `modules`: for a change it has to pass the list, and join `render` to that same plan before `sealed`
