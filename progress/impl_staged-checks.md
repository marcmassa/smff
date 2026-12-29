# Implementation log — staged-checks (FEAT-016)

## Phase 1 — A result that is returned, not printed

### R<n> → test (`tests/test_check_output.py`, run by `tests/test_staged_checks.sh`)
- R1 → `DeliveryTest` (7 tests) and `WhileBuildingTest` (3): whole output, exit code and cache file of a run without the setting. They were
  written first and pass on the code of before (a1d9490) and on this one.
- R9 → `test_r9_it_prints_nothing_and_returns_its_result_its_lines_and_its_seconds`, `test_r9_two_at_once_in_two_threads_keep_their_lines_apart`
- Eighteen breaks of the code, one at a time: seventeen fail a test. The other, the guard for a result without lines in
  `quality.run_check`, changes nothing today: that loop never asks for silence.

### Deviations
- The design has `run_check` in `quality.py`, which had no room. It is in the new `.agents/lib/check_run.py`, and what tells the inputs of a
  check is in `.agents/lib/check_inputs.py`. Both are core.
- `quality.run_check` still exists: it calls the other, prints its lines and returns true or false. The loop of `quality.py` uses it, and so
  does `tests/test_check_memory.py`, which reads what it prints and which this phase could not touch.
- `[INFO] <id>: N affected package(s)` came out before the command ran; now it comes with the rest when the check ends (R9). If the check
  raises an error instead of ending (no free turn of the machine), that line is lost.
- `tests/test_worktree_edits.py`: two tests give a `Result` to `continuous._keep_findings`, which was `_quiet`; they assert the same.

### Decisions
- `Result(passed, lines, seconds)`: `passed` is true for an optional failure, as before; one line in each item, without its end; `seconds`
  is the time of the command alone, without its stack, and 0 when no command ran (earlier result, nothing affected, no executable, no stack).
- `continuous.py` calls `check_run.run_check`; `redirect_stdout` is gone from it.

### For the next phases
- Call `check_run.run_check`, never `quality.run_check`, from a thread. Do not record a time of 0.
- It still starts the stack, works out what changed (`base_of`, `changed_since`) and writes in the `cache` it receives. The design leaves
  stacks and results to the thread that decides: phase 3 has to separate them. `Stacks.environment` has no lock: two threads could start one twice.
- `passed` does not tell an optional failure from a pass, and `needs` asks for "passed": the planner needs to know which it was.
- `check_resources.run` and `Stacks` still warn on stderr, at once and not in `lines`.
- Inside a supervised run a time limit stops only the direct child, not its children (phase 4).

## Phase 2 — The plan

### R<n> → test (`tests/test_check_plan.py` = P, `tests/test_check_plan_runs.py` = Q, run by `tests/test_check_plan.sh`)
- R1 → Q `test_r1_without_the_plan_a_check_with_parts_runs_once`, `test_r1_without_the_plan_its_members_are_not_looked_at`,
  `test_r1_the_setting_without_the_module_fails_and_says_what_it_needs`; `tests/test_modules_missing.py` (the setting in `check.sh`)
- R2 → P `test_r2_the_stage_of_a_check`, `test_r2_the_heavy_stage_waits_for_all_the_light_ones`; R3, R4 → the decision only, P `StepTests`
- R5 → P `test_r5_two_with_one_resource_and_two_discovered_never_together`, `test_r5_a_need_must_have_passed_every_part_of_it`,
  `test_r3_an_optional_check_that_failed_is_no_pass_for_who_needs_it`
- R6 → P `test_r6_a_check_in_parts_is_a_check_for_each`; R7 → P `test_r7_the_longest_first_then_those_without_a_time_as_declared`
- R10 → P `test_r10_a_group_and_what_it_needs`; R13 → P `RefusedTests`, Q `test_r13_a_plan_that_cannot_work_is_refused_before_the_first_check`
- R2, R4, R5, R13 → Q `RandomPlanTests`: 4,000 sets of checks from one seed, three runs of each, against rules written a second time
- 62 breaks of the code, one at a time: 61 fail a test; the other changes nothing (inside `add` the id of a part is its name).

### Decisions
- `Result.succeeded` is new: whether the check itself passed. `passed` stays as it was: whether the run can go on.
- `quality.run_check` is gone: its loop prints the lines of `check_run.run_check`.
- `quality.declared_checks` gives each check with `parts` as 1 of 1, so the end of a phase and an edit have R1 with no change in
  `continuous.py`; `split=True` gives them as written, for the planner. A check without `parts` keeps a literal `{part}`.
- Without the plan the new members are not validated: R1 says that such a run is as before, and R13 is of the plan.
- With it, `quality.py` validates every declared check before its first one, and still runs them one at a time, as declared and in one part.
- `needs` names declared checks only: those that SMFF discovers change with the project and with `--py-only`.
- A `needs` is looked at in the three runs, whichever is running. So a light `delivery` check with `paths`, which R11 adds to the end of a
  phase, cannot need one that is not there, such as an installation without `paths`. It is R13 as written; the message says it.
- Checks without a time go after those with one. A check in parts that names a resource in `uses` runs its parts one after another.
- `pace` is between `factory` and `insight` in the catalogue, away from `panel`. The tests take the names from `NAMES`, in
  `tests/test_modules.py`; at the merge add `panel` there, and a test says which pages still count five.

### For phase 3
- `plan(checks, times, cores, memory, run, group, discovered)`, with `declared_checks(root, split=True)` and `check_resources.budgets()`, which
  gives the memory first. `times`: `{name: {"seconds", "mib"}}`; what is broken in it counts as unknown.
- The loop: `step(plan, running, ended)`; print the `line` of each `not_run` and write `ended[name] = NOT_RUN`; start each of `start` with
  `item.check`; when one ends, `ended[name] = PASSED if result.succeeded else FAILED`; until `ended` has every item. Then `passed(plan, ended)`.
- `HARNESS_CHECK_SERIAL=1` is a plan with `cores=1`. Keep the real limit for the share of cores that a command is told.
- `check_plan.py` has 12 KB of the 20 allowed: put the run in a file of its own, and in the paths of `pace`.
### For phase 5
- The end of a phase does not look at the plan yet. It takes optional checks as required today; `plan` keeps `required` as declared.

## Phase 3 — Running it

### R<n> → test (`tests/test_check_pace.py` = P, `tests/test_check_pace_kept.py` = K, run by `tests/test_check_plan.sh`)
- R3 → P `FailureTests` (9). R4 → P `test_r4_as_many_as_the_cores_and_never_more`, `test_r4_the_memory_of_the_last_time_counts`,
  `test_r4_what_needs_more_than_a_limit_runs_alone`, `test_r4_the_cores_that_a_command_is_told`
- R5 → P `test_r5_never_two_with_one_resource`, `test_r5_a_need_ends_first_and_one_that_failed_stops_who_needs_it`; R6 → P
  `test_r6_the_parts_of_a_check_go_together_and_each_has_its_result`; R7 → P `test_r7_serial_runs_one_at_a_time_the_longest_first`
- R8 → P `test_r8_the_seconds_and_the_totals`, `test_r8_a_supervised_run_is_told_how_long_it_waited`
- R9 → P `test_r9_long_outputs_at_once_are_not_mixed`, K `StackTests`; R11 (only `--full`) and R12 (only what is kept) → K `KeptTests`
- Forty breaks of the code, one at a time: 37 fail a test. The other three change nothing that is seen: `passed` of a check that raised
  an error (the planner reads `succeeded`), the stacks that `quality.py` would also stop, and lines printed one by one by the only thread that prints.

### Decisions
- The run is `.agents/lib/check_pace.py`. `check_run.run_check` is now `prepare`, `execute` and `finish`; only `execute` goes in a thread.
- Python that does not compile counts as a required light failure: no heavy check starts.
- With the plan, `quality.py` started by itself, without `check.sh`, takes one turn for the whole run; if not, each check would take its own.
- `--full` reads no earlier result and keeps its own (R11): the separation made it one argument. One that fails there also loses its earlier
  pass, or the next delivery would say that its inputs did not change since it passed. Without the plan both stay as they were.
- The supervisor tells the wait in `HARNESS_CHECK_WAITED`. When nobody told it, the last line says that it is not known.
- The files of `.harness/` that `quality.py` writes are replaced whole, also without the plan: with one write for each check, a run stopped
  in the middle of one would lose all the results.
- An error that ends the run itself waits for the commands that are running; an interruption does not.
- The seconds are those of the command: the start of a stack is in the total and in its stage, not in the sum one after another.

### Deviations
- The design puts the run in `check_plan.py`; it has a file of its own, as phase 2 asked.
- A failed check also records its seconds (R7 says "the last time it ran"): one that failed at once goes last the next time.

### For phase 4
- `check_pace.most_memory(name)` gives None: put the measurement there. Until then each check counts a quarter of the limit, so never more
  than four at once. The `mib` that the file has is kept.
- `execute` calls `check_resources.run`, which inside a supervised run is a plain `subprocess.run`: that is where the group of each check goes.
- While a stack starts, the thread that decides prints nothing and starts nothing. The checks without a stack start before it.
### For phase 5
- `check_pace.run(root, which, stacks, cache, ...)` takes `phase` as `which`; it has no `group` yet, `check_plan.plan` does. It prints each
  check, also those that pass, and its line ends with the seconds: `continuous._keep_findings` looks for one that ends in `exit 127`.

## Phase 4 — Stopping it

### R<n> → test (`tests/test_check_plan_stop.py` = S, `_interrupted.py` = I, `_limits.py` = L, run by `tests/test_check_plan.sh`, the three at once)
- R4 → L `test_r4_too_many_cores`, `test_r4_too_much_memory`, `test_r4_busy_checks_as_many_as_the_cores_are_not_stopped`,
  `test_r4_the_memory_that_is_kept_is_of_the_whole_group`; R1 → L `test_r1_only_a_project_with_a_plan_has_this_supervisor`
- R12, a check → S `CheckTests` (5: time limit, processes left behind, a run inside a check, the lock); a stack → S `StackTests` (3)
- R12, an interruption → I (11): three signals in three places, `quality.py` alone, what had ended well while a stack started
- R12, by force → S `KilledTests` (2); what is not ours → S `OursTests` (2)
- Twenty-six breaks of the code, one at a time: 24 fail a test; the other two change nothing that is seen (a second signal to the planner; whether
  the check itself counts among what it left). The guard of a group's session was tried with a recorder in place of `killpg`: without it, the
  supervisor would signal every process of the person. Never break `_Session.ours` in a real run.
- Five runs, five more with twelve busy processes, and one with Python 3.9, 3.11 and 3.15 each, on macOS.

### Decisions
- The groups of a run are in one session, that of the supervisor's child, which it does not collect until the end: so the system gives its
  number to nobody else. The supervisor finds every group by its session (`getsid`), also one that nobody wrote down, and asks for it again before
  each signal. No check can be missed, and the file of the supervisor is only for names and order. The planner collects a check after its group.
- Order of a stop: SIGTERM to the planner, which stops its checks (2 s, then by force), and after 3 s the supervisor forces those left; 20 s for the
  stacks; the planner by force; the rest of the session; `sweep(owner=...)` for the stacks of that planner only, each with its own time limit.
- Only the first signal counts; one during the last `sweep` ends it, and the next run does it. A planner whose supervisor is gone stops by itself.
- A run inside a check stays in the group of that check, and does not measure memory. `mib` is the most of the group, measured each second, or
  of its largest process when it ended before that.
- The commands of the stacks are in the session too: a server that `up` leaves there counts for the limits, and is stopped at the end.

### Deviations
- It is all in `.agents/lib/check_groups.py`, of `pace`; `check_resources.run` gives it the run with `supervise`. Without the plan it is not loaded.
- The design has the supervisor stop the groups first. The planner is asked first, so that a check is asked once and its result is not kept.

### What can be left
- A process that makes a session of its own (a daemon, `docker`): nobody can tell it from one of the person. If a stack started it, its `down` stops it.
- With the supervisor and the planner killed by force at once: the checks that ran; the next run stops the stacks, as today.
- A stack whose `down` fails or exceeds its time twice: a `[WARN]` names it, and it is not tried again, as today.
- Not tried: Linux. Without `ps` there, the groups that are written are stopped, and neither the limits nor what a check left are known.
### For phase 5
- `continuous.py` has to give `supervise=check_resources.planned(root)` to `check_resources.run`, or its run is supervised as one without a plan.

## Phase 5 — Along the work

### R<n> → test (`tests/test_check_work.py` = W, `tests/test_check_group.py` = G, run by `tests/test_check_plan.sh`)
- R1 → W `test_r1_a_tool_that_is_not_installed_with_the_plan_and_without_it`, `MissingModuleTests`; G `test_r10_a_project_without_the_plan_fails`;
  the phase without the plan stays in `tests/test_check_output.py`, unchanged
- R10 → G, all of it (10). R11 → W `AlongTests` (7); how strict each check is → W `ReportTests`
- R12, at the end of a phase → W `SupervisedTests` (3). R13 → W `test_r13_a_plan_that_cannot_work_runs_nothing`

### Decisions
- The end of a phase and `--group` are in `.agents/lib/check_work.py`, of `pace`. The planner of a phase is that file as a process; it
  writes each result in a file, and a run whose file does not end by saying that it passed has failed.
- The design does not say how strict a light `delivery` check is in a phase. One of `phase` is required there, as today; one that is there
  only by R11 keeps its own `required`, as the delivery treats it: an optional failure is reported and does not hold the next phase.
- `on-edit` and `phase-checks` say the line with the totals also when all passes (R8). Without the plan they are silent, as before.
- `--group` keeps its passes, so the delivery does not repeat them; with `--fresh` it forgets only the results of its own checks. It goes
  with `--full`, not with `--py-only` and the like. It never prints the result of a delivery, `PASS`, or the event of telemetry.
- The ids of failed checks given to telemetry are the declared ones: a part counts as its check.
- Stacks at the end of a phase are those of the tree where the code is, and the checks those of the main tree, as before.

### Deviations
- Without the plan, a check that fails under `--full` now loses its earlier pass (two lines in `quality.py`). It could happen only with a
  package selector: a plain `--full` without a plan still accepts "inputs unchanged", which R11 changes only with the plan.

### For phase 6
- To document: `--group`, the line of totals, the light checks in a phase, and that `needs` of one with `paths` must also have `paths`.
- In a new worktree there are no times yet: the first run goes as declared, and each check counts a quarter of the memory.

## Phase 6 — A real project and the documents

### R<n> → test, T11 (`tests/test_check_plan_page.py`, run by `tests/test_check_plan.sh`)
- R1 → `ExampleTests` (the example of the page is planned with the real code), `CodeTests` (each member that the code reads is in the page and
  no other; commands, options, variables, messages, limits and the line of totals of a real run), `OtherTextTests`
- R13 → `test_r13_what_a_light_check_with_paths_needs_must_be_in_a_phase_too`, `test_r13_the_values_it_gives_are_those_that_the_code_takes`
- Thirty-two breaks of the page, the other texts and the code, one at a time: 31 fail a test. The other takes `uses` out of one check of the example.

### Decisions
- `docs/check-plan.md` is of `pace` and in the list of `export`. As with the page of `factory`, a project that deletes it no longer has the
  module, and with the setting on its checks fail and name the file. The fixture of `tests/test_check_group.py` copies it too.
- The example was also run in an exported project with stand-ins for its tools: phase, delivery, `--group`, serial, a stop, off again.
- The count of modules was right already. The sizes of an export in `docs/framework-overview.md` are of before this feature: FEAT-013 has them.
- A new member of a check has to go in the table of the page, or a test fails.

The whole table of requirements and tests is in [impl_staged-checks-trace.md](impl_staged-checks-trace.md). The review is in
[impl_staged-checks-review.md](impl_staged-checks-review.md).
