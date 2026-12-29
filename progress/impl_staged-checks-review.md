# FEAT-016: the independent review (T13)

Commit 300af6f: two majors, four minors. No pass that should not be, in a run by itself; 27 of its 29 faults failed a test and the other two change nothing.
All corrected, each with a test that failed before:

- R12, a run that is stopped and whose output nobody reads, or whose terminal was closed, held the turn of the machine or left its stack: the supervisor
  signals first, and says only what can be said at once → `OutputTests` (`test_check_plan_stop.py`).
- R12, a run with a plan inside a check of a project without one left its checks alive: without a supervisor its checks stay in its group →
  `test_r12_a_run_with_a_plan_inside_a_check_of_a_project_without_one_leaves_nothing`. The tests of a run give it now what a supervisor gives.
- R11, a run wrote all the results that it had read, and brought back a pass that another one had taken away: each writes only what it changed →
  `test_r11_a_run_does_not_bring_back_what_another_one_took_away_meanwhile`, with the plan, and on an edit.
- R13, `cache` and `timeout_seconds` of another kind are refused before anything runs → `test_r13_a_member_outside_its_kind`.
- R10, `--group` with a `check.sh` that the project had changed ran the other sections and said that all was well: the section of the checks ends the run →
  `test_r10_with_a_check_sh_of_before_it_is_also_partial`.
- R8, R12, without `ps` nothing is measured and each check ends 2 s later: the page says it.

Left, and why:
- A member that is not known (`need` for `needs`) is ignored, as everywhere in the manifest: a project may have members of its own.
- `--group a --group b` runs `b`, as any option given twice; the last line says which group it was.
- After a broken pipe the run waits for what it had started, as decided in phase 3. A check without `timeout_seconds` can make that long.
- A project without a plan that runs the full verification with `--fresh` while an edit is checked still writes all its results, as before.
