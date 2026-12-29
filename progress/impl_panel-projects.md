# Implementation log — panel-projects (FEAT-018)

## Phase 1 — What a folder is

`panel_look.py`, run as `panel --look <folder> [--json]`. Tests: `tests/test_panel_look.py`. The limit of the module is 579,836 bytes: it had 523,836.

### What each function gives
- `written(text)`: (path, None) or (None, word of `WHY`), without asking the disk: the server can use it before it starts a process
- `place(text)`: the same with the disk: the real path, and `root` or `home` too. The home has a path and a word: it can be searched
- `look(text)`: the ten fields of the design. Without `is`, `why` is a word of `WHY`, which the page translates. With `is`, `why` is null or what could
  not be read, as `<file>: <reason>` in English
- `programs` and `hooks` are null when they are not known, and `[]` when there are none. Each program is `{name, value}`, already as it can be shown
- `left`: `{what: roles | examples | places, count, places: [[file, line, instruction]]}`, at most 20 places
- `command`: what to copy: `update-adopt` for `old` and `smff`, the sentence for an agent for `none`
- `of` is a path to be sent back and comes from the disk or from a `.git` that is not trusted: show it as other names of a project are shown
- `panel_list.listed()` and `same(one, other)` ask the disk only for two paths with the same last name

### Differences from the design
- A manifest that is there and cannot be read is `none` with its `why`, and without the sentence: SMFF may be installed
- A project inside a repository of another folder shows the settings of that repository: they are the ones that its git obeys
- The settings are known by their last word (`command`, `cmd`, `helper`…), in any section: all of the table, and those of newer versions of git that it
  lacks, as `hook.*.command` and `gc.recentObjectsHook`. One that only looks like them can be shown too
- In a terminal, without `--json`, a relative path counts from its folder
- "Opened from an SMFF checkout" is known by its files, `.agents/skeletons/` and no record, without running git
- The project's own manifest is `theirs` in `_left`: a test takes `manifest.get` for a setting of the module
- A password in the name or the value of a setting (`https://user:password@`) is not shown

## Phase 2 — Searching

`search(text, say)` in `panel_look.py`, run as `panel --find <folder> [--json]`. Tests: `tests/test_panel_search.py` (the other file is near its 20,000 bytes).

### What it gives
- With `--json`, a line for each thing as it is found, `{to: found | copies | closed, one}`; `{last, seen}` each second; and the whole answer in the last one
- `gathered(lines)` makes the answer from the lines that arrived, all or some: the server needs nothing else. Without the last line, `end` is `silent`
- `why` is a word of `WHY` when the folder cannot be searched, the same as in a look. `end`: null, `seconds`, `folders`, `projects` or `silent`
- `closed`: `{folder, why}`, already as it can be shown; `why` is `closed` or `text`, words of `WHY`, or the reason in English
- Before the last line a clone is among `found`: only at the end it is known which one is the project

### Decisions
- 100 projects, or 100,000 folders, with nothing left to look at is a search that ended by itself: `end` is null
- A folder on another disk is left out without a word: the design asks to name only what could not be entered
- A project whose manifest cannot be read is in `closed`, and nothing is looked for inside it
- Origins are compared without the user and the password, so two clones with different keys are copies
- The projects of the list are asked in a thread, 2 seconds at most: with one on a dead disk, its clones may not be recognised

## Phase 3 — The list

Tests: `tests/test_panel_list.py`. All that changes the list, the name of the person too, goes through `panel_list._change`, with `panel.lock` beside `panel.json`.

### What each function gives
- `panel_list.add(folders, started)`: the list. With an empty list, or none, `started` goes first if it is a project. `--add` gives it `--root`
- `panel_list.remove(folders, ask)`: the list. `ask(folder)` is called for each entry before anything changes, and can raise
- `panel_add.leave(folders)`: what `--remove` does. `Ordered`, exit 3, names the order. When it is not known, it says so on the error output
- `panel_add.apart(words, seconds)`: (what each line of JSON says, the process). It kills and does not wait: phase 4 counts those that are left behind,
  with `process.poll()`, and gives it `panel.py --look` and `--find`. With `gathered`, that is all that a search needs
- `panel_open.py <folder>`, as a program: the name of an order that runs, or `null`; nothing, and a failure, when it is not known
- `panel_files.turn(file, kind, seconds, late)`: the wait for a lock, that the log and the list share

### Differences from the design
- `panel_add.py` begins here and not in phase 4: `--remove` already needs the process apart
- The process does not call `open_in`: it says `unknown` when any part fails, so a record that cannot be read would hide an order that runs. It reads the
  same records with the function that `open_in` uses, `_running`, which gives those that run before it fails for the broken one
- `--add` in a terminal also puts first the project of the command when the list is empty, as the page will

### Decisions
- The disks are asked before the lock is taken: one that does not answer cannot hold the list for the others
- An entry that the person wrote by hand through a link with another name is not recognised as the same when adding: finding it would ask every disk. It leaves all the same

### Size
The three phases added 20,000 bytes, with `apart`, which was of phase 4. 25,000 are left for phases 4 to 6.

## Phase 4 — The server

Tests: `tests/test_panel_add.py`, in the suite `test_panel_actions`. All about `POST /look` and the two actions is in `Looks`, of `panel_add.py`: it is one
more link of the chain of parts of the server, before `Actions`.

### What the page gets
- `/look` answers 200 with what `--look --json` or `--find --json` says, and one word more for `why`: `slow` (it did not answer in 5 seconds), or the last
  words of the program when it failed. 409: `request`, `busy` (four looks or one search at a time), `stuck` (three that were left behind), `closing`, `system`
- `place`, the eleventh field of a look: the device and inode. The panel keeps them of what can be added, of the last 1,000 folders
- `/data` has `listed`: whether there is a list. Without one, the project that is shown is only the one that the panel started from, and cannot be taken out

### Differences from the design
- Three processes that are left behind answer `stuck`, and not `busy` with a reason: the page has its own words for each, and gets only a word
- The device and inode come from the process that looks: the panel itself asks the disk for nothing. When an action is confirmed, and when its turn comes, another
  process asks for them again, 5 seconds at most
- One that is already in the list answers `done` to `add`
- `Action` has two fields more: `names`, the kind of names of its `project`, and `turn`

### Decisions
- Both processes that ask are a file: the folder where the panel was opened cannot give them a `json.py`
- When the panel closes, it kills what it asked and waits for nothing

## Phase 5 — The page

Tests: `tests/test_panel_adding.py`, in the suite `test_panel_actions`: against a panel that runs, and with invented answers for what is hard to make.
`add.js` is one more step of the sheet of `act.js` (`steps.add`) and two more kinds of `others`, so confirming, the wait before a yes, the end and the
record of changes are those that were there.

- `others[...]` has `first`, said once above all, and `back`, where a no goes; `then` can be missing
- `because(why, action)`: an action can have its own words for a reason, `act.why.<why>.<action>`
- `called` of `act-known.js`: the name of a folder that is not in the list yet, or that leaves it
- What `why` says of the git goes to the confirmation, in five plain reasons (`add.git.*`); the rest, "Something could not be read". With `programs` or
  `hooks` unknown the page never says that there are none
- Pictures were looked at in every state, 390 to 1920, light and dark, both languages, and the whole way with only the keyboard. Corrected with them:
  titles that did not break a long path, a button that looked as if it could be pressed, a space marked as hidden, and rows that were only a path

### With the corrections of the review
- A worktree whose repository is no project has `command`, `panel --add`, also in the copies of a search
- `panel --add` and `--remove` print the list by `visible`
- What a folder is comes from one place, `panel_list.place`, and the process that asks for it again is `panel_list.py`

### Differences from the design
- **The module is over the limit of R25.** The number of the test was not touched, and that test fails: it is for the owner to decide
- There is no button to leave all of a search: pressing "All" again does it

## Phase 6 — Documents

`docs/panel.md`, "Choose the projects": from the page and from a terminal, what adding trusts, and the old project. Its tests are in `tests/test_panel_texts.py`:
each command of the document is run, and each name in quotes is a word of the page.

## Corrections of the second review

- `Looks` keeps a digest of each folder that was looked at (`_mark`: the folder, `place`, `programs`, `hooks`, `why`). To add it looks again, and answers
  `gone` if anything is another. After any refusal, the button of the page looks again
- A folder without SMFF first offers to search in it, and then the sentence that installs
- The orders are asked for again once the project is out of the list, without its lock; if one runs, the project goes back to its place. It is not asked again
  where it was not known. Known limit: if another program holds the list for more than 5 seconds just then, the project stays out, and the command fails
- `place` is only in `--json`
