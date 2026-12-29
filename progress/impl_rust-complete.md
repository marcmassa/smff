# Implementation log — rust-complete (FEAT-023)

## Phase 1 — The frame

### R<n> → test
- R1 → `test_ported.py`: `test_r1_r2_the_ledger_is_what_each_export_has` (12 real exports), `Rules.test_r1_*`, `Crates.test_r1_*`
- R2 → `test_ported.py`: `test_r2_what_was_ported_is_not_changed_alone`; limits of each crate: `rust_check.py`, by `test_rust.sh`
- R3 → `test_rs_kernel.py`: both languages asked, and a difference is seen. `rs/smff/tests/serve.rs`: what nobody serves is refused

### Decisions
- Has Python: `.py`, its first line, or a call outside a comment; not Markdown. Of a shell file only its calls and its Python count.
- Ledger: 150 files, 26,313 lines. `CEILING` has 50 more, for phase 9; with over 60 to spare it fails, so a switch lowers it.
- The crate `-` is what Q2 retires. `panel_files`, `_list` and `_look` are of `look`, as the third knot of the map says.
- A limit is 2.2 times the Python, and the shell, of the ledger; `changes` has the 150,000 of its spec.
- What each unit needs is declared already, so `Cargo.lock` stays; Cargo 1.100 warns of what is not used, and that warning is off.
- `smff` asks each unit, `serve(command, args)`. A new command does not touch it. `--root` comes in the arguments, as today.
- The Python knows its checkout by `__file__`; here `root` and `framework` are arguments. `report` and `gate` bring no code: they ask.
- Filled already, for two phases need them: `python.rs`, `safe_fs::Name`, `git_state::{git, moment, is_object_id, require_repository,
  is_ancestor}`, and the table of events. `base::git` refuses most of what the records ask.

### Deviations
- `emit` also takes `properties`: `next-phase`, `workflow-transition` and `emit` give them. `log` can be None.
- `workflow_store::locked` is that of the design; `safe_fs::locked` has the name and the wait, which `proof_runs` changes.
- Changed outside *Owns*: `rust_check.py` (limits), `test_rust.py` (its fault of size), `test_rs_base.sh` (it copied two crates).

### For the next phases
- Of phases 3 to 6 are also `rs/kernel/tests/unit/<file>.rs` and one file of `rs/kernel/tests/probe/`: `files` 3, `modules` 4,
  `installed` 5, `told` 6. Take away the `allow(unused_variables)` of each file that you fill. A new `pub fn` needs its question.
- `tests/rs_probe.py` builds the probe and has `same`, `shadow`, `run`, and `start` for locks. Each suite has its `.sh` already.
- 6: `emit` asks `optional::installed`, of phase 4. Until it is there, test the inside of it with a function in its place.
- 5: `OBJECT_ID.match` of `require_commit` takes a name with an end of line after it; `is_object_id` does not.
- `python::loads` has the words of Python 3.13; before it, a comma at the end is said in another way.
- `tasks.md`, this log and `rs/ported.txt` are of all: the coordinator writes them.
- `test_rust.sh` took 47 seconds with a load of 10; its limit is 60.

## Phase 3 — Kernel: files and records (Codex)
- R3 → `test_rs_records.py`: bytes, rights, odd paths, links put there later, JSON that is cut, digests, tasks, locks between both languages with the holder killed, writes that are cut; and 57 tests of today with 4,825 calls asked to both, no difference.
- The lock is given back before it is closed: a process that starts at that moment could keep it.
- Differences: the words for a path with a NUL are those of Python 3.13; `Name` refuses `.` where the Python does nothing.
- A write that is cut can leave a hidden `.tmp`, as today; nobody reads it as state. The suite takes two minutes, and the panel tests in it open a local port.

## Phase 6 — Kernel: events and Git (Codex)
- R2, R3 → `test_r2_r3_every_event_field_and_choice_in_order`: the table of events, field by field.
- R3 → `test_rs_events.py`: each kind at its edges, lines of both writers at once, worktrees, short histories, replaced objects, settings that run a program, 24 tests of today.
- `git` keeps the filters and the settings of the project, as the Python. It was built without them first: a repository with Git LFS would have had changes that nobody made.
- To run when phase 4 is joined: `bash tests/test_rs_events.sh --joined`.

## Phase 2 — A computer without Rust
- R4 → `test_take.pack.py`: `PackTests`, `WholeTests`. R5 → `test_take.py`: `TakenTests`, `RefusedTests`, `StoreTests`; `WholeTests` (before its update).
- `--pack` alone makes the file of this computer. Files go to `rs/target/pack/`, outside the digest and Git; the store is not touched. The order names the file without a folder: it is run from the project, with the file there.
- `--take` is in `.agents/lib/bootstrap-program.sh`, read only for it. `rs/targets.txt`: target, Rust's name, day, computer. For `*-linux-musl` the linker is `rust-lld`.
- "Nothing is run before its source agrees" cannot be: only the program says its source. It runs once, after digest and target agree, with an empty environment and about 5 seconds.
- The mark of a download is looked at after the digest. A Linux receipt of before (`x86_64-linux-gnu`) is not found any more: build again.
- After its security review → `test_take_safe.py`: `InstalledTests`, `ComputerTests`, `TogetherTests`, `LeftTests`. The file that takes is compared with the inventory; two takes at once end well; what a `kill -9` left goes at the next good take, after a day; a program that a receipt names is never deleted by a take that is refused.
- The computer is `BASH_VERSINFO[5]`, never `MACHTYPE` nor `OSTYPE`, which the environment changes (`tcsh` does).
- `run.sh` has 6 bytes free with a two-line `source`: what it needs next goes elsewhere, or the owner changes its limit.
- Not proved: Linux (both files were built, static, and not run: T20), a file of another user, a real download by a browser, a program that leaves its process group.

## Phase 4 — Kernel: modules and places
- R3 → `test_rs_modules.py`: `ModuleTests.test_r3_*` (11), `PlaceTests.test_r3_*` (7), and the tests of today with shadows; `rs/kernel/tests/unit/{optional,spec_paths}.rs`.
- Interfaces: `find_spec_dir` gives `Found<Option<PathBuf>>`, `load_features` `Found<Vec<Value>>`, `Catalogue::on_by_default` is an `Option`; `in_tree` gives the errors that it hid, by which a gate could take the old folder.
- Accepted, stricter than the Python: the whole catalogue is read first; over 1,000 levels is too deep; a name with half a character is an error; an error of permission stops, also where Python 3.14 hides it.
- `require_configured(root)` takes the modules of `root`; Python, those of the checkout that runs. Not compared.
- `test_rs_modules.sh NAME ...` runs any test of today with these shadows. `test_rs_modules.py` is full: another case needs another file.

## Phase 5 — Kernel: what is installed (Codex)
- R3 → `test_rs_inventory.py`: 14 of its own and 19 tests of today with shadows; `rs/kernel/tests/unit/{inventory,pending,candidate}.rs`, with a file replaced while it is read.
- `version_key` gives `[VersionPart; 3]`: a part can be longer than a number of the machine, as in Python.
- `candidate` asks through `git_state::git`, with the filters of the project. It was built without them first, as phase 6: `test_r3_a_filter_of_the_project_decides_what_is_a_change`.
- Stricter: a revision that starts with `-` is refused; a file whose identity, size or time changes while it is read is an error.
- After its review: a project or a folder reached by a link is read as in Python, and only `installed.json` and the last part of an owned file are not followed; `payload` skips what goes or cannot be read. `verification_place` with `HOME=""` takes the home of the account, where Python takes `/`.
- As in Python, a `.harness` that is a link can give an inventory from outside; the lock of the update refuses it before it writes.

## Phase 7 — Twins (Codex)
- R3 → `test_twins.py`: the three cases that each list needs, the accepted differences with their reason and those that no longer happen, exit code, outputs, files, rights, links, Git, 11 odd projects, the answers that are kept, a command that hangs or leaves a process.
- `tests/twins/README.md` says how to `compare`, `record`, `verify` and `replay`. What is kept now is an example with a shell script.
- For phase 10: register `on-agent`, record and verify the answers of its Python before it is deleted, and use `replay` after.
- A process that leaves the group of the command is not found.
- After its review: projects by a linked folder, with a folder that is a link, a submodule, a second worktree, names with accents, a folder that cannot be read; a list says whether its command asks Git, and then needs `runs`; `normal` ends in 0. The README says what is not seen.
- `on-agent`: 17 cases, Python against `smff`, no new difference; its answers are kept. When the Python goes, `on_agent.check` changes from `verify` to `replay`.

## Phase 8 — `on-agent`, in the dark
- R3 → `test_rs_log.py`: `SameTests`, `PlaceTests`, the cut at the limit, both languages at once while the file is cut; `SwitchedRecordTests` and `SwitchedTurnTests` run the tests of today with the line of `bootstrap.sh` changed.
- R8 → `LimitTests` (no end, 10 MB, lock, no room, Git that hangs), `test_r8_no_text_of_a_session_is_written`, `turn.rs`: `r8_*`. The program takes 10.6 ms, and `bootstrap.sh` with Python 82.6 (median of 40; the launcher is not in the first).
- The input has 1 second and everything 1.8. A change of the log that began is finished; only a disk that hangs can pass 2 seconds.
- `folder` asks Git through `base::process::Commands`, which has a limit, and not `git_state`.
- Accepted: exit 0 always; at most 1.8 s for the lock; no line over 64 MB of input; a line that does not fit is taken back; over 1,000 levels is refused; letters newer than Unicode 15.1 stay in the type of an agent.
- For phase 10: pass `on-agent "$@" --root "$ROOT_DIR"`; write `{ ...; } >/dev/null 2>&1; exit 0`, for bash prints a message if a signal kills the program; `activity.py` stays in `listeners`; `both()` and `switched()` of the tests need kept answers when the Python goes. `Turn::may_write` serves one line for each process.
- After its security review → `test_rs_log_safe.py` (`HostileTests`, `LimitTests`), `rs/log/tests/unit/{turn,activity,agent_events}.rs`, `only_a_regular_file_with_a_limit_is_read`. The process ends with its line, so a listener that is repeated gives one; Git stays in the group of the hook, and goes with it.
- Stricter than the Python, for all who read with `python::read_text` (catalogue, manifest, feature list, records): only a regular file, and at most 8 MB. A list that is too large is an error, never "no features".
- Accepted: if `git` is a program that starts another one and does not leave its place to it, that other can stay when the time is over.
- With `.agents` a link, `insight` is looked for in the project, and Python looks where the link leads.
- For who does `emit`: the process ends at the first line, so another listener after `activity` needs another way.
- Not proved: Linux, a disk that hangs, a kill in the middle of the cut (as in Python).

## Phase 9 — The update
- R6 → `test_switch.py` `KnownTests`. R7 → `test_switch_together.py`. R7, R8 → `test_switch_cut.py` `GoingTests`, `NextTests`. R8, R9 → `ComingBackTests`. R9 → `ReturnTests` (restore; Git in another clone with an empty store and a Cargo that fails). `test_switch.sh` runs its three parts apart: `switch`, `together`, `cut`.
- Order of writes. Going: the rest, launcher, inventory, catalogue, and last what leaves. Coming back: what had left, catalogue, the rest, launcher, inventory. With the order of today, a cut left `on-agent` without a line.
- A release has commands in Rust when `run.sh` is in it and no module owns it. The others update as today.
- 46 lines of Python more; 3 are left of the ceiling.
- Accepted: between two versions that are both in Rust, a cut from the first file of the launcher to the inventory gives no line.
- **Not as the design says:** `update-accept` of the catalogue alone would leave `on-agent` without a line. It records the yes of the person, and `update-apply` changes it with the rest and keeps a copy.
- For phase 10: `on-agent` calls Python while the catalogue names `agent_events.py`, and `(run_program on-agent …)` in a subshell when it does not (`IN_RUST` in `test_switch.py`); `program` with `"paths": []`; `agent_events.py` leaves the catalogue and the disk together; `docs/maintenance.md`, `docs/panel.md` and `help.txt` need the refusal and the taking back of a kept file.
- Not proved: the real program (the tests use stand-ins), Linux, a power cut.

### Phase 9, corrections of the security review

- What the person accepted and is not replaced yet has no baseline (`sha256: null`, `accepted: <digest>`): the removal keeps it, also in an older SMFF, and the plan says that it replaces theirs with a copy.
- The orders to paste quote each path and each name of a CLI; a character that cannot be printed is shown escaped; the message names the link that is in the way.
- R7 → `test_switch_together.py`: `..._accepted_is_still_of_the_person`, `..._changes_after_it_was_accepted_is_asked_again`, `..._a_name_runs_nothing...`, `..._nor_do_the_names_of_the_other_notes`, `..._a_line_break_in_a_name...`, `..._the_link_that_is_in_the_way...`, `..._an_accepted_path_is_no_conflict...`, `..._the_catalogue_of_the_release_names...`. R6 → `test_switch.py`: `..._does_not_wait_for_what_the_person_types`. The place of the inventory → `NextTests`.
- Known: other errors that name a path ("changed after planning") print a line break as it is.

## Phase 10 — The switch

- R3 → `test_rs_log.py`, `test_rs_log_safe.py` against `tests/twins/answers/on_agent`, kept by the commit before the switch; `on_agent` is in `replay`. R6, R10 → `test_on_agent.py` `FirstSwitchTests`. R8 → `BotherTests`. R11 → `test_on_agent_without.py`. The panel in Rust → `hooks.rs`.
- `tests/kept` has the `bootstrap.sh` and the Python of before, for the times and the project of before.
- The median of 40 pairs is 0.45 to 0.48 of the Python (80 ms against 38). What cost was processes: one digest for two files, the launcher read and not run, `on-agent` before the libraries.
- The launcher is of the core; `program` is an empty name for the lists that have it.
- Known: the panel can offer to put `program`, which does nothing; without `fleet` it cannot say if a project records, and says so.
- Not proved: a disk that hangs.

### Phase 10, corrections of its two reviews

- R8 → `test_on_agent_hard.py`: Bash in posix mode, closed input, no `lib`, the record of another file, a program changed during the look at the store, a tool, a file or a `ps` that never answers.
- The program ends in 1.4 s, and its log is not cut with less than 0.25 s left; `on-agent` has 2 s, then its own group is killed, without `ps`.
- R7 → a file changed, deleted, made a link or kept stops only an update that changes the files of the commands in Rust. Two tests of FEAT-021 (`test_program_update.py`, `r3`) asked the contrary and follow the approved text now.
- The clock of the 40 pairs waits for the end of the process. With `timeout`, Python looks for it from time to time once the output is closed, and said up to 16 ms too much. The bytecode of the Python is kept, as a person has it: 0.46 (69 ms against 32), three times.
- The digest of the program is worked out after the look at the store. The ACLs and the rights of the store are asked at once, which gives those milliseconds back: without it the median was 0.50.
- The panels give no yes without a line in the states that were tried. Known, and not looked at: a log without room or on a disk that fails, a store that is changed between two looks of the panel.
- Known: a clone or a worktree without the record does nothing, for the launcher is not loosened. The plan says when Git ignores it.
- Not proved: these corrections in Linux; a process that leaves the group of the hook before the limit.

### Corrections of the final review

- R2: the kernel and `activity.py` are `ported` in the ledger. A branch that changes one of them writes its new digest, with the same change in the crate.
- R5, R8: a look at the ACLs that fails is a no; the answer of `--version` is compared byte by byte.
- R6, R7: the note is for who has `insight`. The inventory lists in `unshipped` what stayed after its switch, so it stops no later update. One written before this list can stop it once: `update-keep` solves it.
- R8: the program collects what it asked before it ends.
- R10: both panels name a file that they cannot read, wait for none, and look at each file of the store.
- A checkout is known by `rs/smff/Cargo.toml`. It guards from a mistake, not from who plants that file: that one can change `bootstrap.sh` too.

## T20 — What each phase cost against the map, and each target in a computer of its kind

**The map said** 10 to 13 sessions for this feature, one for each phase, and 13 to 17 KB of Python in each. It was 3.4 sessions for each of nine phases, and 14 KB of Python in one of the kernel, 7 in the hook. The corrected map is
`specs/FEAT-024-rust-gates/map.md`, on the branch `feat/rust-gates` until that feature is approved (§0 has how it was counted); the one of this feature stays as it was approved. KB are 1,000 bytes: Python read, Rust without tests, and the tests of its suites, as they are today.

| Phase | Sessions: built + reviews + corrections | Python | Rust | Tests |
|---|---|---|---|---|
| 1, the frame | 1 + 1 + 0 | none | the crates, empty | 12 |
| 2, a computer without Rust | 1 + 2 + 2 | none | none: shell | 36 |
| 3, files and records | 1 + 1 + 0 | 13.6 | 28.0 | 20 |
| 4, modules and places | 1 + 1 + 0 | 16.4 | 22.8 | 20 |
| 5, what is installed | 1 + 2 + 2 | 18.5 | 30.0 | 20 |
| 6, events and Git | 1 + 1 + 1 | 18.3 | 31.7 | 19 |
| 7, twins | 1 + 2 + 1 | none | none | 124, with the kept answers |
| 8, `on-agent` | 1 + 2 + 1 | 7.1 | 19.1 | 27 |
| 9, the update | 1 + 1 + 1 | none: it adds 46 lines | none | 42 |
| 10, the switch | 1 + 2 + 2 | 3.3 deleted | in `panel-rs` | 26 |

Two corrections more were of several phases at once. A session of correction is a commit of corrections, so the figures are an estimate and more likely low: what was corrected before a commit, and the work of the coordinator, are not in it. The one of phase 9
came after the 31 that the map counts, and phase 10 is not in them. In all, 37 without the coordinator and the closing.

- `aarch64-darwin`: this Mac, where all is built and tested.
- `aarch64-linux`: packed here with `--pack=aarch64-linux` (760 KB) and taken by `--take` in Debian 12, without Rust and without a network. There pass `test_rs_log`, `test_on_agent` (with the times of its 40 pairs), `test_program_store`, `test_program_projects`, `test_program_update`, `test_take` and `test_take_safe`. What builds was not run there: it needs Rust.
  Again on 2026-12-28 at 16c2d67, after the final review, in Debian 12 without a network: the same suites, `test_switch` and `test_ported` pass. In `test_take`, a program that answers more than 200 bytes was refused with another reason (it died writing): the test takes both now.
- Not offered, because nobody ran it: Linux and macOS in Intel, and Windows.
- A container needs `--init`: without a process that collects the orphans, the tests that look for what is left see the dead.

Each requirement and its tests, with what they do not reach: `progress/impl_rust-complete-trace.md`.
Known, of `tests/twins/observe.py`: on macOS `killpg` can answer "not permitted" when only a process that ended and was not collected yet is left; `test_twins` failed so once in three runs.
