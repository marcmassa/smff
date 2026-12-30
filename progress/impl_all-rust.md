# Implementation log — all-rust (FEAT-025)

Sessions: phases 1 and 2, one.

## Phase 1 — Tests by zone, by hand

- `rs/gates/src/zones.rs`, the command `zones` (group `gates`), `tests/zones.txt`, `SMFF_ZONES` and `SMFF_ZONES_FROM` in `tests/run-suites.sh`. R14 → `rs/gates/tests/unit/zones.rs`, `tests/bun/zones.test.js`.
- The table of the design leaves out suites that use a file: Python files are tied to each other. So the list has what the imports say: `update*.py`, `install_record.py`, `work_brief.py`, `session_brief.py`, `telemetry.py`, `activity.py`, `digest*.py` and the helpers of many suites are of no zone.
- One zone more, `made`: the pieces in Rust that nobody calls yet. A change there runs ten suites. When a piece has its own suites, its phase gives it a zone.

## Phase 2 — A merge by zones

- `integrate` tells the tip when the merge has `tests/zones.txt`. The result is `zones`: `verify --status` gives 3, `passed` says no, the queue does not repeat it, the activity log says `unknown`, and the run is not kept as full. R15 → `test_a_merge_by_zones…` (`tests/test_integrate.py`), `test_r14_r15_zones` (`tests/test_rs_integrate.review.py`).
- The program that answers is that of the folder where `integrate` runs. It needs `./rs/build.sh` there; one that is older does not know `zones`, and every suite runs.
