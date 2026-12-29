# FEAT-024 rust-gates — phases 1 to 8

The other phases, the decisions of the owner and the sessions are in `impl_rust-gates.md`.

## Phase 2 — Not seen is not absent, and who judges

- **Tests.** R3 → `test_rs_unseen.py` `Environments` (each of the three ways against its Python). R4 → `rs/kernel/tests/unit/{look,git_run}.rs`, `rs/base/tests/unit/{files,process}.rs`, `Environments.test_r4_*`, `Unknown`, and what the suites `test_rs_{modules,events,inventory,records,kernel}` now expect as an error. R5 → `test_rs_judge.py` (programs, updates cut in each call that writes, kinds, candidates and the empty store, worktrees), `test_rs_unseen.py` `Clippy`, `process::r5_ended_*`. `test_rs_worktrees.py`. `tests/test_rs_judge.sh` runs the three files.
- **The lines that answered "no" without knowing** (42 were asked for; searched again, sites of one function together):

| Where | What | Now |
|---|---|---|
| base `files` | `mark`, `is_file`, `is_folder`, `is_link`, `is_there` | changed: `Found<..>` |
| base `files` | `real` and `resolve` not complete; `blocked` | stay: names are compared, and unknown is blocked |
| base `process` | a killed command, in `execute` | changed: an error |
| base `process`, `git`, `order_guard` | a `kill` that fails; `!is_dir`; `same`, and a note that is missing | stay: the child is collected after; an error already; the drivers stay off |
| `git_state`, `git_run` | a killed Git, `is_ancestor`, `runs`, `common_folder`, `path_history`, `historical_versions` (2), `in_verification_tree`, `process_start`, `verification_place` without a home | changed |
| `git_state`, `candidate` | the history of a clone with `--depth`: `is_ancestor` said no, `path_history`, `historical_versions` and `paths_in_history` gave a part | changed: an error that says `git fetch --unshallow` |
| `candidate` | `status` with a folder that Git cannot open, `paths_in_history` | changed |
| `inventory` | what is no regular file, `payload` (4) | changed |
| `judge` | a `.gitignore` that cannot be read: SMFF seems not ignored | stays: it gives `Commit`, the safe side |
| `optional` | a loop or a file in the way; the list of a folder | changed |
| `optional`, `spec_paths` | the manifest in a message; a name with NUL | stay: an error already; no such file can exist |
| `impl_log`, `approval`, `python` | `read`, `json`, `active`; the document; `read_text` of a file that changes | changed |
| `pending` | the list of `steering` (2) | changed |
| `pending` | `left` with an invalid inventory | stays: no `Judge` is given there |
| `safe_fs` | a link that cannot be read; `read` over its limit, or of a file that changes | changed |
| `spec_paths` | `load_features` (2), `in_tree` | changed |
| `events` | `emit` and `tell` (3) lose the error of a listener | stay: a listener changes no result |
| log `activity`, `agent_events` | the mark of a verification tree, `folder` without Git, a hook that cannot be read (3) | stay: the answers of `on-agent`; a line too many harms nobody |

- **Deviations.** `git_run.rs` is new (limit of a file); `git_state` gives its names. A file in the place of a folder (`ENOTDIR`) and a loop are errors, and Python says "not there". `base::git::run*` is forbidden in the units too.
- **Decisions.** `Judge::for_worktree` gives the evidence of `root` to a worktree that Git lists; the project can be a folder of its repository. `of_candidate` is forbidden by clippy in each unit but `factory`. In the checkout of SMFF, `of` goes by the last build, not by the tree as it is edited. A journal without a state that an update writes is refused as a cut one.
- **`on-agent`.** Its answers change only if a file of the module that listens is a loop or has a file in its way (nothing is told, so insight loses its line: also when that file is of `orders`; before, a line), or if the manifest changes in three reads in a row.
- **Open.** A `ps` that says an impossible day is not refused. `merge_base` in a clone with `--depth` can give an older base. **FEAT-025:** in the checkout of SMFF `of` goes by `.agents/program/source`, so after an edit in `rs/` the last build still judges. The entry of FEAT-025 must refuse when the digest of the sources and `.agents/program/source` differ.
- **For the next phases.** The judge comes first, before any read of a record; ask `of` again before a result is written, for an update can have begun meanwhile. Lists of files: `git_state::git_list`; the rest `git_as` with the `Env` of its Python; `check_inputs` gives 60 s. `integrate.py` mixes the errors with the output: join `errors` and `out`.
- **What clippy leaves to the units.** A file: `look::read` with a limit, or `safe_fs::read` for a record. A look: `look::seen` and `look::entry`. A folder: `safe_fs::list`. Clippy refuses `exists`, `is_*`, `metadata`, `symlink_metadata`, `read_dir`, `File::open`, `fs::read*` and `base::git::run*`. One that needs them (a walk from the root, a handle to lock) writes `#[expect(clippy::disallowed_methods, reason = "...")]` on its function and gives each error; `checks::limits::private_folder` is the first. `OpenOptions` is free, for the locks: with `NONBLOCK` if it reads.
- **Known limits.** From a linked worktree to the main one of a submodule, or of one with a separate Git folder, no Judge is given: `integrate.py` does not find that tree today either. A root typed in another case is refused, as Python does: phases 20 to 22 have to know it.

## Phase 3 — The check of Rust in two

### R10 → test
- What stays makes no fault pass → `test_rust_kept.py`, `Kept.test_r10_*` (17). Each fault of FEAT-021, from nothing and after a
  good run with old dates → `test_rust.py`, `Rules.test_r8_*`, `test_r9_*`, `test_r8_r10_missing_tools_after_a_good_run`
- Each suite registered once → `Installation.test_r8_suite_and_ci`. The times are measured by hand, not by a test.

### Decisions
- `test_rust_code.sh [--fresh]` is `rust_check.py`; `test_rust_kept.sh`, the folder, is a third suite: with
  it, `test_rust` had no room in its 60 seconds.
- The folder: `$TMPDIR/smff-rust-<uid>/<1 to 3>`, 0700. Not in the cache of the home: Cargo reads `.cargo/config.toml` of each folder
  above, and that of the person would be one. One for each run at the same time, not for each checkout: a checkout takes the one it had,
  or the oldest that is free, or a new one. With the three in use it waits, and says so.
- 240 MB each. From nothing if it passes 1 GB, if the compiler, `Cargo.toml`, `Cargo.lock` or another setting of the top changes, if the
  clock went back, or if a run was killed. The target has its own sums and dates, taken before any test runs.
- Without incremental compilation: 11 seconds and not 15 for a change in `kernel`, and about half the disk.
- Cargo does not see a `clippy.toml` that comes to be. A crate with any change is built whole, and one at the top begins from nothing.
- The program is built before the tests run, and not after: nothing is compiled after what a test did.
- Without `TMPDIR` it is in `/tmp`. It is refused if it is of another, open or a link, or if others can change the folder above and that
  has no sticky bit.
- The copy keeps the exact name of each file: a disk that ignores case finds one that was renamed only in case.
- The children hold the lock too, so a compiler that outlives its check keeps the folder.

### Deviations
- `cargo` may take 180 seconds for one command, not 60: from nothing, with five units, `clippy` alone may pass it on a busy computer.
- In the small copy of the faults, the tests of `base/process.rs` are taken out: they wait for a second. `test_rust_code` runs them.
- After a good run each fault is tried with old dates only, not also with those of now.

### For the next phases
- A new kind of output that Cargo copies in each run would make each run begin from nothing, and it says so: see `contents`.
- `only_base` is now in `tests/rust_support.py`, for phase 23.

## Phase 4 — The projects, and what is not seen
- 78 projects; 23 protections taken out one at a time, and each one changes an answer (`test_twins.protections`). `unseen.py` tries every file with four faults, and an exception names its file, its fault and its reason.
- A list in Rust may not copy what Python does with a manifest that is a pipe (`tests/twins/README.md`).

## Phase 5 — One check
- R2, R3, R4, R6, R8 → `test_rs_checks_run{,.review}.sh` and checks unit tests. Phase 8 can pass a cache and `digest: None` to `prepare` for a per-check listing. `project_files` needs the entire list.
- A matched unreadable input, pipe, non-UTF-8 name or change during a read fails that check. A cut or killed Git or broken repository cannot authorize a shorter list. Python can miss inputs or reuse an unreadable marker. A failed selector diff or untracked list gives whole coverage and no base.
- File marks can miss mapped writes. Each check hashes independently, even on a hit. Workers verify again at launch and after success. Checks that change inputs or the selector base keep their exit status. Rust reports the change and withholds the stale pass.
- R8 evicts the pass and base before execution, even when fresh, so aborts cannot restore failures. A bad entry costs only that entry. A replaced, oversized or malformed cache grants no hit. If `.harness` or the cache is a symlink, Rust keeps nothing to avoid redirected writes. Python keeps the pass. Write errors warn of stale results. An invalid Judge stops the run.
- Invalid timeouts fail before launch. Failure logs refuse final symlinks to protect targets. Git varies filter counts, so the twin checks invocation. With `ps` denied, a one-second timeout races the first poll in `turns`. The leftover twin allows two seconds.

## Phase 6

- After an ordinary exit without a plan, Rust stops verified survivors such as a server started with `server &`, so they cannot hold ports or consume the next check's resources. Python leaves them running.
- Python discards stderr from `ps`. Rust warns once and keeps only the time limit if a complete list comes with stderr. A cut list still fails.
- Python can reuse existing locks in an unwritable directory. Rust must create a private FIFO there for the worker and refuses the run, naming the directory.
- A forged Mach-O header can pass the format check on macOS and let `execvp` try the shell. Python reports an exec format error.
- An executable script without `#!` that cannot be read can give 126 through the shell in Rust. Python reports 2.
- For an empty entry in `PATH`, a script can see `./task` as `$0` in Rust and `task` in Python.

## Phase 7 — Stacks

- R2, R4, R7, R8 → `test_rs_checks_stacks{,.review}.sh` (twins, unseen, both languages, supervisor and limits).
- All projects of one user share stacks.json. To protect recorded commands, Rust checks owner, mode, links, identity, changes and an 8 MB limit. Sweep warns and skips an untrusted file. Registration and release fail. Bad text warns on reset so users can diagnose lost records.
- Sweep warns and skips malformed entries. If it cannot inspect a project, it keeps that entry for retry and cleans up the others. Release matches the full entry to protect another run with the same name.
- Rust rejects NUL arguments and timeouts beyond u64 seconds on use, before starting a service whose commands or deadline it cannot represent.
- Interrupted runs keep failed stops for retry. Children can survive TERM, so Rust also sends KILL to the group while its leader is unreaped. If the lock folder becomes unusable before normal close, down uses a separate group because the session worker needs that folder.
- Direct runner callers get diagnostic tails and compacted large up output to bound retained logs. Checks receive all assignments.

## Phase 8 — Checks: the run of a project

- T15/T16. R2/R3 → test_rs_checks_quality twins and 320 declarations (seed 24081516). R4 → unseen and read races. R6/R8 → Judge, overlap, stacks, stops and quality.mutations. The planner uses a stand-in until pace.
- Without a plan, `--full` reuses a kept pass for unchanged commands and inputs, as Python does. Rust lists per check, evicts before execution even on delivery and publishes each result separately so interrupted or concurrent runs keep other passes. The root lock covers cache operations only.
- R4 refuses redirected harness declarations, cut, changing, nonregular or oversized inputs (8 MB) to avoid missing checks. Tool configs follow links and skip directories. Go and TS discovery need no tree walk. Other modes refuse unreadable directories unless Git confirms an exclusion, then name it in a note.
- Projects with .py files need a complete python3 reply in 60 s. Isolation prevents project imports, -W preserves warning filters and a stderr tail bounds diagnostics. Rust names parser overflows. Malformed declarations or flags can have different diagnostics. A closed stdout leaves checks running and costs exit 1 if no line got through.
