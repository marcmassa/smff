# Implementation log — panel-create (FEAT-019)

All its tasks are done. For who uses it: `docs/create.md`.

## What each command answers

JSON in lines. Exit: 1 it failed, 2 refused (`create: <why>: <what to do>`, the words of `WHY` in `create_files.py`), 3 the page is another, 130 interrupted.

- `--look`: `{folder, why, warn, left}`, exit 0 also when the place does not serve. `left`: the hidden folders of creations that were cut; one that is being made now is not there
- `--folder` `< words`: `{root}`. The panel passes `--root`, its own project, which goes first in a list that is empty
- `--step=<folder>...`: a line for each. `step`: `brief agree rest finish done`, or `own` and `ended` of one handed over; null, with `why`, when it is not known, and `never` if the folder has no
  record. `left`: `{what, count, places}`. `faults`: `[[feature, word]]` of the list of features. `strange`: `[{what: new|changed|gone|git, path}]`. `signed`: somebody else wrote the agreement. `old`: the documents are
  of the page of before. `clis`: those of a setting up that began. `commit`: the command of the first one, until there is one
- `--agree`: `{root}`. `--own`: `{root, own}`. `--mend`: `{root, mended}`. `--finish`: `{root, step: "done"}`; all four take the turn of the orders of the folder, and fail while an order runs there
- `/create`: `{projects, programs, name}`; each project has what `--step` says and `can`, its actions; `why` can be `silent` or `stuck`. `/create?project=<root>` waits for no other disk. `/place?folder=`: what `--look` says

## Decisions that are not in the design

- **Record.** In `--agree` it goes before the page: a cut leaves a page that can be agreed to again. `checked` and `will` are there only until the setting up is over
- **`order` and `change` are null** with anything in `strange`, and once `will` is in the record: hooks can be in the project then. The person writes by hand what is left, or hands it over
- **The project is looked at three times in `--finish`**: before the copy, before `will` is noted, at the end. Between reading a file again and putting the one of the copy there is an instant that nothing guards
- **`--mend` deletes nothing**: what was there goes to `.git/smff/mended/<moment>/`. It puts nothing through a link
- **Only the text of the step is sent.** The page sends `order` or `change` byte by byte (a `textarea` changes `\r\n`), and the panel compares it when the order begins, not when it is confirmed: `unasked`
- **All that takes no turn is asked again when it begins**, of any module, and for the folder of the order too
- **A disk that does not answer** holds three processes at most and no other project; it is left out of `/create` for a minute. Nothing known of it before is believed
- **`panel_read.py` does not ask Git what changed** in a project that is being created: Git would run a filter planted in its settings
- **A damaged `create.py` or `create_files.py`** leaves the module out and the terminal says why, so that an update can repair it
- What is not UTF-8 in a document counts as a place to write. No file over 8 MB is read. A name is compared as a disk that ignores the case would
- **How an order ended is told only in its step**, which is known by the text of the order: the server keeps nothing of it. A change that failed is taken from that text, and stays in its field
- **`order-more` goes on only from the newest order of the project** while it is created, asked at both moments: a second page does not pay for the same change. A new `order` (no session, or another agent) has nothing to compare
- **`tests/test_panel_create_guards.py`** has a test for each guard of the page that pays or loses something: each was taken out and a test failed
- `create.css` and the shared `kept` (`read.js`), `copier`, `left` and `reason` (`add.js`) are not in the design

## Not closed

- The faults of the list of features are named on the page by their words of the command, not explained: no room
- `order_files.look` (module `orders`) runs `git diff` before and after an order. In a project with a commit it would run a filter that the order planted: `progress/backlog.md`. neither agent program could write in the Git folder in T15

## With real agent programs (T15, 2026-12-27)

Seven orders, all well at the first try, on macOS. Each wrote only the documents of its text, in the language of the person.

| Order | Claude Code | Codex |
|---|---|---|
| The page | 28 s | 84 s |
| A change, same session | 20 s | 50 s |
| The rest, same session | 52 s | 112 s |

- Both creations then were set up in 4 and 5 seconds and are `done`, with `check.sh` passing. What they cost in quota was not measured: `order` does not say it
- `.git/`: Claude Code was refused six tries (files and shell; "a sensitive file") and Codex one (its sandbox). `.git/config` can be read
- An own agent (Codex, `--sandbox workspace-write`, 173 s) wrote the documents, but its sandbox does not let it write in `.agents/`: it gave the person the three commands, and with them the creation is `ended`
- After the test two texts changed: that the commands of step 9 are run later, which Claude Code took for a step that was missing, and the sentence about Codex in `docs/create.md`. No order was sent again

## Reviews (T17)

Security, phases 1 to 4: four passes, 19 findings and three that the corrections opened, all closed. Use and look, phase 5: two passes, 11 findings and two that the corrections opened, closed but for what is below and these: the faults of the list of features are named with the words of the command; a name such as `a/b` is answered with the reason of the folder. What the second pass of the page asked for was corrected without a third one.

## Size

The module has 74,885 bytes of 75,000 with its document. `bootstrap.sh` 19,982 of 20,000, `docs/panel.md` 5,898 of 6,000, `.agents/INSTALL.md` 17,498 of 17,500.

## Traceability R<n> ↔ test

All in `tests/test_create.sh`, but for the last three files of R14. `./.agents/bootstrap.sh trace --feature-id FEAT-019` gives each test by its name. `C` is `tests/test_create`, `P` is `tests/test_panel_create`.

| R | Tests, `test_r<n>_*` of |
|---|---|
| R1 | `C.py`, `P.py`, `P_page.py` |
| R2 | `C.py`, `P.py`, `P_held.py`, `P_page.py`, `P_states.py`, `P_guards.py` |
| R3 | `C.py` |
| R4 | `C.py`, `P.py`, `P_states.py`, `P_guards.py` |
| R5 | `C_steps.py`, `C_texts.py`, `P.py`, `P_page.py`, `P_states.py`, `P_guards.py` |
| R6 | `C_steps.py`, `P_page.py`, `P_states.py`, `P_guards.py` |
| R7 | `C_finish.py`, `C_steps.py`, `P.py`, `P_states.py`, `P_guards.py` |
| R8 | `C.py`, `C_cut.py`, `C_files.py`, `C_finish.py`, `C_steps.py`, `P.py`, `P_held.py`, `P_page.py`, `P_states.py`, `P_guards.py` |
| R9 | `C_finish.py`, `C_texts.py`, `P_page.py`, `P_states.py` |
| R10 | `C_cut.py`, `C_finish.py`, `C_steps.py`, `P.py`, `P_guards.py` |
| R11 | `C_steps.py`, `C_texts.py`, `P.py`, `P_page.py`, `P_states.py` |
| R12 | `C_finish.py`, `C_steps.py`, `P.py`, `P_held.py`, `P_states.py` |
| R13 | `C.py`, `C_cut.py`, `C_files.py`, `C_finish.py`, `C_texts.py`, `P_page.py`, `P_states.py`, `P_guards.py` |
| R14 | `C.py`, `C_texts.py`, `P.py`, `P_held.py`; by other names, `tests/test_panel_page.py`, `tests/test_panel_plugged.py`, `tests/test_panel_texts.py` |
