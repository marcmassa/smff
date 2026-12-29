# Tasks — The base for Rust

> Each `##` heading is a phase, for one session of one fresh sub-agent. The `Closure` phase is not built by the loop: `/done` does it. No test uses the
> store nor the settings of the person: `isolated.sh` and `$SMFF_PROGRAMS` serve. Nothing is downloaded. **Phases 1 to 4 can begin the day
> that this is approved**, one after another; phase 5 waits for the commit of Codex. From phase 4 on, each phase ends with `bash tests/test_rust.sh`.

## Phase 1 — The way

- [x] **T1** — `rs/` with `smff --version`, and `rs/build.sh` _(R1, R7)_
- [x] **T2** — `run.sh`, the module `program`, its command in `bootstrap.sh` with the help in `help.txt`, `source` in `export`; the row in `INSTALL.md`; the five tests that read the old places _(R2, R4, R6)_
- [x] **T3** — `test_program.sh`, in `run-suites.sh`: from the source and an empty store to the answer in an exported project; before building, the command that is printed, run as it is from another clone _(R1, R4, R7)_

## Phase 2 — When something is wrong

- [x] **T4** — `build.sh <digest>`, the look at the store and at the receipt, the environment of the build, the messages _(R1, R3, R4, R5)_
- [x] **T5** — Tests of the store: a byte changed; two receipts exchanged; a link as store, receipt and program; a folder above changed for another, or open to others; a store in the project; no tool of digests; a cut before and after publishing; two builds at once; two projects with two versions _(R3, R5)_
- [x] **T6** — Tests of the build: a wrapper and flags planted in the variables, the home, the checkout and a folder above, each seen to run without the protection; an edit meanwhile; no `cargo`; a crate that is not here; the same bytes from two folders, and no path of the person; an unknown digest, a shallow history, a source without a commit _(R1, R4)_

## Phase 3 — In the projects

- [x] **T7** — The look at the launcher in `bootstrap.sh` _(R3)_
- [x] **T8** — Tests: a planted `rs/`, when running and in an export from that installation; `source` missing, or a path; a launcher of before, in conflict, which is not run; an update that was cut; `update-apply` that brings the module, takes it out and is undone; `export` from an archive without Git; a list without `program`, equal to before and with no digest worked out; no list, with both files _(R2, R3, R5, R6)_

## Phase 4 — Its checks

- [x] **T9** — `test_rust.sh` in `run-suites.sh`, with where Rust is; `ci.yml` _(R8)_
- [x] **T10** — Tests that each rule fails when it is broken: format, `clippy`, `unsafe`, a crate out of the list, a file, a module and a program over their limits, Python in a module that needs `program`, no Rust; and that a project is checked without Rust in the PATH _(R8, R9)_
- [x] **T11** — The documents, with tests of their commands (light) _(R4, R6)_

## Phase 5 — What is common, taken from the panel

- [x] **T12** — `base`, from the named commit, with its tests; `rustix` in the list; it builds without the panel _(R10)_
- [x] **T13** — The answers of `base` and of `panel-rs` compared over the same inputs _(R10)_

## Phase 6 — Git that runs nothing

- [x] **T14** — The settings by the environment, the refusal, and the stop that belongs to who calls _(R10)_
- [x] **T15** — Tests: a planted monitor, hook, filter, one called `a=b`, `textconv` and merge driver, each seen to run without the protection; settings that cannot be read; links and a fifo in the way _(R10)_

## Closure

- [x] **T16** — In `progress/impl_<feature>.md`, and it passes only so: `test_rust` alone in 60 seconds or less, and no more than 5,898 lines of Python in the core. Also the whole check before and after, and the table `R<n> ↔ test` _(R8, R9)_
- [x] **T17** — Hand over to the independent review (`./.agents/bootstrap.sh review-brief`), with the security lens on phases 1, 2, 3 and 6, and resolve its findings

## Requirement ↔ task mapping

| Requirement | Tasks |
|---|---|
| R1 | T1, T3, T4, T6 |
| R2 | T2, T8 |
| R3 | T4, T5, T7, T8 |
| R4 | T2, T3, T4, T6, T11 |
| R5 | T4, T5, T8 |
| R6 | T2, T8, T11 |
| R7 | T1, T3 |
| R8 | T9, T10, T16 |
| R9 | T10, T16 |
| R10 | T12, T13, T14, T15 |
