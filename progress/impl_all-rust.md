# Implementation log — all-rust (FEAT-025)

Sessions: phases 1 and 2, one. Phase 16, one. Phase 17, one. Phase 18, one. Phase 19, one. Phase 20, one. Phase 21, one. Phase 22, one. Phase 23, one. Phase 24, one. Phase 25, one. Phase 26, one. Phase 27, one. Phase 28, one. Phase 29, one. Phase 30, one. Phase 31, one. Phase 32, one. Phase 33, one. Phase 34, one. Phase 35, one. Phase 36, one. Phase 37, one. Phase 38, one. Phase 39, one. Phase 40, one. Phase 41, one. Phase 44, one.

Pieces that are whole have a log of their own: setup (17 to 20) `impl_all-rust-setup.md`, briefs (30 to 32) `impl_all-rust-briefs.md`, orders (33 to 36) `impl_all-rust-orders.md`, update (21 to 24) `impl_all-rust-update.md`, panel (39 to 43) `impl_all-rust-panel.md`.

## Phase 1 — Tests by zone, by hand

- `rs/gates/src/zones.rs`, the command `zones` (group `gates`), `tests/zones.txt`, `SMFF_ZONES` and `SMFF_ZONES_FROM` in `tests/run-suites.sh`. R14 → `rs/gates/tests/unit/zones.rs`, `tests/bun/zones.test.js`.
- The table of the design leaves out suites that use a file: Python files are tied to each other. So the list has what the imports say: `update*.py`, `install_record.py`, `work_brief.py`, `session_brief.py`, `telemetry.py`, `activity.py`, `digest*.py` and the helpers of many suites are of no zone.
- One zone more, `made`: the pieces in Rust that nobody calls yet. A change there runs ten suites. When a piece has its own suites, its phase gives it a zone.

## Phase 2 — A merge by zones

- `integrate` tells the tip when the merge has `tests/zones.txt`. The result is `zones`: `verify --status` gives 3, `passed` says no, the queue does not repeat it, the activity log says `unknown`, and the run is not kept as full. R15 → `test_a_merge_by_zones…` (`tests/test_integrate.py`), `test_r14_r15_zones` (`tests/test_rs_integrate.review.py`).
- The program that answers is that of the folder where `integrate` runs. It needs `./rs/build.sh` there; one that is older does not know `zones`, and every suite runs.

## Phase 16 — The frame and the copies

- **T18.** Each piece has its names in `rs/smff` and one function in its crate: `serve(command, args, running) -> Option<Found<u8>>`. `None`: not made yet, and the program says "does not serve", exit 2. An error is printed, exit 2. Only the build for tests (`unswitched`) calls it. R4, R5 → `tests/test_rs_gates.table.py` (names of today's shell against the table and the contracts), `test_r1_program`, `tests/bun/copies.test.js`.
- `check`, `pre-commit`, `run-hooks` and `sync-skills` are new names, for what are files today. `help` and `version` are of the crate `shell`, as no phase writes in `rs/smff`.
- `rs/ported.txt`: `read <digest> <contract> <path>` for what a contract was written from; the gates are `ported` with their digest; `team` and `release` are `python - -`. R5 → `tests/test_ported.py`.
- **T19.** `bun tests/bun/copies.js --orders=<file> <project>...`; its header says the form. Both languages work in the same path, one after the other. R6 → `tests/bun/copies.test.js`, with `project-checks` and four differences put on purpose.
- `--detect` is served today, and no contract says that it stays or goes: it has a name until that is decided.

## Phase 25 — Gate sections: `check.sh`

- **T28.** `rs/gates/src/check.rs` and `check/`: the command `check`. R3, R7 → `tests/bun/check.test.js`, `rs/gates/tests/unit/{quiet,content}.rs`; suite `test_rs_check`. The code of `rs/gates` stays of no zone, as the design asks.
- Two processes: one takes the turn and watches, the other (`--inside <folder>`) looks. The second leaves in the private folder how it began. With any end but 0, the first takes the pass away by it: 125, killed, broken. A signal of the person takes it only if a failure was seen before.
- What today is another Python (`project-checks`, `workflow-check`, the suites) runs apart, so that one that is killed is an exit code. Any other section that ends with an error, or breaks, fails with its title.
- Doors added: `checks::turns::{planned,delivery}`; `proofs::runs::{began,passed,failed}` (`failed` deletes `checks.json` if it cannot know or write which pass goes, E5); `render::{drift,roles_in_no_list,shape}`.
- For the switch: `check.sh` calls `check --root <its own folder> "$@"`, and applies E5 when no program can run. `check` does not read `ROOT_DIR`.
- For phase 26: `check::run::{is_there,runs}` and `sections::script` are G1 and G7 for a hook. `run-hooks.sh` has to stay as an executable file.
- R6, the copies: the same exit and the same files, in a project that is well and in one with a fault in each section. Only the numbers `passed` and `failed` of the event differ, and `judge` and `program` in a pass.

## Phase 26 — Git and hooks

- **T29.** R8 → `tests/bun/rs-hooks.test.js`. The three commands run only in the test build. Zone `rs-hooks` covers their files.
- R6 → `tests/bun/copies.js` on two exports with no modules and all modules. All four Git modes, hooks and pinned or unpinned sync left matching files, modes, Git state and exits.
- At the switch pass `--root DIR` first from the launcher. Keep Git's index and the caller's working directory. Hook sessions use `check-worker setsid`.
- Consulted Python for feature byte boundaries, inventory formatting, header matching, event names and registry overrides. The header list follows the contract.
- Rust checks `user.smff.skills.sha256` and rechecks the displaced tree. A mismatch blocks sync. If the attribute is missing, Git must confirm that all local skills are committed and unchanged.
- The sandbox denied `ps` in the Orders test at `record.rs:52`. The rest of the Rust workspace passed.

## Phase 27 — Insight events and test results

- **T30.** R3 → `tests/bun/insight.test.js` and `rs/insight/tests/unit/`. Only `emit` is served. Phases 28 and 29 add their own arms.
- `insight::LISTENERS` pairs the activity log with opt-in PostHog. At the switch, give it to the gate services. Curl gets the token on stdin in a separate session.
- After a check without `--group`, call `checks_finished(root, exit, seconds, mode, fresh, log)` and `record_tests(root, start)` with a `SystemTime`. Under `--quiet` omit the returned note.
- The panel already computes the measures. Only the local log gets JUnit results. A failed write stops that run's records and leaves the gate result alone.
- Consulted Python for types, check counts, version, JUnit naming, timing, teardown errors and Git attribution. I8 excludes even explicitly named hidden paths and `node_modules`. Only new, readable reports of this run are exempt from the clean tree check.
- The catalogue still names the listeners by their Python paths. Update those names together at the switch. Real project comparisons belong to phase 29.

## Phase 28 — Insight reports

- **T31.** R3 → `tests/bun/insight-reports.test.js` and `rs/insight/tests/unit/results.rs`. Both panels read reports and answers exchanged between Rust and Python.
- `report` holds the report lock before publication. An order may ask and read later. Only the person answers, once, and no answer approves a spec.
- Consulted Python for defaults, aliases, names, header parsing and the 30-minute wait. Rust removes the BOM as specified. An oversized question is refused with advice to put the rest in the body.
- Rust refuses links, key material it recognizes and damaged answers. File names fold common accents without full Unicode normalization.
- Orders can call `insight::keep_order_report(root, text, cli, feature, order)` for the file name. Phase 29 adds `digest` and `on-run-end` and runs the real project copies.
- The Rust workspace suite stopped at the orders test in `record.rs:52` because the sandbox denied `ps`. The Insight tests passed.

## Phase 29 — Insight digests

- **T32.** R6, R8 → `tests/bun/insight-digests.test.js` and `rs/insight/tests/unit/results.rs`. Digests use the project's Markdown and built-in words. A stale check writes nothing.
- R6 passed on two test projects with `tests/bun/copies.js`. Python and Rust left the same activity, report, digests, hook result, Git states and exits for `emit`, `report`, `digest` and `on-run-end`.
- `on-run-end` discards CLI input, refreshes first and calls `hooks/run-hooks.sh on_run_end` with `HARNESS_RUN_END_DIGESTED=1`. Its 100 s limit includes both steps. It reports failures in one line on stderr and exits 0.
- Consulted Python for the v2 header and stamp, paths, flag forms, hook invocation and examples. I7 also applies to explicit sources and nested folders. Invalid UTF-8 leaves the old map intact.
- Briefs can use `insight::digest_state(root, source)` for the state and path. In `next-phase`, ignore the result of `insight::refresh_digests(root)`. It runs no hooks and prints nothing.
- The Rust suite stopped at the known Orders test in `record.rs:52` because the sandbox denied `ps`. With only that test filtered, the workspace passed.

## Phase 37 — Create: make and follow

- **T40.** `rs/create`: `--look`, `--folder`, `--step` and `--step --order`. R3, R6 → `tests/bun/rs-create.test.js`, `rs/create/tests/unit/look.rs`; zone `rs-create`. `--agree`, `--finish`, `--own` and `--mend` say that they are not made, exit 2.
- Doors: `update::export_to` and `update::signals`. `render` has none yet for `global-conventions`: only `--finish` needs it.
- The entry has to give `--root <SMFF>` first, as today; a second `--root` is the project of the panel. Without one, SMFF is the current folder.
- Stricter than the Python: a name that was free is taken with a rename that replaces nothing, so an empty folder made meanwhile is not replaced; `__pycache__` is strange, as the contract says.
- For phase 38: `step::told` gives the record, and `look::look` what is seen, which `told` has to give too. `files::save` writes the record; to write a document is missing. `PATH` is already clean for `--step` by `again`. The words that are missing go in `why.rs`.
- The room that the crate lacked was made in phase 38.

## Phase 38 — Create: agree and repair

- **T41.** `change.rs` (`--agree`, `--own`, `--mend`, and the turn of the folder) and `finish.rs`. R3, R6 → `tests/bun/rs-create-finish.test.js`; `tests/bun/rs-create.js` has what both suites use.
- `--finish` runs this same program on the copy (`init`, `check`, `init --pending`), never the `check.sh` nor the `bootstrap.sh` of the copy. The door of `render` is `door::conventions`.
- C12: `--finish` and `--mend` make the files of SMFF again and compare all of them with the record before anything else, also when nothing is to mend. So an update of the SMFF checkout between `--folder` and `--finish` stops it.
- `rs/look` has now `files` (a file and its mark), `git` (what Git would run) and `list` (the list of the panel), for the panel too; it is of the zone `rs-create`. `create` has 76,600 of its 79,000 bytes.
- R6: the same exit codes, answers and files, from the look to a finished project with a stand-in agent, and one to mend. Differences that stay: no `_template_*` keys nor examples of hooks (setup, S10); no empty folder in `mended/` for a file that was gone; the folder of the checks in the cache is 0700.
- For the entry: `order` has to be served with the briefs, or the report of an answer is not kept (the copies show it). The build of the person has to serve `init` and `check`, which `--finish` calls.
- TERM and HUP give 130, after the check of the copy stopped. The day of a signature is that of the computer, by `date`.

## Phase 44 — Entry, modules, help and versions

- **T47.** R1, R3, R6 → `tests/bun/entry.test.js`. Only `unswitched` calls `shell::before`. Help lists the checked dispatcher names minus retired commands. The launcher and the shipping build keep their behavior.
- The retired commands are asked to `update::retired`: one list for both.
- E7 uses the kernel's format-1 path checks for modules whose catalogue paths name no Python. The old launcher guards the others. Entry checks enabled settings, selected modules and Cargo selectors and warns about retired `team`.
- Consulted `inventory.py` and `optional.py` for version reporting and module refusals. E6 checks writers including commands that log events. The old launcher exempts some of them.
- R6 compared full and core-only exports. Version output, exits and files matched. The help text changed by contract and its lines are checked against the routes.
- T48 should pass the project with a leading `--root DIR` where supported and handle launch failures, hooks and cut updates. At the switch, remove Python paths and check the kernel's selector, listener and legacy `team` handling in workflow transitions.
- The Rust suite stopped at the known Orders `ps` denial. The remaining workspace passed with that one test filtered.

## Phases 6 and 7, first half — The tests of the gates in Rust

- **T8, T9 (open: bun is missing).** 100 tests stay: the 96 of the approved list, three comparisons until the switch and `r14_r15_zones` of `integrate`, which the list does not name. And 3 new ones in `tests/bun/rs-flow.test.js`: `bash tests/test_rs_flow_states.sh`. Each new one failed with its rule broken.
- `rs/ported.txt` already had the Python of the gates as `ported`.
- Nine suites in Python and one in bun. The files that a suite runs share one build by `RS_PLACE` (`tests/rs.sh`, `rs_probe.sources`): a changed copy is put back with new dates, for Cargo goes by dates.
- Suites that were red before the clean-up, for `rs/smff` had changed: `test_rs_flow`, `test_rs_pace_run` and `test_rs_checks_edit.more` had no `versions.json` in their projects, and `test_rust_kept` cut `main.rs` wrong. In a cut update the hook by hand gives 2 (E8 of `entry.md`), and the test asks for that now.
- Of FEAT-024, R1 (the program of a person refuses the commands of the units) and the times of R10 have no test. R9 has only its refusal, and R11 only the test inside `rs/smff/src/entries.rs`.
- To do: `rs/base/README.md` names `test_rs_base.sh`, now `test_rs_judge.sh`. `rs/smff/tests/interfaces/` has no user in `tests/`. The suites take 11 minutes of work with four lanes, and the goal is 8.

## Independent review of the gate sections and the entry (2026-12-30)

- Serious, corrected: `check` passed, and kept a proof, with a module of `"modules"` that is not here, or with a check of `{affected:cargo}` for a phase without `pace`. A module path that leaves the project now stops it (2). Test: "r7 a module that is asked for and is not here…" in `tests/bun/check.test.js`, seen to fail before.
- Medium, corrected: any warning of Git blocked each commit; its exit code decides now. Test: "R8 a warning of Git…" in `tests/bun/rs-hooks.test.js`.
- Small, corrected without a test of their own: `report --project` of a project whose update was cut is refused; `sync-skills` says to move aside what Git ignores.
- Not looked at: files of SMFF that were deleted (all but for `check`), Linux, a registry over the network, two `check` at once.

## Independent review of insight (2026-12-30)

- Serious, corrected: `report` refused each path that goes through a link: on macOS `/tmp` and `$TMPDIR`, where `/done` writes its report. Medium, corrected: the filter of keys refused a text that only names a key, or that has a short value of a `*_API_KEY`. Low, corrected without a test of its own: a report of before that cannot be deleted made a published one fail. Tests: the last two of `tests/bun/insight-reports.test.js`, seen to fail before.
- As before: a key in the final answer of an order leaves that answer out of the reports; it stays in the folder of the order.
- No text, path or name left the computer; no gate nor hook was broken or stopped by insight. Not looked at: a proxy, Linux, disks without locks.

## The page of the panel without the Python tests

- `tests/test_rs_page.sh`: 12 tests in bun, 37 s. Four ask the server from outside; eight press the real page in the Chrome of the machine, without a window (`tests/bun/rs-page.js`, nothing installed). Without a Chrome those eight are skipped, and the suite says so.
- Each test was seen to fail with its rule broken in a copy. No fault was found in `rs/panel`, and nothing was changed there.
- Only `tests/test_panel*.py` look at these, and they go with it: the drawings of history, agents and measures, putting and taking modules, the page of creating and of adding, the texts in Spanish, contrast and focus, and what a panel that is closed or slow does in the finer cases.

## Phase 45 — The entries

- **T48.** The program always serves the commands: the feature `unswitched` is gone. `bootstrap.sh` 366 → 123 lines, `check.sh` 41 → 8; the hook before a commit, the hooks of a project and `sync-skills.sh` are one call each. No entry calls `python3`.
- Tests: `tests/bun/rs-story.test.js` (9), with a false `python3` first in the PATH. Twelve rules were broken one by one, and each was seen to fail: refusals, the pass taken away, `{}` and 0 of the hooks, the signal, the hook before a commit, the order for a cut update.
- Found by the tests of `changes`: `integrate --into=Main` was refused where capitals are no difference, and `changes` prints that order. Corrected in `rs/factory/src/advance.rs`.
- The comparisons with the Python left the suites of setup, check, entry and briefs. Those of `test_copies`, `test_update*` and `test_rs_create*` still call `bootstrap.sh` as the Python, which it is no more: they go in T50.
- Who commits in a checkout runs `./rs/build.sh` first: the hook refuses without a program. CI builds it before `check.sh`; that job was not run.

## Phase 47, a part of it — The check of the Rust and of the documents, in bun

- `tests/bun/rust-check.js` takes the place of `rust_check.py`, with its limits. Same exit and size of the program (1,762,432 bytes), and the same refusal of four faults put in a copy. Its 8 tests: `tests/test_rust_check.sh`; each was seen to fail with its rule broken.
- The folder that stays was never used any more: with what a debugger reads, a build has 1,016 MB and `KEPT_BYTES` is 1,000. It is built without that now (428 MB): 42 s in place of 104 when nothing changed.
- Left out: Python in the modules of the program (at the switch there is none), a TMPDIR inside the checkout, and one above it that anybody can change.
- `tests/test_docs.sh` has what was serious in `test_docs_contract`. At the switch it goes red for what the documents name and the program has not: `add-hook`, `remove-hook`, `--list-hooks`, `add-agent`, `add-steering`, `profile`, `remove-examples`, `capabilities`, `pilot-validate`, `release-readiness`.

## Phase 49 — The texts

- **T53.** The documents, commands and guides are those of the program, 304,779 bytes before and 259,427 after; the list for a stable version (R15, R18) is in `docs/maintenance.md`. Tests: `tests/bun/docs.test.js`, and each named command against the program built here.

## Stage C — Phases 47, 48 and 49

- **T51, T52, T53 done. T50 open only for its tag**: `gates-python-last` has to name `5c2d7fd`, the last published version with its gates in Python.
- Phase 47: 630 files changed, 90,678 lines out. `tests/bun/no-python.test.js` looks in what `export` writes and in this repository; its list says what may name Python and why.
- Phase 48: the crates `team` and `release`, their commands, the card and its words are out. An active `team_policy`, or records in `progress/work/`, is refused with what to do. `tests/bun/panel-functions.test.js` holds the page to the contract.
- The Python hid three faults, corrected: `order --step` refused without the module `orders`; `panel --root` given twice; the export of a release from the panel without its `.agents/program/source`.
- The whole run found two of this stage, corrected: `orders` over its limit, and tests of `create` with names that were gone.
- `.github/workflows/trusted-review.yml` is deleted: a ruleset of GitHub that asks for its check has to be changed by the owner.
