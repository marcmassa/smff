# Design — Framework modules

> Technical decisions to implement FEAT-011.

## Summary

A data file assigns each exported file to the core or to one module. A project's manifest lists the modules it
wants. `export` copies as today and one last step drops what was not selected; `update-plan` treats those files
as no longer shipped. The core reaches a module through one small file, `optional.py`, which answers
"not installed" in one of two ways: nothing happens (reports) or the command fails (gates).

## Where the size is today

Measured on `export`, lines of Python under `.agents/lib` and size of all the files involved:

| Part | Lines | Size | Files |
|---|---|---|---|
| core | 5,350 | about 660 KB with docs, adapters and shell | the rest, with `docs/workflow-contract.md` and `work-record.json`, which core commands read |
| `team` | 1,845 | 104 KB | `team_policy`, `evidence`, `ownership`, `handoffs`, `classification`, `provider_review`, `github_api`, `trusted_candidate`, `trusted_verify`, `workflow_io`, `workflow_updates`; `docs/team-policy.md`, `docs/team-policy/`, `docs/trusted-review.md` |
| `factory` | 646 | 30 KB | `verify`, `integrate`; `.agents/commands/fix.md` |
| `insight` | 1,029 | 68 KB | `telemetry`, `digest`, `digest_extract`, `digest_md`, `digest_trace`; `docs/telemetry.md`, `docs/context-digest.md`, `context-digest.json`, `.agents/prompts/digest.md` |
| `fleet` | 1,269 | 92 KB | `update`, `removal`, `release`, `spec_migrate`, `capabilities`; `docs/maintenance.md`, `docs/compatibility.md`, `capabilities.json`, `release-evidence.json` |

No module imports another. The core imports modules in 21 places: 15 into `team`, 5 into `insight`, 1 into
`factory`. Those are the dependencies to cut, plus the shell files that call a module's Python file:
`bootstrap.sh`, `checks/result.sh` and `hook-runner.sh`.

## Affected Files

| File | Action | Reason |
|---------|--------|-------|
| `.agents/schemas/modules.json` | create | the catalogue (R1) |
| `.agents/lib/optional.py` | create | selection, installed modules, the one way from the core to a module (R2, R3, R6, R8) |
| `.agents/lib/spec_text.py` | create | `requirement_ids` and `validate_tasks`, moved from `evidence.py`: the core needs them |
| `.agents/lib/workflow_state.py` | create | reading state and records, and the approval and recovery of projects without a team policy, moved from `workflow_io.py` and `workflow_updates.py` |
| `.agents/lib/workflow_managed.py` | create | the part of `workflow.py`, `workflow_ops.py` and `workflow_check.py` that runs only under a team policy; belongs to `team` |
| `.agents/lib/{workflow,workflow_ops,workflow_check,workflow_cli,approval}.py` | modify | no import of `team`; hand over to `workflow_managed` through `optional.py` |
| `.agents/lib/{evidence,workflow_io,workflow_updates}.py` | modify | lose what moves to the core |
| `.agents/lib/{build_loop,session_brief,work_brief}.py` | modify | `insight` through `optional.py` |
| `check.sh`, `.agents/lib/checks/*.sh` | modify | configuration check before the other checks (R6) |
| `.agents/lib/hook-runner.sh`, `hooks/run-hooks.sh` | modify | the digest refresh runs only with `insight`; the two files are copies and change together (R7) |
| `.agents/bootstrap.sh` | modify | `export --modules` ends with the selection step; the command guard runs before the inventory check (R4, R8) |
| `.agents/adapters/_common/render_core.py` | modify | skip a command whose module is missing; today a missing body becomes "read this file" (R8) |
| `.agents/lib/update.py` | modify | `plan_update` drops from the release the files not selected (R5) |
| `.agents/commands/done.md`, `AGENTS.md` | modify | `verify`, `integrate` and `/fix` named under their condition (R9) |
| `docs/quality-checks.md`, `docs/factory.md` | modify, create | the text on `verify` and `integrate` moves to a file `factory` owns |
| `docs/framework-overview.md`, `docs/framework-customization.md`, `README.md`, `AGENTS.md` | modify | the modules and how to choose them |
| `tests/test_modules.py`, `tests/test_modules_install.py`, `tests/test_modules_core.py`, `tests/test_modules.sh`, `tests/run-suites.sh` | create, modify | tests of R1–R11 |

Tests that import a moved function change their import only. `.github/workflows/trusted-review.yml` calls a `team`
file and does not change: it is not exported.

## Signatures and Structures

```json
{"format_version": 1,
 "modules": {
   "factory": {
     "purpose": "Full verification of each commit in the background, and merges that must pass it",
     "paths": [".agents/lib/verify.py", ".agents/lib/integrate.py", ".agents/commands/fix.md", "docs/factory.md"],
     "settings": ["verification.require_full_before_done"],
     "commands": ["verify", "integrate"]}}}
```

`paths` are exact paths or `folder/`. `settings` are dotted keys of the manifest: `team_policy` and
`team_policy_scenarios` (`team`), `verification.require_full_before_done` (`factory`), `telemetry` and
`context_digest.enabled` (`insight`). A setting counts when its value is not absent, null, false or empty: the
template ships `context_digest` disabled, which needs no module.

```python
# .agents/lib/optional.py — core; standard library only
def catalogue() -> dict
def selection(root) -> list | None        # None: no list, every module; ValueError when malformed
def owner(relative) -> str | None         # module that owns a path; None: core
def installed(module) -> bool             # every path of the module is present
def report(module, name)                  # the Python module, or None when not installed
def gate(module, name)                    # the Python module, or ValueError saying how to add it
def require_configured(root) -> None      # ValueError for a setting whose module is missing (R6)
def main()                                # --command NAME (R8); --select DEST NAMES: last step of export (R4)
```

Bootstrap commands of each module; every other command is core:

| Module | Commands |
|---|---|
| `team` | `workflow-` followed by `init`, `scope-change`, `evidence`, `evidence-remove`, `run-checks`, `review`, `rollback`, `claim`, `reassign`, `handoff`, `resume`, `migrate-session`: those that already refuse to run without a team policy |
| `factory` | `verify`, `integrate` |
| `insight` | `emit`, `digest` |
| `fleet` | `update-*`, `inventory-adopt`, `release-readiness`, `pilot-validate`, `capabilities`, `spec-dirs` |

The message is the same everywhere:
`<what> needs the module 'factory', which is not installed: add it to "modules" in .agents/agentic.json and run update-plan from the SMFF checkout`.

## Algorithm / Flow

```
export     1. validate --modules  2. copy as today  3. delete in the copy the files of modules not selected and
           write "modules" in its manifest  4. create the inventory from the files present
update     1. read the project's selection  2. in plan_update only, drop from the release's files those of
           modules not selected, by the release's catalogue  3. plan as today: a file no longer shipped is
           `remove` when unchanged, `conflict` when changed. Apply, accept and restore work from the plan;
           `inventory-adopt` records the whole release and the next plan drops the rest
transition 1. require_configured  2. no team_policy: the core path, as today
           3. team_policy: gate('team', 'workflow_managed') validates
check.sh   1. require_configured  2. checks as today  3. report('insight', 'telemetry')
```

`report` can stay silent because `require_configured` runs first: a project that configured telemetry or
digests without `insight` fails in `check.sh`. In `brief`, `next-phase` and the run-end hook the same absence is
silent, since they only read reports.

## Error Handling

| Condition | Response |
|-----------|-----------|
| Unknown or repeated module, or `modules` not a list | `ValueError` naming the valid modules; `export` writes nothing |
| `team_policy` set, `team` missing | `check.sh` and transitions fail; the core path never runs instead |
| `verification.require_full_before_done` set, `factory` missing | the same |
| Only some files of a module present | the module counts as not installed; `check.sh` names the missing files |
| Work records exist, `team` missing | the transition fails as today when records exist without an active policy |
| Git hooks still call `verify` after `factory` is removed | they do nothing: the installed line already ignores a failure |

## Discarded Alternative

- **A package per module with its own version.** It needs a resolver and a compatibility matrix for four modules
  that are released together. One repository and one version, with a filter, gives the same size.
- **Deleting files by hand after installing.** The next update reports each one as `conflict: deleted locally`,
  and a gate whose file is gone fails with an import error, not with a reason.
- **Modules as plugins that register themselves.** The core would run code it cannot name. Two explicit calls,
  `report` and `gate`, are enough and can be read in one place.

## Risks and Edge Cases

- **Moving gate code can weaken a gate.** The managed path moves without edits, in its own phase, and its present
  suites (`test_m3`, `test_team_policy`, `test_m1`) run before and after with no change but imports. The closing
  review uses the security lens on that phase.
- **Digest prefixes and the work record format do not change**, so recorded approvals stay valid (R11).
- **Removing a module from a project in use:** the plan lists each removal before anything changes, and
  `update-restore` undoes it.
- **A new file nobody assigns:** the partition test fails until it is in a module or the core's budget takes it.
- **The limit of R10** is a decision to revisit, not a wall: raising it is a one-line change a reviewer sees.
- Out of scope: installing only the adapters of the CLIs in use (102 KB), and choosing lenses or roles.

## Open questions

| # | Question | Proposed default |
|---|---|---|
| Q1 | What does a new project get when nobody chooses? | `export` without `--modules` keeps giving everything; `/init` shows the four modules with one line each and recommends the core plus `factory` |
| Q2 | Is `fleet` offered to projects? | Selectable but not recommended: updates run from the SMFF checkout |
| Q3 | Which modules does the first project select? | `factory` and `insight`; `team` and `fleet` go (3,114 lines). Applied after this feature is done, as a separate step |
| Q4 | The limit of the core | 5,900 lines: today's 5,350, about 300 that move in from `team`, 100 for `optional.py`, and some room |
