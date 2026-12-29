# Implementation log — changes (FEAT-015)

## Phase 1 — Looking without running anything

### R<n> → test
- R3 → `test_changes_shown.py`, `test_changes_hidden.py` (after the security review): `test_r3_*`; `test_changes_limit.py` (a Git that hangs); `r3_*` in `rs/changes/tests/unit/`
- R5 → `test_r5_*` in both: conflicts, `union`, attributes, a driver, a submodule, part of the history, a false file of commits, an old Git
- R12 → `test_changes_runs.py`: each program is seen to run with a usual command, and then not; `test_r12_*` of `hidden`: the closed list, the settings of the computer, the rights of the temporary folder
- R13 → `test_r13_the_git_folder_*`, `test_r12_r13_an_object_that_is_missing_*`. R6, R9 (only the tree) → `test_r6_*`, `test_r9_*`

### Decisions
- Files: `git.rs` (one command, 20 seconds, a closed list), `aside.rs`, `tree.rs`, `inner.rs` (submodules and worktrees, read without Git), `ignored.rs`.
- `Seen`: what is not in the tree as it is now is in `changed` (a secret, a submodule, only prepared, left out by a rule that the last commit does
  not have) or in `unknown`, with why. `submodules` are at their commit, `filtered` are all with a filter, `ignored` is a number (settings of the person).
  `rules`: a file of rules that is in the last commit and is another now, with what it leaves out. Say it once for each one.
- `base::process` gives nothing to read, so `/bin/sh` opens a file of the temporary folder and becomes Git. `base::git::run` is not used: it writes no index.
  The notes of the orders are not asked: what one planted is off anyway, and its change has to be seen.
- A warning of Git is an error, but that of a negative pattern: with a folder that it cannot open, `ls-files` exits 0 and leaves its files out.
- Two empty repositories: to compare no attribute counts; to merge, those of a real merge do. A driver is `exit 129`, also one called `union`.
- Git merges in the temporary folder: for a driver it writes a file where it is. A setting with a relative file is joined to the project.
- A link in the index is a submodule only if it is in the last commit too; with another thing in its place it is `unknown`.

### Deviations
- `read` takes `&Aside`; `only` has files or folders, and empty means all but the remarks. There is no `moved`: `Seen` says it. `merged` gives a `Found`: its error is why it is not known.

### For the next phases
- A new command goes whole in `git::allowed`; none that goes into a submodule (`status`, `diff`). Do not look with `git_state::git`.
- Branches are not in the empty repository: ask by the whole name of a commit. A project without commits is of the list.
- Names and texts come as they are: `show.rs` passes them by `visible`. A difference of more than 64 MB is an error.
- `show.rs` prints "its files were not looked at" beside each of `submodules`: one that was dirty counts as at its commit.
- In a copy with part of the history, None of `shared` is not certain. `merged` finds a squashed change only by its tree.

### Known, and not said to the person
- Some 40 warnings of negative patterns, or more, are an error: `base` keeps 4,000 bytes of them.
- The files of a submodule at its commit; with `core.fileMode=false`, a new right to run that is not prepared; what is inside `$Id$` with `ident`; a new pipe or socket.
- A filter can make Git note a changed file as the same: that is why `filtered` has to be printed.
- A file with a filter counts as changed after its folder was copied, or its rights changed, until the person runs `git status`.
- Git puts a new date on objects, packs and shared indexes that it uses; no byte changes.
- Not proved: Linux, the real Git LFS, a setting written between the question and the reading, a cut in the middle.

## Phase 2 — What waits, and how it is

### R<n> → test
- R1, R2 → `test_changes_list.py`: `test_r1_*`, `test_r2_*`; `test_changes_rules.py`: folders and main line. R12 → `test_r12_*` of `list` and `one`, `r12_the_lists_*` in `unit/git.rs`
- R3, R4, R5 → `test_changes_one.py`: `test_r3_*`, `test_r4_*`, `test_r5_*`; `unit/first.rs`. What the two reads of the security review found → `test_changes_said.py`, `test_changes_killed.py`, `unit/place.rs`
- R5, the rules of today asked to both languages → `test_changes_rules.py`: code, runs, folders, review, order, and the main line, which is a sixth
- R14 → `test_modules.py`, `test_modules_texts.py`, `test_changes_module.py`

### Decisions
- `list.rs`: names, folders. `line.rs`: the main line. `look.rs`: what a change has, and whether it waits. `state.rs`: checks, review, order. `place.rs`: the temporary folder.
- **The stop.** No handler of signals can be written without `unsafe` or another crate. The command works in a second process, in a group of its own, that looks every
  50 ms at whether the first is there: then `GIT.stop()`, its folder is deleted and it exits, also in a write that nobody reads. It holds for a `kill -9` of the first.
  A folder has a file that its process holds locked: the next `changes` deletes those of this user that nobody holds. It goes last: one without it is deleted only when it has nothing else and no process has its number.
- Work with other commits is in when merging it brings nothing to a main line. In conflict, the same is asked of the first 20 commits of the line that touch its files
  and are not older than it: so a squash does not come back when the line goes on. Such a work is always named ("Taken as received"), and waits if its date is before where it began.
- `Look.saved`: what the last commit has and the folder undid. A merge brings it, so the list, the change and `--diff` show it.
- A version of the server is another change only when it has something that the one of here lacks. Two things with one name are said by their whole name.
- The mark of `verify` can be written by anybody: a folder with it that is not where `verify` works is said. `origin/HEAD` too, when it is no other branch.
- A record is of the change when it is another than that of the main line. A review counts by the digest of the code that is worked out here, not by its commit.
- The closed list takes no account of capitals. Names of files count in any folder, folders with a dot too; `hooks/`, `specs/` and `progress/` only at the top.

### Deviations
- Not as the Python: two features with one name (only the name is known here: "not known"), and a branch of here called `origin/trunk` (whoever makes it would say what was received).
- A project in a folder of a larger repository is refused and said: the design wants it compared, and also has it out of scope.

### For the next phases
- `Look.after` is the tree or the commit that was shown, and `Look.before` where it left. `--with` is the `asked` of `tree::read`, which `look` gives empty.
- The second process is not in the group of the terminal: it cannot read from it. `--say` and `--save` have to read in `begin` and give it to the other, or take only a file or a pipe.
- `States.main` reads records of the main line, in its folder or in its commit: the remarks have the same place.

### Known
- `killall smff` ends both processes: a Git that is blocked stays, with no limit, and the folder too, until the next `changes`.
- Who gives a work a false date after where it began, with a text that the main line had later, has it taken as received; it is named. With several commits in common, the difference is from the one that Git gives first.
- A worktree that somebody makes where `verify` works, with its mark, is not listed.
- A terminal with `stty tostop` stops what is printed.
- Not proved: Linux, a Git before 2.36 (`worktree list -z`), a repository with thousands of branches.

## Phase 3 — What is said of it

### R<n> → test
- R6, R7 → `test_changes_remarks.py` and, from the security review, `test_changes_planted.py`: `test_r6_*`, `test_r7_*`; `r6_a_line_is_added_*` in `rs/kernel/tests/unit/safe_fs.rs`

### Decisions
- `remarks.rs` reads four places: the folder where they are written, the commit of the main line, and the folder and the commit of the change. What only the last two have is
  said to have come in the change itself, and "solved" there solves nothing.
- `kernel::safe_fs::append` (1,700 bytes) opens each folder from the one above, takes a lock on the file and adds a line. It refuses a hard link: a Git never brings one, an order can make it.
- A text of a remark is printed behind `>`, line by line, and the others between quotes. `--ask` says before them that they are no permission, approval or answer.
- `--say` reads in `begin` and gives it by a pipe. Every other command gives the second process nothing to read.
- `progress/changes/` is out of what is shown in every folder (phase 1), so whatever is there in no commit is named, in the list too.
- A line is of the file as it is shown, up to 2,000 characters. Of one that is gone or is not text, the remark is of all of the change.
- An id is of the first remark that has it, and the main line is read first: another one with the same id is counted and not shown. `said.rs` reads the lines, with the limits of `--say`.
- With no folder of the main line only its last commit is sure: a note says that the change can have written the rest. 100 remarks are shown, and the others are counted.
- What only `origin/main` or the version of the server has is counted by lines, and has to be brought. After `git branch -m` the open ones that are left are counted.
- `append` opens with `RDWR`, so a planted FIFO does not make it wait, and it is refused after: no `NONBLOCK`.
- By default the author is `user.name`; inside an order, "the agent of an order".

### For the next phases
- After `git add`, `changes main --save` has to take `progress/changes/` with `only`: `remarks::unsaved` already reads it so.
- The list does not count the remarks of each change.

### Known
- An agent outside an order writes with the name of the person, and can solve: `by` is what somebody declares.
- Whoever can write in the folder of the main line can change or delete a line: nothing proves that a remark was as it is.

## Phase 4 — Saving

### R<n> → test
- R8, R9, R10 → `test_changes_save.py` and, from the security review, `test_changes_between.py`: `test_r8_*`, `test_r9_*`, `test_r10_*`. One of a cut in `place.rs` → `test_r9_killed_*`

### Decisions
- `save.rs`: `save` holds the turn of the folder, compares the tree, makes the index again from the files, commits and settles. The looking Git makes the index; its
  objects go to the project. `git commit` is a Git apart, with the settings and hooks of the project, `GIT_EDITOR=:`, no `gc` and 300 seconds. Of the `GIT_*` of who asks, only the author and the committer stay.
- The index is made in the temporary folder and takes the name `smff-index` when it is whole: half made, it would have the tree of `HEAD`, and look like a commit that was made.
- Whatever Git says, the commit where the branch is says what happened: a hook can fail or be cut after the commit. While that is not known, `smff-index` stays.
- The next one is refused until the person ends what was cut. The turn says `save`, so an order that wants to begin says who is there.
- `--diff` gives `--save`, and not with `--file`, which shows only a part. In the main line it shows the remarks too, which no other change shows.
- `HEAD` is compared after the index is made, right before `git commit`.
- `list::real`: a folder on `Main` is that of `main`, where no branch is called `Main`. The page names what the commit runs, and the hooks that the change writes in `core.hooksPath`.
- The main line is what the last commit of the folder says (`line::settled`). Without that file in it, as when Git ignores it, the folder says it, and a note says so.
- `Place` is deleted under one lock: the two threads of a process that ends found each other's deletions, and an empty folder stayed.

### Deviations
- An order in a folder around refuses too, also one that only reads.
- In a repository without `smff/orders` there is no turn to take: the first order of all can begin during a save.

### For the next phases
- `next::how` prints what to do with what is not saved. `changes <name>` only says `--diff`.
- What came in the commit is `Look.after` when nothing is left: `integrate` gets that.

### Known
- A file of the commit that was prepared in a third version loses that one, and the flags `assume-unchanged` and `skip-worktree`: it is named before.
- A hook can change files of the folder, as in any commit. What a hook calls in another folder is not named before.
- A worktree whose branch commits another `main_line` says it, when it is asked from there.
- A kill in the moment when Git writes the real index or the branch can leave `index.lock` or `HEAD.lock`, as with any Git.
- Not proved: a hook of more than 300 seconds, a branch that another moves between the last look and the commit, a real `gpg`, Linux.

## Phase 5 — The next step

### R<n> → test
- R5, R10, R11, R13 → `test_changes_next.py`: `test_r11_*`, `test_r13_*`. They run the printed commands as they are, with the real `bootstrap.sh`, `integrate` and `check.sh`

### Decisions
- `next.rs`: `how` (to save), `steps` (all that comes after). `changes <name>` ends with it, and `--diff` too, but not with `--file`. `State` stays in words; `States::feature` gives what the next step needs.
- One step at a time: with files that nobody saved it says only how to save; with a conflict, only how to bring the main line.
- `integrate` gets the commit, `--into=<main line>` (it would hear a setting that nobody saved) and a message with the name of the branch.
- The commands of SMFF run with the code of the folder of the main line. For the records of another folder they have `ROOT_DIR=` before: the `.agents/` of a change can be what an agent wrote.
- A review counts when it is of this code. What the main line says of this code goes before what the change says.
- In the way: also a file that Git ignores in the folder of the main line, which a merge writes over without a word (`integrate` does not name it).
- A work with only records gets `--only-records`.

### Deviations
- Under a team policy the feature counts as reviewed when it is `done` in the change or in the main line: there `done` comes before the merge. The command says one role to choose, when there are several.
- The branch that is left is named by no command: `/done` deletes it.

### Known
- Between what is printed and its run the folder of the main line can change: `integrate` looks again, and the merge by hand does not.
- A team policy or a list of checks that nobody saved counts, as in the Python.
- Not proved: a branch that only the server has with a conflict, a main line that only the server has, a real project under a team policy up to `done`.

## Corrections of the review of phase 5

### R<n> → test
- R11 → `test_changes_lost.py` (what was lost), `test_changes_ways.py` (commands whose words could be taken for something else), `test_changes_team.py` (a team policy). R8, R10 → `test_changes_between.py`

### Decisions
- One rule for what is in the way (`way.rs`): the tree that the merge would leave against the commit of the folder where it runs, with what is not saved or ignored there.
- `--no-overwrite-ignore` protects a switch and a fast-forward. A merge that is neither writes over ignored files whatever it is told, so a merge by hand is given only when nothing is in the way, and a main line that diverged gets a warning and no command.
- With `git replace`, records that do not agree, or another policy in the change, no command is given, and it says why.
- Under a team policy, what was proved is of the last commit: it is reviewed and done first, and saved afterwards.
- A save holds the `index.lock` of the folder during its commit. Git takes none to go to a branch at the same commit: then the commit is in that one, and it is said, with exit 3.
- The limit of the crate is 200,000 bytes (owner, 2026-12-28).

### Known
- A program that moves the branch by itself (`git update-ref`) in the moment of the commit is still undone by ours: its files are named, and it exits 3.
- A kill during the commit leaves `index.lock` with `smff` in it. The command of the next `changes` takes it away.
- Between what is printed and its run the folder can get a file that is in the way: `integrate` ends with a fast-forward, which refuses then; the merge by hand does not look again.

## Phase 6 — Documents (light)

### R<n> → test
- R7, R11, R13, R14 → `tests/changes_texts.sh`, called by `test_changes_state.sh texts`: the 8,000 bytes, the options against the help, the words quoted against the code, the 9 commands of the page run in a new project, and `fix`, `done`, `factory.md` and `README.md` send there. The size of the crate → `tests/rust_check.py`; the page → `test_changes_module.py`

### Decisions
- The test is of Bash: no new line of Python. A label in the first column of "What each part says" has to be in `rs/changes/src`.
- `/fix` and `/done` look before the merge only if `docs/changes.md` exists. The sizes of `framework-overview.md` were measured again.

### Known
- In one folder, what is said of the remarks not saved gives no way to save them; the page gives `git add` and `git commit`.
- With a merge half done, `--diff` still gives a `--save`, which then refuses.
- A new branch with the name of an old one shows its remarks.
- After a save cut before its commit, "Its commit is not the last one here" means that no commit was made. The page says to look and save again.

## Corrections of the final security read

### R<n> → test
- R11, R13 → `test_changes_lost.py`, `test_changes_team.py`; R8 → `test_changes_between.py`; `integrate` → `test_integrate.py`. The three breaks that no test noticed have one each. The crate has 199,719 bytes

### Decisions
- In a sparse checkout Git writes over what it ignores or does not track, also with `--no-overwrite-ignore` (2.98): `clear` goes before the way back to the main line and before the command that brings that of the server, and `integrate` refuses by itself, before any check, and names the files.
- `integrate` also refuses for a new prepared file where the merge brings a folder. It refused neither before.
- A merge by hand begins with `git diff --cached --stat --exit-code`: with something prepared it says what, and Git does not begin.
- `save::half` is asked before a save, before its command is given and before a folder goes.
- Under a team policy the file of the policy has to be the same in the main line and in the change, and a refusal of the same code in either one counts.
- `since` and `after` are in `way.rs`: `next.rs` had no room.

### Known
- Commits made in a folder without a branch, and left, are only in its reflog and go with it: the page says so.
- A cut between the making of `index.lock` and its writing leaves an empty one, which can be of any Git: the next save names it, and no command takes it away.
- If a hook deletes our `index.lock` and another Git takes one, ours deletes that one.
- A merge with a conflict writes over an ignored file with the name that Git gives to one side, as `p~refs_heads_main`.
- A new branch with an old name shows the old remarks, and those of a branch that went are counted each time. With only remarks, `main --diff` says `SAVED` of a version of the same commit. NEXT says nothing of open remarks.
- Signed off at a082b86: 193 merges and 40 saves at random, nothing lost. `integrate` can refuse where nothing would be lost (the same content; `git rm --cached` on both sides), and with a broken submodule it refuses only after the checks.
- No test sees "nobody knows" taken as clear when `merge-tree` itself fails (an old Git); the code is right.

## Trials with the yes of the owner
- T14, T15: [impl_changes-trials.md](impl_changes-trials.md)
