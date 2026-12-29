# Design — Checks in two stages, side by side

> Technical decisions to implement FEAT-016. Bounds: `docs/quality-checks.md`, `.agents/lib/check_resources.py`.

## Summary

`quality.py` runs the checks in a loop and `continuous.py` has a second loop for the end of a phase. A new optional module, `pace`,
gives both one planner: it orders the checks in two stages, starts those that fit and prints each result whole. A project that does
not turn it on keeps the loops of today.

The machine has a limit already: the supervisor stops a run whose group uses more than half the cores (four at most) for 15 seconds, or too
much memory. So the unit of the plan is the **core**, not a number of lanes: four checks of one core, or a compiler of two and two
light ones. Nobody raises that limit here. Memory needs no declaration: the most that each check took is remembered.

## Affected Files

| File | Action | Reason |
|---------|--------|-------|
| `.agents/lib/check_plan.py` | create | module `pace`: validates the plan, orders it and runs it (R2–R8, R10, R13) |
| `.agents/lib/quality.py` | modify | `run_check` returns its text and time instead of printing; uses the planner when it is on (R1, R9, R11) |
| `.agents/lib/continuous.py` | modify | the end of a phase starts the planner as a supervised child and adds the light checks (R11) |
| `.agents/lib/check_resources.py` | modify | the supervisor also measures and stops the groups that the planner tells it (R4, R12) |
| `.agents/lib/stacks.py` | modify | a run that was stopped by force leaves no stack (R12) |
| `check.sh`, `.agents/lib/checks/options.sh`, `project.sh` | modify | `--group` (R10) |
| `.agents/schemas/modules.json`, `README.md` | modify | the fifth module and its setting `check_plan.enabled` |
| `docs/quality-checks.md`, `docs/check-plan.md`, `.agents/INSTALL.md` | modify, create | how to use it; when to propose it |
| `tests/test_check_plan.py`, `tests/test_check_plan_stop.py`, `tests/test_check_plan.sh`, `tests/run-suites.sh`, `tests/test_modules.py`, `tests/test_modules_install.py` | create, modify | tests; the last two count the modules |

## Signatures and Structures

```json
"check_plan": {"enabled": true},
"quality_checks": [
  {"id": "web-install", "command": ["..."], "group": "web"},
  {"id": "web-types", "command": ["..."], "group": "web", "needs": ["web-install"]},
  {"id": "api-lint", "command": ["..."], "group": "api", "uses": ["cargo"], "cores": 2},
  {"id": "api-tests", "command": ["runner", "--part", "{part}/{parts}"], "group": "api",
   "heavy": true, "parts": 3, "needs": ["api-lint"]}
]
```

| Member | Kind | When it is absent |
|---|---|---|
| `heavy` | true or false | heavy with a `stack` or only in `full`; light otherwise |
| `cores` | 1 to 64 | 1 |
| `uses` | names of resources, free text | none |
| `needs` | ids of checks | none |
| `parts` | 2 to 16 | not split |
| `group` | a name | belongs to none |

```
plan(checks, times, cores) -> Plan | ValueError       # pure: stages, parts, circles; no clock and no process
run(plan, start, say) -> bool                          # one thread for each running check, one that decides
run_check(...) -> Result(passed, lines, seconds)       # what it prints today, returned
```

`HARNESS_CHECK_CORES_SHARE` gives each command the cores it declared, never more than the limit, so that its own workers can respect them.
`CARGO_BUILD_JOBS` and `RUST_TEST_THREADS` take it when the check declares `cores`, and stay at 2 when it does not. `HARNESS_CHECK_SERIAL=1` runs
one check at a time, to investigate.

The time and the most memory of each check are kept in `.harness/check-times.json`, not versioned. A missing or broken file only loses them.

**Parts.** `{part}` and `{parts}` are replaced first. Each part then has its own result, time and inputs under `<id> i/N`, also with `{affected:...}` or
`{owners:...}`. `needs: [id]` waits for all the parts.

**Checks that SMFF discovers** (a test runner, a linter of infrastructure) cannot declare anything: they go in the light stage, one at a time.

**Without the module** `quality.py` and `continuous.py` keep their loops; they load the planner only through `optional.gate`.

## Algorithm / Flow

```
1. validate the plan of all declared checks (R13), choose those of the run (stage of the work, --group and what it needs)
2. enter one supervised run; the end of a phase takes one of the two shared turns of the machine, the delivery its own, as today
3. for each stage: while something waits or runs
     start, longest first, each check whose needs passed, whose resources are free and whose cores and memory fit
     when one ends: stop what is left of its group, print it whole, write its result and its time, free what it held
4. after a required failure in the light stage: name the heavy checks as not run and end
5. stop the stacks and say the totals
```

Only the thread that decides starts stacks, takes the digest of the inputs (of the files that there are when the check starts, because another check
may have written them) and writes results.

**Who stops what.** Each check has a process group of its own, and the planner stops it when the check ends or exceeds its time, with whatever it left
behind. The planner writes those groups in a file of the supervisor, which is outside all of them: it adds up their cores and memory, and stops them when
a limit is passed or the run is interrupted. The planner then has 20 seconds to stop its stacks; what is left after them, the supervisor stops with the
`sweep` that today cleans after a dead run. No check inherits the lock of the machine. With the plan on, the supervisor allows half a core over the limit, which is what
the planner and the measurement themselves use.

## Error Handling

| Condition | Response |
|-----------|-----------|
| A plan that cannot work | `[FAIL] check plan: <check>: <reason>`, nothing runs, exit 1 |
| A check whose `needs` did not pass | `[FAIL] <id> (required): not run, it needs <other>`; `[SKIP]` when it is optional |
| A heavy check after a light failure | `[SKIP] <id>: not run, the light stage failed`; the run already fails |
| An error inside a thread | the check fails with the text of the error; never a pass |
| The setting is on and the module is missing | the message that `optional.py` gives today, and a failure |
| Interrupted | the groups of the checks are stopped, then the stacks; exit 128 + signal |
| A check that ended well leaves processes behind | they are stopped, and its line says how many |

## Discarded Alternative

**A number of lanes.** Simple to explain, but a compiler and a formatter do not weigh the same: with four lanes, two compilers and a test runner would
pass the limit of cores for 15 seconds and the supervisor would stop good work. **An existing tool (`make -j`, a task runner).** It knows nothing of
stacks, earlier results or the limit, and it would be a dependency. **All checks side by side without asking.** Projects have checks that share
folders and ports without saying so; they would fail now and then, which is worse than slow.

## Risks and Edge Cases

- Two checks share something that nobody declared: they fail only sometimes. `HARNESS_CHECK_SERIAL=1` tells it apart and the documentation says how
  to find it. The module is off until a project turns it on.
- A check uses more cores than it says: the supervisor still stops the run, and its message will name the checks that were running.
- The heavy stage lasts at least as long as its longest check: `parts` shortens it when the project's test runner can split its tests.
- Compilers that lock their build folder gain little from going together: they share a name in `uses`, or are built once in a check that the others need.
- The end of a phase takes a little longer with the light checks; it is less than what the delivery saves, because they are not repeated.
- The first run knows neither times nor memory: it goes in the order declared, and a check without a known memory counts a quarter of the limit.
- Two phases of different projects hold the two shared turns for longer than today; a third one waits up to 120 seconds, as now.

## Open Questions

| # | Question | Proposed |
|---|---|---|
| 1 | Is it on in new projects? | No: the installing agent proposes it when there are four checks or more, and says why |
| 2 | Does a light failure also stop the full verification that runs in the background before merging? | Yes, the same rule everywhere: a commit that fails the light stage has to change anyway |
| 3 | Do heavy checks also start in the background at the end of each phase? | Not now: it loads the machine while people and agents work. It can be tried with editable flows |
| 4 | Which real project is measured in T10? | The one that serves as the pilot, in a copy, never in its folder; the figures go without its name |
