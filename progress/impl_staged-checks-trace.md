# FEAT-016: which tests defend each requirement (T12)

From `./.agents/bootstrap.sh trace --feature-id FEAT-016`, which lists every test by its name. The number is how many
tests of the file name the requirement.

| R | Tests, in `tests/` |
|---|---|
| R1 | `test_check_output.py` (10), `test_check_plan_limits.py` (1), `test_check_plan_page.py` (13), `test_check_plan_runs.py` (3), `test_check_work.py` (2) |
| R2 | `test_check_plan.py` (2), `test_check_plan_runs.py` (1) |
| R3 | `test_check_pace.py` (5), `test_check_pace_kept.py` (1), `test_check_plan.py` (3) |
| R4 | `test_check_pace.py` (4), `test_check_pace_kept.py` (2), `test_check_plan.py` (4), `test_check_plan_limits.py` (4), `test_check_plan_runs.py` (1) |
| R5 | `test_check_pace.py` (3), `test_check_pace_kept.py` (1), `test_check_plan.py` (2), `test_check_plan_runs.py` (1) |
| R6 | `test_check_pace.py` (1), `test_check_plan.py` (1) |
| R7 | `test_check_pace.py` (1), `test_check_plan.py` (2) |
| R8 | `test_check_pace.py` (2) |
| R9 | `test_check_output.py` (2), `test_check_pace.py` (1), `test_check_pace_kept.py` (1), `test_check_work.py` (3) |
| R10 | `test_check_group.py` (10), `test_check_plan.py` (1) |
| R11 | `test_check_pace_kept.py` (4), `test_check_plan.py` (1), `test_check_work.py` (11) |
| R12 | `test_check_pace.py` (2), `test_check_pace_kept.py` (1), `test_check_plan_interrupted.py` (11), `test_check_plan_stop.py` (12), `test_check_work.py` (3) |
| R13 | `test_check_plan.py` (6), `test_check_plan_page.py` (2), `test_check_plan_runs.py` (2), `test_check_work.py` (1) |
