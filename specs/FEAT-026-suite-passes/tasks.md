# Tasks — A suite that passed is not run again for the same content

Two phases. Estimated: 8 to 12 sessions of agents, at the 5 for each phase that FEAT-024 cost.

## Phase 1 — Passes by content
- [ ] **T1** — `suite_passes.py`: inputs, digest, record; a suite without a group depends on all (R1, R2, R3, R5)
- [ ] **T2** — `run-suites.sh` uses it, with the core, `SMFF_SUITES=all` and what it says (R4, R6, R7)
- [ ] **T3** — Tests that break it: a file changed during a suite, a cut record, two runs at once, a skipped test, another Python (R3, R5)

## Phase 2 — The groups, proved
- [ ] **T4** — `tests/suites.json` and the check in a copy without the excluded files (R8)
- [ ] **T5** — `release-readiness` asks for a run of all (R7); an exported project is the same (R9)
- [ ] **T6** — Independent review; the five cases of `design.md` measured, and said if they are not as estimated
