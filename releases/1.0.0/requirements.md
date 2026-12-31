# R1 to R32 of FEAT-010 against real tests

Draft of 2026-12-31 for T30, by an agent. It takes the place of the table of 2026-12-28, whose tests in Python were deleted. It is not the
independent review of T30, and has to be repeated for what changes until the candidate.

**What it is measured against.** The text of `requirements.md` as [amendment-1.0.md](../../specs/FEAT-010-hybrid-team-stable-release/amendment-1.0.md)
left it on 2026-12-31.

**The names.** Each test named here exists: a script took every file and name of the table and looked for a test with exactly that title,
switched on, in that file. None was missing on 2026-12-31. **For this table only `rs-flow` and `docs` were run**, and passed. The last whole run that was
seen is that of GitHub Actions 52967158195, green on Ubuntu and macOS on 2026-12-31, for `a0a60eb2`: an older commit, so not the candidate.

- **Full**: a test looks at what the text asks.
- **Partial**: a test looks at a part, and the last column says what is left.
- **Weak**: there are tests near it, and none looks at what the text asks for.
- **Missing**: the evidence that the text asks for does not exist yet.
- **Retired**: the amendment took it out.

Files without a folder are in `tests/bun/` and end in `.test.js`.

| R | State | Tests | What is manual or not shown |
|---|---|---|---|
| R1 | Retired | - | `profile` is gone |
| R2 | Partial | `setup-first`: `r3 detect says what there is, by both of its names, and writes nothing` | A detection that fails would break this test. No test makes one fail on purpose |
| R3 | Full | `check`: `r3 a fault in each section: all of them are said, each with its line, and it is a failure`<br>`check`: `r7 what fails and what cannot run are the same: the run fails, the pass goes, and the feature does not close` | - |
| R4 | Partial | `check`: `r3 a whole run says each section, is a proof, and a feature closes with it`<br>`rs-pace`: `a_phase_needs_its_parts_and_says_what_was_not_run` | They see PASS, FAIL and SKIP, required and optional, and some reasons. Not each check of `check.sh` with its reason |
| R5 | Partial | `setup-first`: `r3 after an apply check.sh passes, and no text names a role that the project lacks`<br>`setup`: `r3 each CLI gets its files, and the same again changes nothing`<br>`setup-yours`: `s4 clean takes away the other CLIs, and what was changed stays and is told`<br>`update`: `c8 an export keeps the README, adds to .gitignore, and with anything else in the way writes nothing` | Each step is looked at, for the six CLIs. No test takes one project through all of them, from the export to the cleanup |
| R6 | Partial | `zones`: `CI assigns every suite once per platform and starts the longest first`<br>`token-limit`: `a real commit is stopped, and what is deleted is not counted` | Remote: the candidate has no run. No test reads the systems of `ci.yml` |
| R7 | Retired | - | - |
| R8 | Retired | - | - |
| R9 | Full | `rs-flow`: `a_start_without_any_approval: it is refused, and nothing is written`<br>`rs-flow`: `spec_changed_after_approval: it neither starts nor closes until it is approved again`<br>`rs-briefs-phases`: `r7 what nobody approved, or was changed after it, is not built, and the brief says it`<br>`rs-panel-decide`: `r3 a person approves what was read and begins it, in a project of ${name}` | A name is declared, not authenticated |
| R10 | Full | `rs-flow`: `a_waived_review_without_a_reason: it is refused and records nothing`<br>`changes-next`: `r11_waived_and_only_records`<br>`rs-flow-asked`: `an_order_never_decides_and_is_told_before_anything_is_read` | That it was a person is declared, not proved |
| R11 | Full | `rs-flow`: `a_change_of_state_that_skips_a_step: it is refused, and nothing is written`<br>`rs-flow`: `a_start_without_any_approval: it is refused, and nothing is written`<br>`rs-flow`: `closing_needs_each_proof: with one of them missing it is not closed` | - |
| R12 | Full | `rs-flow-asked`: `only_the_text_that_was_read_is_approved`<br>`rs/kernel/tests/unit/approval.rs`: `r3_framed_bytes_and_task_marks` | - |
| R13 | Full | `rs-flow`: `spec_changed_after_approval: it neither starts nor closes until it is approved again`<br>`rs-briefs-phases`: `r7 what nobody approved, or was changed after it, is not built, and the brief says it` | - |
| R14 | Full | `rs-briefs-phases`: `r7 what nobody approved, or was changed after it, is not built, and the brief says it`<br>`rs/kernel/tests/unit/approval.rs`: `r3_framed_bytes_and_task_marks` | - |
| R15 | Retired | - | - |
| R16 | Full | `rs-briefs-review`: `b7 only the tests that the feature added count, before and after its merge`<br>`rs-briefs-review`: `b6 a row whose test is not there any more, is off or is only a text is without a test, and stays` | It says what is missing and stops nothing. Whether a test is good is for the reviewer |
| R17 | Full | `rs-flow`: `closing_needs_each_proof: with one of them missing it is not closed`<br>`rs/kernel/tests/unit/spec_text.rs`: `r3_boxes_and_quotes`<br>`check`: `r7 what fails and what cannot run are the same: the run fails, the pass goes, and the feature does not close`<br>`rs-proofs`: `a_delivery_stays_when_main_changes_later_and_new_work_asks_again` | The rule of unfinished tasks is tested alone. That the transition uses it was seen by hand |
| R18 | Retired | - | - |
| R19 | Retired | - | - |
| R20 | Retired | - | The pilot still has to do a handoff (R30) |
| R21 | Retired | - | - |
| R22 | Weak | `rs-flow-asked`: `a_check_or_a_hook_that_an_order_starts_decides_nothing_either` | The text is in `docs/workflow-contract.md`, "Who is believed". No test reads it. Manual |
| R23 | Full | `entry`: `r3 unknown formats stop before a write, while readers can still inspect the project`<br>`entry`: `r3 version counts inventory states and distinguishes a missing, newer or linked inventory`<br>`update`: `c2 what cannot be known stops the plan` | - |
| R24 | Full | `update`: `c1 c2 a plan tells apart what was changed, is not of SMFF or is a link, and writes nothing` | - |
| R25 | Full | `update-undo`: `c2 c3 c4 an update that is not the one that was read, that cannot begin, or that is not alone changes nothing`<br>`update-undo`: `r11 c6 what the person changed after an update stops its undoing, and is copied when they ask for it`<br>`going`: `r9 r11 it goes with a feature in progress, which is approved, merged and closed here; both doors take it back, and it goes again`<br>`rs/update/tests/unit/write.rs`: `r10_an_update_that_is_killed_at_any_write_can_be_undone_and_done_again` | The pilot updated 22 times and has no recorded `update-restore` |
| R26 | Full | `setup`: `s3 a generated file with an edit is moved aside, and not lost`<br>`setup`: `s5 a command that left the manifest loses its file, and one of the team does not`<br>`setup-yours`: `s4 clean takes away the other CLIs, and what was changed stays and is told`<br>`update`: `c1 c2 a plan tells apart what was changed, is not of SMFF or is a link, and writes nothing`<br>`update-render`: `c1 update-remove takes away only what SMFF put and nobody changed, says what stays, and is undone` | - |
| R27 | Weak | `setup`: `r3 each CLI gets its files, and the same again changes nothing` | No test reads `docs/compatibility.md` any more: it is kept by hand. It was read against what the six renders write on 2026-12-31, and one row was corrected. It has to be read again for the candidate |
| R28 | Partial | `docs`: `each command that a document names exists`<br>`docs`: `each file that a document names is there` | They look at names and links, not at what is true. Six untrue texts that were known were corrected on 2026-12-31. Manual: the documents have to be read before the release |
| R29 | Full | `token-limit`: `20,000 bytes pass and one more does not`<br>`token-limit`: `and no feature goes over the limit, nor hides behind a broken list`<br>`rs-hooks`: `R8 a link becomes an authored file in the index and in CI, with committed attributes only`<br>`rs-hooks`: `R8 generated outputs and individual records are exempt, repeated fields and oversized records are not` | An exception: `feature_list.json` is counted by feature |
| R30 | Missing | - | The report has 4 of 6 exercises and three measures without a figure. [last-sitting.md](last-sitting.md) completes it. Manual: a person who took part reviews it |
| R31 | Missing | - | The list is written in `docs/maintenance.md`, and no line of it is checked for a candidate. Manual, all of it |
| R32 | Missing | - | Manual: the yes of the owner to the exact commit. No command of the help of SMFF tags or publishes, and no test looks at it |

**Count:** 14 full, 5 partial, 2 weak, 3 missing, 8 retired.
