# Implementation log — all-rust (FEAT-025): briefs

The index is `impl_all-rust.md`.

## Phase 30 — Briefs: the beginning

- **T33.** `rs/briefs`: `project` (a project, its features, manifest and spec folder) and `tasks` (phases, tasks, `delivers`, `cited`, `requirements`, `row`) serve every command; `brief`, `approvals`, `archive`, `digest`, `records`. R3, R7 → `tests/bun/rs-briefs.test.js`, `rs/briefs/tests/unit/tasks.rs`; zone `rs-briefs`.
- A cut `checks.json` or `verified.json` has a line `record:` in `brief`: `proofs` and `verify` still read it as empty, so `next-phase` has to ask `records::damaged` too (B2).
- R6: two projects, with and without Git: same files, exit codes and output. Differences in rare cases: the rest of a cut list or text is told; an unknown `--feature-id`, an entry that is no feature and a spec outside the project are not passed over; a word too many is 2; a spec file that lacks is a gap; the hook that failed is told also without `tasks.md`; the line `owner · handoff` goes, and `team_policy` is told.
- `to finish` needs the source digest of the program, as every gate; if it is not that of the project, the line says why.
- For 31 and 32: a feature by `--feature-id` or the only one at work (B3) is not made. `digest::line` is of `brief`; the fresh digest for a worker comes from the same file. The day of an archive is UTC.

## Phase 31 — Briefs: phases

- **T34.** `rs/briefs`: `next` (`next-phase`), `phase` (`phase-brief` and the brief of a fix), `Project::{feature, to_build}` (B3), `digest::fresh`, `records::timely`. R7 → `tests/bun/rs-briefs-phases.test.js`, `rs/briefs/tests/unit/records.rs`.
- The checks are `checks::phase::phase` with `pace::planner`. Another program or a cut update is 2 before any check, and is asked again after them. `--no-checks` asks no program.
- A damaged record and a broken proof are lines of `advice`, and stop no phase: the checks of a phase do not read them.
- With a plan, a run that did not end well is `fix` with no `failed_checks`, as `rs/checks` and the Python give it; the contract says exit 1 for what could not run. Without a plan it is 1.
- R6: a project with a worktree, and every feature of a clone of SMFF that is not blocked (without its checks): the same files, exit codes and output. Stricter: `--workdir` must be a folder and, with checks, a worktree of the project; a name of two features is refused; a `design.md` that lacks is said.
- `phase checked` goes to `log::Activity`; `telemetry` has to be added with `insight`, and so has the refresh of the digest before a phase. Until then a stale digest is not shown.
- The 60 s are for the Git of the program, the worktree and the records. `rs/checks` calls some Git of the kernel without a limit while it runs. A Git that is late is left behind, not stopped: the kernel gives no way to.
- For 32: `phase::{Place, phases}` and `Project::feature`, which also gives a blocked one, are for `review-brief`.

## Phase 32 — Briefs: review

- **T35.** `rs/briefs`: `review`, `copy`, `spec`, `trace` with `added` (what Git says that the feature added) and `table` (its section of the log). R3, R6 → `tests/bun/rs-briefs-review.test.js`, `rs/briefs/tests/unit/{table,trace}.rs`.
- R6: every command of the piece on two made projects (with Git, and without it, modules or `specs/`) and on clones of two real ones brought to this version, with `trace` on 15 commits of theirs: the same files and exit codes.
- Differences of text that stay: a cut `current.md` says where the rest is (B8); `spec-check` has a line with the questions and answers, and names a mentioned feature without a spec; a quote inside the title of a test is written `'`, as it broke the code of the table; `trace` counts only the files that it searched, and `--all` also has the new ones.
- `review-copy`: links, special files and other repositories are told in stderr (B5). The Python follows a `steering` with `..` or a whole path, and writes out of the copy: here it is left out and told. If it fails, a folder that it made is taken away; one that was there is not, and is named.
- With `--from`, a text that the worktree has too is copied from there, as today; if that of the project is another, a note says it. The contract does not say which one wins, and `review-brief` gives the lines of the log of the project.
- `trace --write` keeps what a person wrote beside generated names, in a row of a requirement that is gone, or between the table and the next section; the Python loses those three. A log that is no text or is a link is refused.
- `trace` asks Git with its own settings (`diff.noprefix`, colours and accents in names lost tests), takes the main line of `proofs`, and an unknown `--base` or a Git that fails is 1, not "no test".
- Stricter: `review-brief --workdir` must be a folder and not the project. Titles in lower case (`r3 …`), as those of `tests/bun`, still do not count: the contract says `R3`.
- Left for `insight`: `telemetry` among the listeners of `review started` and `spec checked`, as for `phase checked`.

## Correction after the review of 2026-12-30 — Briefs

- B10 (`project.rs`): no phase of what nobody approved or was changed. `phase-brief` still shows one: it is a text to read. Test: `r7 what nobody approved…`.
- `trace`: a row as `trace` writes it counts only if its test is there and runs; skipped, commented and Markdown ones are none. Tests: `b6 a row whose test…`, `r3_a_test_that_is_off…`.
- `tasks.rs`: only the forms of the templates are of the closing, and an open checkbox without `T<n>` is told. Tests: `r3_only_the_forms…`, `r3 an open checkbox…`.
- Not seen by `trace`: a test inside `describe.skip` or a class with `@skip`, one that skips itself as it runs, and a block comment whose lines have no mark.
