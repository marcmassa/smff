# FEAT-024 rust-gates: phases 9 to 15

The first ones are in `impl_rust-gates-first.md`; the live log, the decisions and the sessions, in `impl_rust-gates.md`.

## Phase 9 — Checks: the end of a phase

- T17/T18 → `test_rs_checks_phase{,.more,.review,.mutations}.sh`: 860 random cases, 53 breaks.
- `Judge::home`: the installation that judges a worktree, and has `pace`.

### Differences from Python
- An error: a `tasks.md` cut, unreadable or a link to nothing; a broken work record or `feature_list.json`; a Git that fails; a `run-hooks.sh` that is no file; a worktree of another repository. Python finds nothing, or judges another tree.
- A check without a nonempty text `id` is refused, as in `check.sh`.
- A project in a folder of its repository is checked in that folder of the worktree; a branch without it, exit 1. Python: at the top, 0.
- A hook gets no input and no terminal. In Python it can read.
- `suggest-checks` with a closed folder: a note, and `--tests`.
- No JSON with `--json`: not judged.
- Not noticed: an input written by `mmap` and put back during the command.

**Phase 10:** `on-edit` gives `tasks::workdir` project folders, not tops.

## Phase 10 — Checks: the hook of each edit

- T19, T20. R2, R4, R7, R8, R9 → `test_rs_checks_edit{,.random,.more,.review,.mutations}.sh`; seed 24102019.
- It waits some 2 s for a turn. Then `[SKIP]`, and the file or the phase stays for the next edit.
- An error in another worktree or in a `tasks.md` is a finding, and the rest goes on. Only the Judge of the project stops all.
- It creates `harness-checks-<uid>` (0700) in the temporary folder. If it cannot: `{}` and 0; by hand, 1.

### What FEAT-025 must know
- By hand: 0, also when a check did not run (`[SKIP]`); 2 only if something was found; 1 after an error; 128 + the signal.
  With `--reply-json`: `{}` and 0 always.
- INT, TERM and HUP stop the check, its children and the hooks, and the file stays pending. KILL cannot be covered: what was
  running stays, and the file is not kept.
- The hooks of the project get no input: the event is already read.
- Only `on-edit` checks what is pending. `phase-checks` names it (`[NOTE]`), and `project-checks` says nothing.
- If the program is missing, `bootstrap.sh` itself has to give `{}` and 0: nothing of this runs.

### Differences from Python
- Exit 1, nothing run: another program, a cut update of the project, or a `.harness` that is a file (the Judge cannot look in it).
- A name with half a character is refused, and never checked as another one.
- `{file}` with `[`, `*` or `?` in its name is checked again when it changes.
- Two edits at once keep what each one found. A file that changed during its check, also by a hook, stays pending.
- `HARNESS_CHECK_SESSION` of a process that is gone is refused by name with 1, and 2 in `check-turn` (Python: 143).
- One check: 54 ms (Python 60); in a worktree 96 (72), since the Judge is asked again before each write.

**Phase 13:** a planned phase looks for a free turn first; one taken just then still makes it wait.

## Phase 11 — Pace: the plan

- T21, T22. R2–R4, R8 → `test_rs_pace_plan{,.review}.sh` and `--mutations`. Seed 241122 covers 600 plans and 400 workspaces.
- B–E run more than Python to prevent false passes. Python stays until the switch. Each has a case outside the twins.
- B. Both selectors run all for settings shared at either project or workspace root, including .cargo/, both Clippy names and linked manifest targets.
- C. Affected follows nonmembers because an external dependency can connect members.
- D. Affected follows optional paths a check may enable. If the graph omits a disabled external path, all members run. Cargo never builds nonmember dev-dependencies.
- E. Both run all for target patterns before `--`. A subset may have no matches and fail. Dropping the pattern could skip the check.
- Selectors run all if Cargo is killed (no retry), metadata is incomplete or over 64 MiB, a manifest is unreadable or over 8 MB, or the root manifest changes during selection.
- Simple warns on stderr. Phase 13 must use `pace::prepare` for check warnings. Full and first runs stay quiet. Phase 5's `None` hides the Git cause.
- Phase 12 must forward stops, let the planner reap Cargo's group and clean its session before reaping the leader.
- For the switch (FEAT-025): `docs/quality-checks.md` still tells what Python selects. It has to say then what makes the whole workspace run in Rust.

## Phase 12 — Pace: what is started, ends

- T23, T24. R2, R4, R8 → `test_rs_pace_groups{,.limits,.review}.sh`. Phase 13 calls enter before selection and finish after joining workers, even on a stop. A shell hiding a killed planner gets 2 because its finish is unknown. A failed stack close cannot record success. Check names are optional.
- The lock identifies the supervisor across TMPDIR and SESSION changes. Wrapped planners need a fresh receipt for their session before cleaning peers. Separate receipts keep concurrent finishes independent.
- Planner down has its own group in the run session. This protects a normal stop but lets the supervisor reach a hung down after forcing the planner. A new stop interrupts recovery.
- Cut ps lists fail because totals are unknown. Rust stops background servers to free ports. Each pass shares a second list to verify births. Any live member can prove a recorded group. Without ps, cleanup retries, warns and needs the group leader as proof. New sessions stay out of reach.
- Checks between samples have no peak. Safe wait lacks wait4 usage and another check may own the process peak.

## Phase 14 — Proofs of reviewed code

- R2/R3/R4 → `test_rs_proofs_code{,.random}.sh` (twins, unseen, 240 histories with seed 24142728, 4,000 commits).
- History queries refuse shallow clones and reachable grafts because Git hides original parents. At depth 1, `waiting`, `hidden`, `code HEAD` and `main_line` still answer. Unsafe shallow or graft files stop readers before Git can hang or silently omit history.
- Proofs and kernel `is_ancestor` ignore replacement refs to judge the original objects. Only proofs use that ancestry check in production. Python can follow replacements.
- Proof callers get errors for failed or cut Git answers, unreadable attributes and broken refs because Python can report absent work or a clean checkout. Diagnostic retries use C and keep the original filter result. Option-like revisions are refused to avoid changing the command.
- Branches sharing names with files remain usable because revisions end at `--`. Reflogs omit signatures so local verification cannot obscure commit IDs. Squash and rebase searches skip root patches with no parent to merge onto. Python can crash there.
- Phase 15 still needs `proof_places.lost` for earlier work dropped before the last patch arrived.

## Phase 15 — Proofs: where the work is, and which run passed

- T29/T30, R2–R7. `test_rs_proofs_places{,.review,.random}.sh`, `--mutations`. 210 histories, seed 24152930. Replay with LOSS_STRIPE.
- Phase 16 always passes `since` to `lost` and `behind`. Check `received` first. Two squashes without q can leave no loss and no receipt. Refuse on `why` or any `files`. Give the first reason, all files and the `workflow-review` command with `--revision <main>`.
- Per owner, inspect all merges on either main outside the review. Include partial losses and later edits lost with the feature. Exclude ordinary removals and imported main files. A manual resolution unlike either parent is not named.
- After rebase, an old start may include other work on main. Missing starts also widen attribution. Err on the side of refusal and review the main line to resolve it.
- Errors of `runs` or worktrees mean “could not see”, never “no pass” or “no other place”. Show exit 2 from `end` when it could not revoke a pass. `options.sh` hides it with `|| true`.
- Reject unsafe run stores (8 MB limit). Only matching judge kinds count across programs. Infer legacy kinds from commits. Skip unknown judges and gone or non-commit IDs. Corrupt Git objects stop reading. Broken JSON loses all passes.
- Limits found by the third read (1,205 random histories, no difference with the plain way). Not named: a part on a sub-branch that main also got by fast-forward looks like a commit of main, and a later loss of it is silent. Refused without need: an old start after a rebase, or a main fast-forwarded to the merge of somebody's pull. The way out is the review of main.

## Phase 13 — Pace runs a plan

- T25/T26. R2, R4, R6–R8 → `test_rs_pace_run{,.prior,.review}.sh`. 224 plans against Python, seed 24132526. Phases use the installation’s Judge and a shared checks turn unless empty or already admitted.
- Runs evict before dispatch and merge under the root lock. Selectors advance only unchanged pairs. Only a failed `--full` check removes a concurrent pass and base. A stop names unpublished successes without saving them, so they may run again.
- Planner errors cancel only their own workers so callers can continue. A stop lists unfinished checks in start order and sets the exit code. Any earlier planner error goes to stderr. Supervision errors fail the gate even for optional checks because the result is uncertain.
- Without an enclosing turn, library callers give checks their own groups so descendants cannot outlive cancellation.
- Phase readers verify every part, the file identity and the end mark. Missing, repeated, changed or oversized records (8 MB) cannot certify a phase. A cut at a limit preserves earlier findings and names exit 125. Without a failed id the caller also says exit 1 because it receives a boolean.
