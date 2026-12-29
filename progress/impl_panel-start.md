# Implementation log — panel (FEAT-013), phases 1 to 4

The rest is in `progress/impl_panel.md`.

## Phase 1 — One way to tell an event

### R<n> → test (`tests/test_events.py` unless named; run by `tests/test_telemetry.sh`)
- R10 (in part: the call, not the file) → `test_each_command_tells_its_event_once_and_a_listener_that_fails_changes_no_result`,
  `test_a_listener_that_fails_stops_neither_the_next_one_nor_the_caller`,
  `test_the_log_has_only_the_fields_of_its_event_with_a_value_of_their_kind`,
  `test_every_event_of_the_table_can_be_told_with_the_command`,
  `test_the_options_of_the_command_fill_what_is_sent_and_the_log`
- R12 → `test_each_request_is_the_one_of_before_byte_by_byte`, `test_what_is_for_the_log_only_is_never_sent`;
  `tests/test_telemetry.py`
- R21 (in part) → `tests/test_modules_missing.py` `test_each_command_of_a_missing_module_says_so_and_emit_says_nothing`;
  `tests/test_modules_core.py` `test_the_core_is_within_its_limit`; `tests/test_modules.py`
  `test_core_commands_give_the_same_result_without_insight` (now with `emit`)

### Deviations
- None from the design. Beside its list of files: `optional.py` (a docstring) and `tests/test_telemetry.sh`.

### Decisions
- `events.py` leaves out what the table does not say, so a listener gets `log` already filtered. It is None for an
  event that is not in `KNOWN`: the activity log writes nothing for it.
- `KNOWN` gives each field its allowed values or the name of a kind; `KINDS` says what a kind accepts.
- The feature goes in `log` as `feature`, and is absent when it is not known: `activity.py` writes the null.
- `commit` and `tree` are full object ids. `--log` reads a value by the table and not by its look: an id of digits stays text.
- Without a listener, `emit` says nothing and exits 0 whatever it is given. Since it is of `insight`, a broken catalogue makes the command fail, like the others.
- `telemetry.py` as a program only has `--send`. The usage and the bad name of `emit` now say `events.py` and `emit`.
- `optional.py --report` has no caller until `on-agent` (phase 3); it stays, with its test.

### For the next phases
- The core has 5,681 lines and its limit is 5,900: this phase added 146 of the about 150 of the feature, 45 of them
  the command, which came from `insight`. If the room is short, `KINDS` and `_known` (22) can go to `activity.py`.
- Phase 2: `activity.py` goes in `paths` and `listeners` of `insight`; `test_the_catalogue_says_who_listens` names them.
  The calls that exist already give their `log`. A new call gives `properties=None`, or telemetry sends one more event.
- Phase 2: `since` is a `name` (up to 200 printable characters) until the start time of a process has its form.
- Phase 4: a list over 50 names or 10 pairs, or with one name over 200 characters, is left out whole: cut it first.

## Phase 2 — The activity log

### R<n> → test (`tests/test_activity.py` unless named; both new files run by `tests/test_telemetry.sh`)
- R10 → `test_r10_r12_each_command_writes_its_line_once_and_telemetry_gets_nothing_new` (each call and the two texts of `/spec` and
  `/done`; from the verification tree only the tests), `test_each_verification_says_how_it_ended_also_when_it_raises`,
  `test_each_merge_says_whether_the_main_line_took_it`, `test_the_start_of_a_process_is_in_utc_and_ends_with_it`;
  `tests/test_activity_file.py`: `test_past_the_limit_the_newest_half_stays_and_a_line_cut_short_spoils_no_other`,
  `test_no_line_of_several_processes_is_lost_or_mixed_while_the_file_passes_its_limit`,
  `test_a_log_that_cannot_be_written_changes_no_result_and_is_not_waited_for`,
  `test_a_project_that_turns_it_off_or_whose_manifest_is_broken_has_no_log`,
  `test_the_worktrees_of_a_repository_share_one_private_log_outside_all_of_them`,
  `test_without_git_it_is_in_the_folder_the_framework_keeps_for_itself`; the setting: `tests/test_modules_missing.py`
- R11 (the format; the page and the documents are of other phases) → `test_r10_r11_the_schema_is_the_table_of_the_events`
- R12 → the first test above (the new calls send nothing), and the byte by byte test of phase 1, unchanged

### Deviations
- None from the design. `test_the_commands_are_wired_and_read_only` of `tests/test_work_brief.py` now allows one new file:
  the log that `review-brief` writes, which in a project without git is in `.harness/`.

### Decisions
- The lock is `flock` on the file itself and the cut is made in place: no third file, and another program that keeps the
  file open goes on writing to it. A writer waits 2 s for the lock at most, then its line is lost.
- `merge finished` has the commit of the merge, or that of the branch when they do not merge cleanly. A branch that was
  already in the main line tells nothing; a merge interrupted by a person, neither.
- `since` has the form of `at` (kind `moment`), in UTC, from `ps`.
- `activity: null` or `false` is off, as `optional.py` reads any setting.
- The tests of this repository do not write in its log: they work in temporary folders, and `ListenerTests` replaces
  `activity.receive`. In a verification tree the mark also stops all but `tests finished`.

### For the next phases
- The core has 5,728 lines (limit 5,900). `verify.py` and `work_brief.py` are under 250 bytes from the 20,000 of a file.
- Phases 3 and 10: `activity.enabled(root)` and `activity.folder(root)` are the setting and the place.
- Phase 4: `tests finished` does pass from a verification tree, so a test that tells it needs a temporary folder as root.
- Phase 5: `git_state` has `common_folder`, `repository`, `verification_place` (it ignores `HARNESS_VERIFY_DIR`) and
  `process_start`, which can vary by a second. Read the log under a shared `flock`: it is cut in place.
- Phase 13: `docs/telemetry.md` says nothing of the log yet, nor of `--log` and `--log-only`; the schema has the text.

## Phase 3 — Sub-agents

### What the documents say (read on 2026-12-21, before any code)
- Claude Code 2.1.353, code.claude.com/docs/en/hooks: `SessionStart` (`source`), `SessionEnd` (`reason`), `SubagentStart` and
  `SubagentStop` (`agent_id`, `agent_type`), all with `session_id` and `hook_event_name`. Exit 2 keeps a sub-agent working in
  `SubagentStop` and only shows stderr in the other three; what `SessionStart` prints is added to the context.
- Codex 0.178.0, learn.chatgpt.com/docs/hooks (where developers.openai.com/codex/hooks leads), and the schemas and source of
  its repository at that version: the same four names and fields, so it is rendered. Exit 2 also keeps a sub-agent working;
  text in `SessionStart` and `SubagentStart` goes to the context. `SessionEnd` has 3 s at most. A project's hooks run only
  once the person trusts them with `/hooks`. The notes of October were out of date.

### R<n> → test (`tests/test_agent_events.py` unless named; run by `tests/test_telemetry.sh`)
- R13 → `RecordTests`: what each event writes, no text of the input, 15 broken inputs, no `insight`, a log that is off or
  cannot be written, an input nobody closes, a repeated start, the CLI's own helpers, the name of the CLI, under 150 ms;
  `RenderTests`: with and without `insight`, the rendered commands run by `sh`, a file of the project, drift, `clean`, `check.sh`;
  `tests/test_capability_matrix.py` `test_the_table_says_which_adapters_record_sessions_and_sub_agents`

### Deviations
- `project-detect.py` finds the stack, not the CLIs: that is in `bootstrap-configuration.sh`, which changed instead.
- `on-agent` has one more option, `--agent NAME`: Codex gives its hooks no variable that names it.
- "A repeated start opens nothing": `compact` writes no line; `resume` does, because the session can have ended before. That a
  second start of an open one opens nothing is for the reader, and `activity.json` says so.

### Decisions
- The four CLIs that were not checked are `not-rendered`, not `none`, which says that the CLI has no such event.
- Each rendered command ends in `>/dev/null 2>&1 || true`: the generated file stays when a checkout goes to a version without
  `on-agent`. SMFF knows its `.codex/hooks.json` by the mark in `description`, never by the command, which a person can copy.
- `telemetry.py` loads `urllib` only to send: it takes 35 ms to load. `on-agent` takes 65 ms (median of 40, busy machine).

### For the next phases
- The core still has 5,729 lines: nothing was added to its Python.
- Phase 6: `session` joins a sub-agent to its session, also when another sub-agent started it. `(session, id)` can start again
  after its end (more work), and end twice: the last end counts. In Codex more work gives an end without a start. An end
  without any start is not an agent: with `--agent`, the helpers of Claude Code end with the type of the session.
- R14, R24: no field of either CLI says the feature or the phase; only the 5 minutes of the design join them. A
  command that an agent runs does have its session in `CLAUDE_CODE_SESSION_ID`, and its own thread in `CODEX_THREAD_ID` (the
  `agent_id` of its hooks): with that in `phase checked` and `review started` the join would be exact. It needs a change of spec.
- Not recorded: the `web-fetch` sub-agent of Claude Code, and a session that is killed (no end).
- FEAT-012: `.gitignore` belongs to each project, so one already installed does not ignore `.codex/hooks.json` yet.
- Codex now has `Stop` and `PostToolUse` too: `on-run-end` and `on-edit` could be rendered for it.

## Phase 4 — Test results

### R<n> → test (`tests/test_activity_reports.py`, `…_safe.py` and `…_check.py`; run by `tests/test_telemetry.sh`)
- R17 (what is recorded) → `ContentTests`: a line for each suite of seven tools, the names and nothing else of a report, the
  lists cut, a time that is none, one line for a name; `RunTests`: only the reports of the run, the tree, the setting;
  `LeftOutTests`: not JUnit, over 20 MB, links and pipes, hidden folders, each limit counted; `HostileTests`: 13 files that
  expand, fetch or grow
- R17 (its place in `check.sh`) → `ResultTests`: the same result and `--quiet` output, a run from the cache, without `insight`,
  a reader that has gone; `VerificationTests`: a full verification, with an older report kept in `target/`
- R12 → `test_nothing_of_the_tests_is_sent`; R21 (in part) → `tests/test_modules_missing.py` and `test_modules_install.py`, the
  setting

### Deviations
- `checks/options.sh` changes too: only there is the start of the run known. A project without the setting pays one `grep`, 3
  ms.

### Decisions
- The setting without `insight` fails `check.sh`, as the design makes it a setting of the module (FEAT-011).
- `tests` counts the skipped ones too, as JUnit does: those that ran are `tests` − `skipped`. The numbers come from the tests,
  not from the attributes. A test counts once, by its last try; pytest's second entry, for an error after the test, is the same
  test.
- A suite inside another counts in the outer one. Two of the same name are one line in each run. One without tests has no line.
- A report is of the run if its content is strictly newer than the start, to the nanosecond, and not from the future. In a file
  system with whole seconds, one written in the very second of the start is left out: a lost line is better than one of other
  code.
- `tree` is null too when HEAD was committed after the start. The reports themselves are not a change.
- A test is `classname::name`, without the class when it is the suite. The folders of the project and of the person are taken
  out; a name over 200 characters ends in a hash, so that two tests are not taken for one.
- XML: a document type is refused before its first entity. 20 MB, 100 levels, 2 MB for a tag, 10,000 different names, 5 s to
  search and 5 to read, 5,000 files, 100 lines (first the suites that failed, then the slowest). No link is followed.
- What is left out is said by the plain `check.sh` alone, in its last line; the log has no field for it.

### For the next phases
- The core still has 5,729 lines. `test_reports.py` is not taken as a test: pytest and unittest skip hidden folders. With
  `norecursedirs` changed and a `tests/test_reports.py` of the project, pytest would stop at the two names.
- Phase 7: a line has no mark of its run, but a suite is once in each. Past 100 suites, one can be missing from a run. "Not
  failed in another run" needs care: `failures` stops at 50 names, and a run of some packages only has fewer `tests`.
- Phase 7: nextest and Surefire say which test passed at the second try (`flakyFailure`): it is not recorded, there is no field
  for it.
- Phase 13: `checks.test_reports` and its limits are only in the docstring of `test_reports.py`.
