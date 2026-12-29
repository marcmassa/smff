# Implementation log — panel-projects (FEAT-018), corrections of the review of phases 1 to 3

Each finding was reproduced by a test that failed before its correction: `tests/test_panel_traps.py`. Each correction was taken out once and a test noticed.

- 1 (R14) `programs` and `hooks` are null, with `why`, with `.git/commondir`, with a `.git/` that is not a repository, and for a bare repository in the folder
  or above. `_repository` looks at `HEAD`, `objects/` and `refs/`, as git does, and also at what `HEAD` says: with another text git goes up too
- 2 (R7, R10) The comments of `pending.py` are looked for only up to the last `-->`. Its pattern of headings was not linear either (spaces inside a title); the
  new one gives the same in 30,000 texts made by chance. `last` is told before each project is looked at
- 3 At most 2 MB of what git says of a file; at most 100 settings and 100 hooks, 500 characters of each name and value. `why` says how many more there are
- 4 (R9) An entry that fails is closed alone. In a folder that can be listed and not entered, what is closed is each folder inside it
- 5 (R11) Every worktree is a copy, also of a bare repository and of a submodule: `of` is then that repository, which is no project
- 6 (R21) Every entry of the project leaves. What each entry is, is asked by a process apart, 2 seconds at most, before the lock: a dead disk holds nobody.
  Until then only entries with the same words are known. `panel_list.py <folder>...` as a program is that process
- 7 A word with an address loses all up to its last `@`. To compare origins, only the user and the password go
- 8 The names go to a terminal by `visible`, also in the errors of the list
- 9 (R22) The order that runs is looked for with `panel_git.repository`, which does not read the branches
- 10 `mergetool.*.path`, `difftool.*.path`, `protocol.allow`, `protocol.*.allow`, `url.ext::*` and any value that begins with `ext::`
- 11 The path as it was written goes first, with the spaces at its end, when it is there
- `apart` has a test with a process that does not die

Left: `panel --add` and `--remove` print the list as it is kept, in `panel.py`, which these corrections do not touch.

## Second review, of the corrections and of phases 4 to 6

By the same independent reviewer, at e1a5e2e: the eleven are closed, nothing major, six minor findings, all corrected in df9bd67 and written in `impl_panel-projects.md`.

## The final trial (T12)

With the page, a real home and a configuration folder of the test. The list of the person and the state of git of four real projects were the same before and after.

- One project added by its path; two chosen among those of a search in the home, added with one confirmation; one taken out. The panel then showed them
- The search in the home: 2.7 s until its results, 35,799 folders looked at, 39 projects, 8 copies, 6 folders closed. 28 of the 39 were copies made for a review: see `backlog.md`
- An old project: the page gives its `update-adopt`, to copy. It was not run
- Light, dark, the four widths, both languages and only the keyboard: with invented projects, in phase 5 and in the second review
- Linux, in containers (Debian 12, Python 3.13 and 3.11, git 2.39, Node 22): look, search, list, add, traps, server, open and the page's own tests pass. One test needed a newer git and no
  longer does. With Node 18 the tests of the page fail, because it has no `navigator`: they need Node 21
- Not tried: a disk that is really dead, WSL, Safari, Firefox, a screen reader
