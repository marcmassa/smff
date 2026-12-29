# Design — Find and add projects that exist

> Technical decisions to implement FEAT-018. It needs FEAT-014 whole: its table of actions, its page of confirmation, and the
> record of the orders (its phase 8). The names of files, functions and limits below were checked against the code of its
> branch when this was written.

## Summary

The page learns to ask one thing more: "what is this folder?". The answer comes from a process apart, which only reads names
and a few small files, and which the panel can abandon if the disk does not answer. What was looked at can then be named by
two new actions, which run commands that exist: `panel --add` and `panel --remove`.

**Supersedes:**
- FEAT-014 R3, only in this: a path that the panel did not list may arrive, at a new address, `POST /look`, which changes
  nothing. `/act` takes a folder that is not in the list only for the action `add`, and only one that `/look` answered.
- FEAT-014 R19: adding and taking out leave no line in the log of the project, because they do not touch it.
- FEAT-014 R20: the size of the module, by R25.
- FEAT-013 R3: `panel --find` also has limits, and says apart which are copies; `panel --remove` can refuse.

## Affected Files

| File | Action | Reason |
|---------|--------|-------|
| `.agents/lib/panel_look.py` | create | what a folder is, the search and its limits, copies, the settings that run programs; it runs in the process apart (R1, R2, R4–R9, R11, R14, R18–R20) |
| `.agents/lib/panel_add.py` | create | starts and abandons that process; what was looked at; the checks of the two actions (R3, R10, R15, R21, R22) |
| `.agents/lib/panel_list.py` | modify | the lock of the list, the same folder with another name, the project it started from; `find` and `_is_worktree` move to `panel_look.py` (R12, R17, R21, R23) |
| `.agents/lib/panel_actions.py` | modify | two rows; an action can take a folder in place of a project, and the turn of the list (R12, R15, R21) |
| `.agents/lib/panel.py` | modify | `POST /look`; `--look`, `--json`; the two new files of the page (R1, R16, R24) |
| `.agents/panel/add.js`, `text-add.js` | create | the sheet and its words |
| `.agents/panel/projects.js`, `app.js` | modify | where it starts |
| `.agents/schemas/modules.json`, `.agents/bootstrap.sh` | modify | the names of the two files of Python; the option in the line of help that is there (R25) |
| `docs/panel.md` | modify | adding on the page, and the trust that it means |
| `tests/test_panel_look.py`, `tests/test_panel_add.py`, `tests/test_panel.sh`, `tests/test_panel_list.py`, `tests/test_panel_texts.py`, `tests/test_panel_page.py` | create, modify | tests of R1–R26 |

## Looking at a folder

```
POST /look {"folder": "<text>"}  → {"folder", "shown", "is", "of", "why", "left", "programs", "hooks", "command", "can"}
POST /look {"search": "<text>"}  → {"found": [<the same>], "copies": [{"folder", "shown", "of"}], "closed", "end", "last", "seen"}
```

It goes through the same checks as `/act`, with the same functions: `_ours(acts=True)`, `_secret()` and `panel_actions.asked`.
Each request runs `panel.py --look <folder> --json` or `--find <folder> --json` as a process in its own session. `folder` is the
real path, to be sent back; `shown` is the same through `panel_files.visible`, to be drawn. `can` is `add` or null.

**A process that can be abandoned (R3, R10).** `panel_add.apart(words, seconds)` reads its lines of JSON until it ends or its
time is over: 5 seconds to look, 25 to search. A process that waits for a dead network disk may not end even with `SIGKILL`, so
the panel kills it and does not wait for it: neither `subprocess.run(timeout=)`, which waits after killing, nor `wait()`
without a limit. The same holds when the panel closes. The search writes each project as it finds it and, once a second from a
thread, the folder it is in: that is what is shown when it stops answering. One search and four looks at a time; one more is
answered `busy`. Three processes that were killed and are still there also give `busy`, with the reason. The 25 seconds fit in
the 30 that the page waits for an answer (`LONGEST` in `app.js`).

**The path.** Spaces around it and one pair of quotes go; `~` and `~/` are the home; nothing else is expanded.

| Paths that are refused (R2) | What the page says to do |
|---|---|
| empty, or not valid text | paste the whole path |
| relative | begin with `/` or `~/` |
| in the form of Windows (`C:\…`, `\\…`) | in WSL, `C:\` is `/mnt/c/` |
| it is not there | look at the name, or whether its disk is connected |
| it is a file | give the folder that holds it |
| there is no permission to read it | the permission that is missing |
| the root of the disk | choose a folder inside |
| the person's home | search in it, or choose a folder inside: it can be searched and not added |

**What a folder is.** The first row that fits counts.

| `is` | How it is known | Can be added |
|---|---|---|
| `listed` | it is one of the list | no: the page opens it |
| `worktree` | `.git` is a file that names `<project>/.git/worktrees/…` | no: `of` names its project, and offers to look at that one |
| `smff` | the manifest and `.agents/skeletons/`, without a record: SMFF itself or, rarely, an old project with the module `fleet` | yes; the page says both, and that `update-adopt` is not for SMFF itself |
| `old` | the manifest without `.harness/installed.json` | yes, and it needs `update-adopt` (R19) |
| `half` | by the rule of `_init_state` of `session_brief.py`: no roles yet, examples of roles left, or places to write (`pending.left`) | yes; `left` says which |
| `project` | a regular `.agents/agentic.json` that can be read | yes |
| `inside` | a folder above it is a project | no: `of` names it, and offers to look at that one |
| `none` | all the rest, with files or empty | no: the sentence for an agent (R18) |

A clone of a project of the list is `project` or its variants, with `of`: the person may want both, so it can be added.

**What is read:** the manifest, the record, the files that `pending.py` reads (`PROJECT.md`, `README.md`, `DESIGN.md`,
`steering/*.md`, `feature_list.json`), and of git `.git` when it is a file, `config`, `config.worktree` and the names in
`hooks/`. Each file goes first through `panel_files.read_bytes`, with 1 MB for those of git, which refuses all that R5 names.
Today `_is_worktree` opens `.git` directly: a pipe with that name holds `panel --find` for ever, which was tried.

**The old project (R19).** FEAT-014 does not update it: its plan answers `record` with the command. The confirmation shows
the same one, `bash <smff>/.agents/bootstrap.sh update-adopt <folder>`, whole when the panel was opened from an SMFF checkout and
with `<smff>` to fill in when it was not. It does not run it: it writes in the project.

**The sentence (R18)** is the one of `README.md`: "Read .agents/INSTALL.md of <smff> and install SMFF in this project."

## A folder that is not trusted

**No git command runs in it.** The options of `panel_git.GIT` are not enough: they turn off `core.fsmonitor`, `core.hooksPath`,
the pager and signatures, but `git status` with them still ran a program of `filter.*.clean`, also one that came through
`include.path`. This was tried with git 2.56. So `panel_look.py` reads the bytes of `config` and `config.worktree` by itself and
gives them, only to be split into names and values, to

```
git config --file - --no-includes --list -z      in the folder `/`, without variables GIT_*, with 2 seconds
```

which reads its standard input, looks for no repository and follows no `include`; it was tried with all the settings below and
ran none. Without git, or with a file that it cannot understand, the confirmation says that the settings could not be read.

**What is shown in the confirmation (R14)**, name and value, because it runs a program or brings settings from another file:

| Settings |
|---|
| `core.fsmonitor`, `core.hooksPath`, `core.sshCommand`, `core.pager`, `core.editor`, `core.askPass`, `core.gitProxy`, `core.alternateRefsCommand`, `sequence.editor`, `pager.*` |
| `credential.helper`, `credential.*.helper`, `gpg.program`, `gpg.*.program`, `gpg.ssh.defaultKeyCommand` |
| `filter.*` (`clean`, `smudge`, `process`), `diff.external`, `diff.*.command`, `diff.*.textconv`, `merge.*.driver`, `interactive.diffFilter` |
| `difftool.*.cmd`, `mergetool.*.cmd`, `trailer.*.command`, `trailer.*.cmd`, `uploadpack.packObjectsHook`, `remote.*.uploadpack`, `remote.*.receivepack`, `remote.*.vcs` |
| `alias.*` and `submodule.*.update` when the value begins with `!` |
| `include.path`, `includeIf.*.path` |
| the files of `.git/hooks` whose name does not end in `.sample` |

The list only informs: safety while looking does not depend on it, because nothing is obeyed. Once the project is added, the
panel itself obeys only `filter.*` (FEAT-013 R4), and an order or the person's own git can obey the rest. When `.git` is a file
that is not of a worktree, its settings are in another folder: they are not followed, and the page says so.

## Searching

It goes on as today: no link, no hidden folder, no `NOT_LOOKED_IN` (`node_modules`, `__pycache__`, `target`, `venv`), no
`~/Library`, nothing inside a project. New: no folder whose device is another than that of the start; the limits of R7; a
folder that it cannot enter goes to `closed`, which names the first 100. What it finds counts as looked at. A name that is not valid
text cannot travel to the page nor to the list: it goes to `closed`, with that reason.

**Copies (R11).** A worktree is known at once. A clone is known only when all is found, so this is decided when the search
ends: two folders, of the search or of the list, are of one repository when the `origin` of one is the path of the other, or
both have the same `origin` address, without its final `/` or `.git`. Of each group, the project is the one of the list; else
the one whose `origin` is not a folder of this machine; else the first by its path. An `origin` may hold a password: it is
compared, and never shown nor written.

**What counts in the 100:** every folder with SMFF but the worktrees. Clones count, because nobody knows yet that they are.

A folder copied by hand without an `origin` appears as a project. In a terminal, `--find` prints the projects, one a line, as
today, and on its error output the limit, the closed folders and each copy with its project.

## Adding and taking out

| Action | Command | Takes | Whose | Turn |
|---|---|---|---|---|
| `add` | `panel --root=<started from> --add=<folder>` | a folder with `can: add` | panel's | the list's |
| `remove` | `panel --remove=<folder>` | a project of the list, also one that is gone | panel's | the list's |

Both have `logged=False`. `--add=<folder>` with its `=` works today; `--root` is an option of `panel.py` that exists, and the last
one given counts. An `Action` says which kind of name goes where the others have a project (`project` or `folder`), and
whose turn it takes: that of the list is the turn of the folder that holds it, which is made if it is missing. So `confirm` and
`_run` do not ask `panel_run.place` of a project that is gone. Adding several is one action for each one, with one confirmation.

- **The same folder (R12, R15).** `panel_add` keeps, for what it looked at, the device and inode; the action refuses with
  `gone` if they are others when it is confirmed or when its turn comes. The list compares first the text; then, only for an
  entry with the same last name without regard to capital letters or to the form of accents, device and inode. It does not
  look at every folder of the list: one could be on a dead disk. Today `/x/Shop` and `/x/shop` enter as two, which was tried.
- **The first one (R17).** `add` receives the folder of `--root`. Without a list, or with an empty one, that folder goes first
  if it is a project. It can be the SMFF checkout; the person can take it out like any other.
- **The lock (R23).** `flock` on `panel.lock`, beside `panel.json`, around reading and writing; the list itself is replaced whole and
  cannot hold a lock. It waits 5 seconds and then fails, with the list as it was. On a disk without locks it goes on.
- **An order that runs (R22).** The command itself asks, so the page and the terminal are equal: `panel_open.open_in` in a
  process apart, with 5 seconds. With an `order` it exits 3 and names it, and the action answers `order`. A verification or an
  update in the middle do not stop it: they go on without the panel. If it cannot be known, because the folder is gone, broken
  or does not answer, the project leaves and the command says that it was not known.

## Decisions taken

| # | Decision | Reason |
|---|---|---|
| D1 | A path is pasted, or searched; there is no window to walk through folders | it would show the whole disk to a page |
| D2 | A search has no button to stop it | it lasts 20 seconds and changes nothing; the person can close the sheet |
| D3 | `--find` has no option for copies | it prints them apart, always |
| D4 | The first lines of `logs/HEAD` are not read to find copies | worktrees and an equal `origin` find the usual ones |
| D5 | The panel does not run `update-adopt` | FEAT-014 decided it: it gives the command |
| D6 | The commands go on accepting what the page does not offer, such as a worktree | `--add` does it today, and somebody may use it |

## Error Handling

| Condition | Response |
|-----------|-----------|
| The process of a look fails without an answer | "it could not be looked at", with the reason that it printed |
| `panel.json` cannot be read | the action fails with its reason, and the list is never written over, as today |
| The project changed between looking and adding | `gone`: "look at it again" |
| Two pages add the same folder | it is in the list once; the second is told that it was already there |
| The last project leaves the list | the page shows the one it started from, as today, and says so |

## Discarded Alternative

- **Git with safe options to look at a folder.** It ran a filter all the same, and each version of git adds settings.
- **Looking inside the process of the panel, with a thread.** A thread that waits for a dead disk cannot be ended, and they
  would add up. A process can be left behind.
- **The system's folder picker.** A browser does not give the page the path.
- **Watching the disk to find projects.** It would look all the time at folders that nobody asked about.

## Risks and Edge Cases

- **A project that is already in the list, on a network disk that dies,** holds `/data` today: `panel_list.projects` follows the
  links of every folder in the panel itself. This feature lets that project be taken out without touching it, from a terminal
  too, but does not mend that reading: it is a defect of FEAT-013, for `/fix`.
- **Between the last check and the command** a program of the same person can change the folder. It could edit the list itself.
- **`docs/panel.md` has 4,997 bytes and a test asks for less than 5,000.** This feature raises that limit to 6,000.
- **macOS asks for permission** for Documents, Desktop and Downloads: the page says it before a search in the home.
- Out of scope: creating or installing (FEAT-019), cloning from an address, moving or renaming a project, Windows without WSL.
