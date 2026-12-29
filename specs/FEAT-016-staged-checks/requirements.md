# Requirements — Checks in two stages, side by side

> Feature FEAT-016 from `feature_list.json`; this spec lives in `specs/FEAT-016-staged-checks/`. Today `quality_checks`
> run one after another, so a delivery lasts as long as all of them added up. This feature runs them in a light stage and
> a heavy one, several at once, without taking more of the machine than a run may use today.
>
> A **run** is one execution of checks: the end of a phase, the delivery or the full verification.

## Requirements

### R1 — Only for a project that asks for it
- **Pattern:** Optional
- WHERE `.agents/agentic.json` has `"check_plan": {"enabled": true}`, the checks of a run SHALL follow R2 to R12. Without it, they
  SHALL run as before, one at a time and in the order they are declared, and a check with `parts` SHALL run once, as part 1 of 1.

### R2 — Two stages
- **Pattern:** Event
- WHEN a run starts, it SHALL run its light checks first and its heavy checks when all the light ones have ended. A check SHALL
  be heavy when it says `"heavy": true`, or when it does not say it and either names a `stack` or belongs only to `full`.

### R3 — A light failure stops before the heavy stage
- **Pattern:** Unwanted
- IF a required light check fails, THEN the run SHALL finish the other light checks, start no heavy check, name each one that was not
  run, and fail. Failures inside one stage SHALL all be reported together.

### R4 — Side by side, within the machine's share
- **Pattern:** State
- WHILE checks of a stage are waiting, the run SHALL start each one whose cores are free. A check SHALL declare how many it
  uses in `cores` (1 when it does not), and the sum of those running SHALL NOT exceed the limit of cores that a run has today, nor
  SHALL the most memory that each one took the last time add up to more than its limit of memory. One that needs more than a limit
  SHALL run alone.

### R5 — What cannot go together does not
- **Pattern:** Ubiquitous
- Two checks that name the same resource in `uses` SHALL NOT run at the same time. A check SHALL start only after every
  check that it names in `needs` and that is part of the run has passed; IF one of them did not pass, THEN it SHALL NOT run and
  SHALL count as failed when it is required.

### R6 — A heavy check in parts
- **Pattern:** Optional
- WHERE a check says `"parts": N`, the run SHALL execute its command N times, replacing `{part}` with 1 to N and `{parts}` with N,
  each as a check of its own named `<id> 1/N`. The check SHALL pass only when all its parts pass.

### R7 — The longest first
- **Pattern:** Event
- WHEN several checks can start, the run SHALL start first the one that took longest the last time it ran on this machine, and those
  without a time in the order they are declared.

### R8 — How long each one took
- **Pattern:** Ubiquitous
- The line of each check that ran SHALL say its seconds, and the end of the run SHALL say its total time, the time of each stage,
  how long it waited for its turn on the machine and what the same checks add up to one after another.

### R9 — Each output whole
- **Pattern:** Ubiquitous
- The lines of a check SHALL be printed together when it ends, never mixed with those of another, with the same words, results
  and exit codes as today.

### R10 — One part of the project
- **Pattern:** Event
- WHEN `./check.sh --group <name>` runs, it SHALL run only the project checks that say that `group` and those they need, without the
  other sections of `check.sh`, and SHALL warn, also with `--quiet`, that it is a partial run which delivers nothing. A group that no
  check says, or a project without the plan, SHALL fail.

### R11 — The light stage goes along with the work
- **Pattern:** Event
- WHEN a phase of `tasks.md` is complete, the run SHALL include, besides the `phase` checks, the light checks of `delivery` that
  declare `paths`. A check that declares `paths` and passed SHALL NOT be repeated at the delivery in the same working tree while its
  command and the files in them are unchanged. The full verification SHALL use no earlier result.

### R12 — It stops clean
- **Pattern:** Unwanted
- IF a run is interrupted, exceeds the limits of the machine or a check exceeds its time, THEN no process and no stack of that run SHALL
  remain, not even one that a check started by itself, and the results of the checks that had ended well, and only those, SHALL be kept.

### R13 — A plan that cannot work is refused
- **Pattern:** Unwanted
- IF a member has a value outside its kind; a `needs` names a check that does not exist or is missing from a run where the other is, forms
  a circle or makes a light check wait for a heavy one; `parts` comes without `{part}` in the command; or `{file}` is in a check that is not
  only for `edit`, THEN every run SHALL fail before its first check and name the check and the reason.

## Traceability with Acceptance Criteria

| Acceptance Criterion | Covered by |
|----------------------|--------------|
| A project without the setting sees no change | R1 |
| Light first, heavy after, a light failure is known early | R2, R3 |
| Several at once without overloading the machine or stopping good work | R4, R5, R12 |
| The heaviest tests can be spread out | R6, R7 |
| It is known where the time goes | R8, R9 |
| Checks by module, and along the work | R10, R11 |
| A mistake in the plan never becomes a pass | R3, R5, R13 |
