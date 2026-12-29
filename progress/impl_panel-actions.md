# Implementation log — panel-actions (FEAT-014)

Phases 1 and 2 are in `progress/impl_panel-actions-start.md`, and 3 to 5 in `progress/impl_panel-actions-update.md`.

## Phase 6 — The modules on the drawing

### R<n> → test (`tests/test_panel_put.py`, in `test_panel_update.sh`; `test_panel_{modules,drawing}.py`, in `test_panel.sh`)
- R9, the plan, each project its own list, what a setting or a check needs → `ChangeTests`; only the list and the plan that were shown, newer, busy → `GivenTests`
- R9, dragging → `CarryTests`; what is outside, SMFF itself → `PlaceTests`; without dragging → `ButtonTests`; the sheet → `SheetTests`, `ChooseTests`; undoing → `AfterTests`
- R9, R4, R5, R6 from the drawing of two projects to every byte back, with the real server → `DrawingTests`
- R20 → `LookTests` (the text of `fleet`), `test_r20_*`, the rules of `test_panel_page.py`, and the look in a browser below
- The tests came first and failed, those of the server for what was missing; most of the sheet and of the drawing only because the function did not exist,
  which says little. The return of the focus had its test after.
- Each of 73 protections was taken out in a copy: 16 were noticed by no test, and got one (after the code). A manifest that is a pipe held the drawing: seen when
  reading the code, its test hung first, and then it was mended

### In a browser
- Invented projects (one current with a CLI, one older without a list, one with two modules), copied from exports: a module dragged out, its plan completed,
  confirmed and undone, and one put by dragging in the project that lacked it, both with every byte back; the same by pressing at
  390 px. With only the keyboard, as far as the plan and another choice in it, for the three projects: not confirmed there
- 360, 390, 768, 1440 and 1920 px, Spanish and English, light and dark, less movement. Corrected there: the modules outside had no size of their own; the
  carried piece took the outline of a measure; after closing, the focus went to the bar and not to the piece

### Differences from the design
- Two actions more than in its table: `modules`, and `modules-plan`, which only completes the plan. `/plan` takes `put` and `take`, and the server makes the list
- `act-modules.js` has the change of the sheet, and `carry.js` the dragging. Phases 1 and 2 of this log went to a file of their own, for its size
- `docs/panel.md` says how to change a module: its Phase 11 completes it

### Decisions
- What no shown project has is below the drawing, in a place where a module is dropped to take it. A finger scrolls: it presses the piece and its button
- With several projects, the ones that are shown count. SMFF itself is left out; one that is newer or without a record says it in the plan, as with an update
- A change is an update too, and says how many files more it brings. A project where nothing of what was asked changes is not updated by the way
- Other modules can be chosen in the same sheet; each press asks for the plans again, and the plan of another choice cannot be confirmed

### Open
- Each choice in a project with an agent CLI needs its plan completed again.
- Another tab that asks for another list of the same project makes the first one look again

### Corrections of its independent review (`tests/test_panel_{can,lost,drawing}.py`)
- What the person loses or gains with each module, and its terminal commands, above the plans and in the confirmation → `LostTests`; without words here, its `purpose`
- `can` (`panel_modules.py`) says for the drawing and the sheet where a module is put, taken or completed by an update → `CanTests`, `TruthTests`. Those that would
  be refused are not named: a button says why. Files that somebody deleted come back by the update, not by putting the module
- What needs a module: five, of 80 characters, and how many more. With 8,000 checks `/modules` is 4.9 KB (5.1 MB before)
- Undoing says "the last change", or "the change of modules" in its confirmation, and the result says where it is → `UndoTests`
- A plan that is being completed keeps its choice by its code, in that page only; two choices at once stay a list → `ChoiceTests`
- `other`: another plan was asked for since. A drop on the piece, or within 24 px, is none. The name picks the piece, and a small one takes a press in 24 px
- In a browser with invented projects, at 390 and 1440 px, light and dark, Spanish and English. Each protection was taken out in a copy: what no test noticed got one

### For the next phases
- `begin`, `asks` and `kinds` of `act-modules.js` say what the sheet is about. In `act.js` little is left: a new action has its own file

## Phase 7 — Approve, start, verify
- [x] T13, T14. New: `panel_decide.py`, `decide.js`, `act-decide.js`, `text-decide.js`, `decide.css`, and the suite `test_panel_decide.sh`. They were too long for the files that there were
- R10, the command with `--spec-digest`, with a policy and without one → `ReadTextTests`
- R10, a text that changed after it was read, one read halfway, the answers, the name, an approval that stands → `ApproveTests`; the questions → `ReadTests`; on the page → `ApprovingTests`
- R11, who approves and with which command; a policy that cannot be read; one approved by its team → `ElsewhereTests`, `ApprovingTests`
- R12, to start: a project that refuses, a hook that fails afterwards → `StartTests`, `ApprovingTests`
- R12, to verify: with and without a result, a repetition that frees the turn, without `factory`, an older version, several → `AskTests`, `WithoutTests`, `VerifyingTests`
- What the page says when nobody knows how it ended → `TruthTests`. An approval of another text waits for a person again → `WaitsTests`
- The tests of the command and of the server came first. That of the command failed because the option did not exist and those of the server ran first with
  their code already written, so they were never seen failing whole; those of the page came after it. What proves them is taking out each protection
- 47 protections were taken out in a copy. Two were noticed by no test: a repetition offered while one runs, and "nobody attends to it" just after asking.
  Both have one now, after the code. The first had passed for noticed because a test failed also without touching anything

### In a browser
- An invented project with a spec in Spanish and three questions: read, answered, approved, started; two projects verified, to their result
- 360, 390, 1440 and 1920 px, Spanish and, at 1920, English, light and dark. Corrected there: the focus was lost on changing text; code was cut on a
  narrow screen; a verification that breaks off only said that there was no result
- Found by a test under load: the page read once how the verification was, and went on saying "in the queue"

### Differences from the design
- `/spec` has a `decision`, and `/tip` is new: the last commit of the main line, the only one that is verified from here
- `workflow-approve` checks the digest also with a team policy, and the page gives the whole command with it for a terminal
- A spec changed after its approval waits for a person again in the panel's list
- What the drawing of a text leaves out (addresses of images, characters that cannot be seen) is told before approving

### Decisions
- Read to its end means that the end was on the screen; both marks go away when either text changes, or on reloading
- An approval that stands is never replaced from here. The name is kept in `panel.json` only after an approval that passed
- The answers go in the evidence of the approval. A question without a proposal needs words
- What a command prints is not believed: approved or started is what the list of the project says after it, for that text and that name. Only
  to have asked for a verification is taken from its `[QUEUED]`
- While its sheet is open, a verification is read every two seconds until it ends

### Open
- The module grew 57,098 bytes, not the 25,000 that were the aim. After the merge below it is 538,859 of 540,000
- `docs/panel.md` has no room left
- A name is what the person writes: nobody checks who it is, as in a terminal

## After phase 7 — The merge, the size, the keyboard
- `fix/panel-modules` was merged. In `act.js` both halves stay: `kindOf` names what is undone, `meant` says what each module gives, `recall` keeps a
  choice, and `certain`, `how` and `well` of `act-decide.js` wrap those of `act-parts.js`
- The aim was 505,000 bytes; it went from 539,270 to 538,859. What was written twice is written once: a choice, a sentence with its icon, the blocks
  and buttons of the sheets, the sentences on undoing, an object of JSON. No more was found, by reading it all and by a search of repeated fragments
- Nothing is dead: every text, export, class and function is used. `/reports` is asked for only by its tests
- `act.js` is 18,382 bytes: what the page knows of the actions went to `act-known.js`. This log has phases 3 to 5 in a file of their own
- From the list to the start of a feature with the keyboard alone, at 768 px. Corrected, each with its test seen failing first: accepting a proposal
  took the focus out of the form → `test_r20_the_focus_stays_in_the_form_while_its_proposals_are_accepted`; coming back from an approval left the
  person at the end of the text → `test_r12_back_from_a_confirmation_the_way_to_start_is_what_is_seen`; the state of the panel broke in two lines
  beside Changes, and now the views go below from 760 px, not 700
- For phases 9 and 10 there is less than 2,000 bytes. A larger limit, or a module of its own for some view, is a decision of a person

## The review of phase 7 — on the branch `fix/panel-decide`
- M1, the server reads the list after the command (`recorded`) → `RecordedTests`, `SaidTests`
- M2, M3, the questions come from the pieces that the page draws, in `questions.js`, and the server reads them no more: it only asks that each
  answer that it gets says something. With none found, the form says so → `QuestionTests`, `ReadingTests`
- M4, the tasks must be those of the confirmation when its turn comes. Between that look and the writing there is an instant: if they change
  there, it is approved, and the result says it → `RecordedTests`
- M5, in `docs/panel.md` and below the name
- Characters that nobody sees, in the texts and in a name; a NUL; the number of an item; two questions with one name; a file that is empty; the
  last column of a wide table; a text that changes while it is read; the tasks from their notice; the result in the title of a verification
- `/reports` is gone: only tests asked for it, and `/data` has the same
- The module is 546,947 bytes with this and what is below, 6,947 over its limit (R20), and its two tests of the size fail. That is why it is not in
  `feat/panel-actions`: the limit is a decision of its owner

### Its second look
- The tasks changed twice before the yes, and the second time was approved unseen: a confirmation now gives the digest of its tasks (`tasks`), and
  the page compares it → `test_r10_each_change_of_the_tasks_before_the_yes_is_asked_for_again`
- That a question under another title is not shown is always said → `test_r10_that_a_question_can_be_under_another_title_is_always_said`
- A result is written before its command ends: with a result of its own, a commit is neither at work nor in the queue, in the server and on the
  page → `test_r12_what_has_its_result_is_neither_at_work_nor_in_the_queue`, `test_r12_with_its_new_result_it_is_no_longer_said_to_be_verified_now`
- 24 tests refused with "spec" on 3ff5ec0: no test and no tool did it. macOS deletes each night (`dirhelper`, 03:35, or on waking) what nobody has
  read in three days in the temporary folder, and what the shared copies had from a commit had its date, of 2025. The run began at 03:22:24, the
  computer slept from 03:22:28 to 03:38:49, and the cleaning began in that second. Now those files are as just read →
  `test_the_cleaning_of_the_system_finds_nothing_old_in_what_the_tests_share`
- `run-suites.sh` keeps the whole log of a suite that fails, and says where

## The measures in a module of their own
- `measures` has `panel_measures.py` and `.agents/measures/` (`measures.js`, `text-measures.js`, `chart.css`). `panel` is below 540,000 bytes again. The
  architecture's part of `chart.css` is `modules.css`; `chart.js` and `day.js` stay
- How a module adds a view: it has `"needs": ["panel"]` in the catalogue, `.agents/<name>/` and `panel_<name>.py`. The server gives its files at
  `/<name>/<file>`, names them in the page before `app.js`, and takes its addresses from `DATA`; with `of`, `/data` has a mark of what it gives
  (`marks`). Its script calls `plug(name, view, words)` of `play.js`. Its view goes between Agents and Architecture → `test_panel_plugged.py`
- `needs` is new in the catalogue: a list with a module and not the one that it needs is refused, in the manifest, in `export` and in `--modules`.
  In the panel, putting one brings what it needs, and taking one takes what needs it → `test_r20_a_module_brings_what_it_needs_…`
- "Full verification", which Projects used from the words of the measures, is now of the panel
- In a browser, against the version before: the same pixels in every view but Architecture, which has one module more, at 390, 768, 1440 and 1920 px, light and dark
- A project whose list has `panel` and not `measures` loses the view with an update. The plan and the result say so, in the terminal and in the page,
  with what goes and the list that keeps it; so does each module that leaves without `--modules` → `test_r20_a_module_that_leaves_with_an_update_…`
- A module that is older or damaged, or whose folder is a link, is left out: the panel starts, and the terminal says why. The catalogue names each file
  of the folder, not the folder: without one the module is not installed, and check.sh says which → `InstalledTests`, `test_r20_the_catalogue_names_…`
- Seen, and from before: a panel opened from an installation without a module draws that module with 0 KB

## Phase 11 — The documents (T21)
- R2 → `test_r2_each_action_is_in_the_page_with_its_command`: each row of `ACTIONS`, those of `orders` too, by the name of its button. R3, R14 →
  `test_r3_r14_*` (`test_panel_texts.py`). `docs/telemetry.md` → `test_r18_*`, `test_r19_*` of `test_activity_format.py`. `docs/maintenance.md` →
  `test_the_page_of_maintenance_has_every_option_of_an_update`. All failed with the documents of before; an action without its row was tried too
- It was false in `docs/panel.md`: that an agent is told nothing of an answer; that every command goes on when the panel closes (an order stops);
  that nothing is sent outside (the agent of an order talks to its provider)
- Out of `docs/panel.md`, for its 5,000 bytes: `$XDG_CONFIG_HOME`, the steps of an update, playing the history, "Without a record yet", and how to
  mend each case without agents, which the page itself says

## The end (T22 to T24)

The final trial and the reviews are in `impl_panel-actions-review.md`, and the table of requirements and tests in `impl_panel-actions-trace.md`.
