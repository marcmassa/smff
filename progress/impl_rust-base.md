# Implementation log — rust-base (FEAT-021)

## Phase 1 — The way

### R<n> → test

In `tests/test_program.py`, run by `tests/test_program.sh`

- R1, R7 → `test_r1_r7_build_publishes_the_version_of_the_copied_source`
- R2, R6 → `test_r2_r6_export_records_only_the_launcher_and_the_request`
- R1, R4, R7 → `test_r1_r4_r7_run_the_printed_command_in_another_clone`

### Decisions

- A local clone checks out a tagged tree of the fixture. The test makes no commits.
- The module count and names in the three existing lists changed with the catalogue to keep the document tests strict.
- The five existing test files still check all help text, options, module names, numbers and conditions.
- The core still has 5,898 Python lines.

## Phase 2 — When something is wrong

### R<n> → test

Each suite is `tests/<file>.sh`. Every folder of these tests has a space in its name.

- R1 → `test_program_history` (older versions, unknown digest, inputs that changed, settings of Git), `test_program_planted` (wrappers, settings and toolchains), `test_program_build` (an edit meanwhile; two folders; nothing written in the Cargo home)
- R3 → `test_program_store`: `LookTests`
- R4 → `test_program_store`: `test_r4_the_command_that_builds_it_and_whether_its_source_had_a_commit`; `test_program_build`: `test_r4_*`; `test_program_history`: `test_r4_*`
- R5 → `test_program_store`: `PublishTests`

### Decisions

- The history is read through an empty repository that borrows the objects: no filter, hook or setting of the checkout runs, and the
  files come as they were committed.
- The build asks from `/` which Rust it is and uses it without `rustup`, which would read `rust-toolchain.toml` in a folder above. It then
  has to say where the libraries of Rust are: without them `rust-objcopy` failed, only with a warning, and the program kept the home of the person.
- A crate outside `rs/` gives other bytes in another folder: Cargo puts its whole path in its name. A page does not.
- Cargo does not look again at a crate that it has. The build gives it copies of those of `Cargo.lock`, each with the checksum that is there.
- The suites that build with the real Cargo use a copy of the crates of `Cargo.lock` (`tests/rust_crates.py`), some 10 MB. Without one of them they fail
  and give the `cargo fetch` to run.
- Not solved: where Cargo takes crates from a mirror, by a setting of the person, `cargo fetch` leaves them under the name of the mirror, and
  the build, which reads no settings, does not find them. The message says it.
- A folder above the store, and the folder of each link on the way, has to be of the person or of root. On macOS an ACL with `allow` is refused.

### Not proved

- That the folders, the store and the files are of the person: a test needs a second user.
- "The same bytes from two folders" says less than it seems: it passes also without the change of paths, for no code of today depends on them.

## Phase 3 — In the projects

### R<n> → test

- R2 → `test_program_projects`: `PlantedTests`
- R3 → `test_program_projects`: `test_r2_r3_*`, `test_r3_*`; `test_program_update`: `test_r3_*`, `CutTests`
- R4 → `test_program_projects`: `test_r4_a_source_without_a_commit_is_said_and_only_its_checkout_builds_it`
- R5 → `test_program_update`: `CutTests`
- R6 → `test_program_projects`: `ExportTests`; `test_program_update`: `test_r6_an_update_brings_the_module_takes_it_out_and_is_undone`

### Decisions

- `bootstrap.sh` works out the digests by itself: to ask the launcher for them would run it before it is looked at.
- A launcher that the project keeps as its own (`update-keep`) is not run either. `update-accept` brings the one that answers.
- An ignored file of `rs/` is in the digest, so with one the source counts as without a commit, whatever the settings of `git status` are.
- A folder without `.git` does not say whether its source had a commit.
- In a checkout, `program` runs the last one that was built, and warns if a file of the source is newer.
- Without an inventory only a folder with `rs/build.sh` is a checkout. In any other the launcher is not run.
- `.DS_Store` is not of the source. What the digest leaves out is not compiled either, also when it is in the history.

## Phase 4 — Its checks

### R<n> → test

In `tests/test_rust.py`, run by `bash tests/test_rust.sh`

- R8 → `Rules.test_r8_compiler_checks_in_a_copy` breaks formatting, Clippy, unsafe code, a unit test and the linked release size in turn.
- R8 → Other `Rules.test_r8_*` cases cover the crate list, reasons, licenses, checksums, Cargo settings and file and module limits.
- R8 → `Installation.test_r8_*` checks registration, CI order, one fetch line, no Rust in the checkout and a real exported project's check without Rust.
- R9 → `Rules.test_r9_*` covers individual paths, folders, Python scripts without an extension and the exception for tests.
- R4, R6 → `Installation.test_r4_r6_installer_commands` checks the exported guide, printed build command and version with the fixture compiler.

### Evidence and handoff

- Before implementation the suite entry, checker, registration and guide tests failed. The exported project already passed without Rust.
- On macOS, with an empty target and a space in PATH, the suite alone passed in 34.57 seconds (15 tests). Release size 359,696 bytes.
- The caller's target override stayed empty. Cargo home names, sizes and modification times matched before and after. Cancellation killed a child group including its sleeper.
- The compiler cases reuse a disposable target. On macOS the first Git lookup starts Xcode tools, so it runs before the two-second Git test.
- `test_program`, `test_program_build`, `test_program_planted` and `test_rs_base` passed offline. CI was checked statically.
- Apply `smff-fixes/rust-base-docs.patch` outside the sandbox. It passed in a copy with the document, installer, module, core size and CI tests. INSTALL.md is 17,451 bytes.
- The executable limit has one setting, `PROGRAM_BYTES` in `tests/rust_check.py`. No FEAT-023 crates were added.
- The core has 5,898 Python lines in `.agents/lib`, after two were won in `proof_places.py`.

## Phases 5 and 6 — What is common

- R10 → `tests/test_rs_base.sh`: `test_rs_base.py`, `test_rs_base_limit.py` and `rs/base/tests/` ask Rust and Python for the same, over planted and hostile repositories.

## Final review

An independent agent read the corrections of the first security review and phase 4: FIX FIRST, two major findings, corrected with a test each.
- **`rs/inputs` could give `find` a command** in the look of a checkout that changed (R2). It now takes the names from `source_files`, which refuses them: `test_r2_the_list_of_the_source_gives_no_command_to_the_look`.
- **`build.sh` could let rustup download a Rust that is missing** (R1, R4): it has `RUSTUP_AUTO_INSTALL=0`, and the `rustc` of the tests answers only with it.
- Also: a crate has to take the lints of the workspace, code outside `rs/` is refused, `cargo test` has every feature, and a file that is not plain says what to do.

### Not covered
- A folder with `rs/build.sh` and no inventory is taken for a checkout: who can write both can change `bootstrap.sh` too.
- A source file that was only deleted gives no "changed after its last build".
- The sizes do not count a file that is not `.rs`, nor code of `tests/` that `#[path]` brings; Python inside a `.sh` is not looked for.
- A file that is not plain in `rs/` of the checkout stops the plan of any project, with its name.
