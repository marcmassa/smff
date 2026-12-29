# Design — A suite that passed is not run again for the same content

## What was measured (2026-12-29, 144 of 145 suites read)

| | |
|---|---|
| All, in four lanes | 36.8 minutes; 145 minutes if they went one after another |
| The twins of Python and Rust (`test_rs_*`) | 77 suites, 51 minutes of work |
| The longest | `test_create`, 10.6 minutes; `test_changes_state`, 6 |

What each case would take, **an estimate** from those times (work divided by four, not less than the longest suite):

| Case | Today | With this |
|---|---|---|
| Everything passed while it was built, and main did not move | 37 min | 3 |
| Again after one suite failed and only that test was corrected | 37 min | 3 to 5 |
| Only the logs of `progress/` changed | 37 min | 3 |
| A change in `rs/`, the first time | 37 min | 25 to 30 |
| A change in `.agents/`, the first time | 37 min | 37 |

The work of the first time does not go away: it is done along the phases, and not again at the end.

## Where

Only in `tests/`: `run-suites.sh` asks `suite_passes.py` which suites have a pass, and tells it which ones ended well. Python with the standard library,
because it is a tool of the tests, as the suites are, and is not installed: the owner accepted it on 2026-12-29.

- **Groups:** `tests/suites.json`: name, suites, and what they do **not** read. A suite without a group depends on every file. First groups:
  the logs (`progress/**`) for all that do not read them; `panel-rs/**` for the twins; `rs/**` for those that never use the program.
  It is declared by exclusion, so that a new file counts for all until somebody says otherwise.
- **Record:** `suite-passes.json`, beside the other passes in the common folder of Git, with a lock, written whole or not at all, at most 2,000 rows.
  A row: suite, digest of the inputs, end, seconds, how many tests.
- **Digest:** from the files on disk, before and after the suite. If they differ, no pass is kept.
- **Core:** `test_rust_code`, `test_token_limit`, `test_digest`, `test_hook_runner`, `test_staged_checks`, `test_check_plan`, `test_proofs_flow`,
  `test_proofs_end`, `test_rs_judge`, `test_rs_integrate`, `test_rs_story.installation`, `test_rs_story.revoke`.

## What was left out

- **Choosing by "what a change touches".** It has to guess right what depends on what. By content, a mistake of the list is the only one possible, and R8 looks for it.
- **All only in GitHub.** The factory has to work without hosted computers.
- **Fewer or shorter suites.** The comparisons with Python go when Python goes; `test_create` can be split. Neither is part of this.

## Risks

| Risk | What is done |
|---|---|
| A group says that it does not read a file, and it does | R8, the core, and all of them in GitHub |
| A test that passes only sometimes keeps a pass | GitHub runs it again with each publication |
| A pass written by hand | As with today's records: not solved here |
| Main moves with a fault that only GitHub sees | It is corrected and published again; no feature closes until GitHub is green |
