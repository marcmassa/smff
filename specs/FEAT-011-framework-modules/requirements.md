# Requirements — Framework modules

> Feature FEAT-011 from `feature_list.json`. SMFF exists to couple a factory to any team at the smallest
> possible size, yet every project receives all of it: 180 files, 956 KB, 10,141 lines of Python in
> `.agents/lib`. This feature splits it into a core and optional modules a project selects.
>
> Each requirement is written in strict EARS and is verifiable by at least one specific test.

## Terms

- **Core:** what every project receives: specs, approval, the build loop, project checks, hooks, renderers.
- **Module:** a named set of files outside the core. This feature defines four: `team` (roles, work records,
  evidence, trusted review), `factory` (`verify`, `integrate`, `/fix`), `insight` (telemetry, context digests)
  and `fleet` (updating, releasing and removing the framework in other projects).
- **Selection:** the list `modules` in a project's `.agents/agentic.json`.
- **Framework checkout:** the SMFF repository itself, which always holds every module.

## Requirements

### R1 — A catalogue names every module
- **Pattern:** Ubiquitous
- The framework SHALL declare its modules in `.agents/schemas/modules.json`, each with a one-line purpose, the
  paths it owns, the manifest settings that need it and the bootstrap commands it provides, and every
  exported file SHALL belong to the core or to exactly one module.

### R2 — The core does not depend on a module
- **Pattern:** Ubiquitous
- A Python file of the core SHALL reach a module only through `.agents/lib/optional.py`, and a Python file of a
  module SHALL NOT import a file of another module.

### R3 — A project selects its modules
- **Pattern:** Optional
- WHERE a project's manifest has a `modules` list, the project SHALL receive the core and the modules listed;
  WHERE it has none, it SHALL receive every module, as today. IF the value is not a list of catalogue names
  without repetition, THEN `export`, `update-plan`, `./check.sh` and `workflow-transition` SHALL fail and name
  the valid modules.

### R4 — An export carries only the selection
- **Pattern:** Event
- WHEN `export <dest> --modules <name>[,<name>]` runs, the destination SHALL hold the core and those modules
  only, its manifest SHALL record the selection, and its inventory SHALL list only the files present;
  `--modules none` SHALL export the core alone, and without `--modules` the export SHALL carry every module
  and record no selection.

### R5 — An update follows the selection
- **Pattern:** Event
- WHEN `update-plan` reads a project with a selection, it SHALL treat the files of modules not selected as no
  longer shipped: an installed file unchanged since install SHALL be planned as `remove` and one changed
  locally as `conflict`, both with the reason `module <name> not selected`, and none SHALL be added. WHEN a module is added to the
  selection, the next plan SHALL add its files.

### R6 — A setting whose module is missing fails
- **Pattern:** Unwanted
- IF the manifest holds a setting that needs a module which is not installed, THEN `./check.sh` and every
  `workflow-transition` SHALL fail and name the setting, the module and how to add it. A gate the project
  asked for SHALL NOT be skipped because its module is absent. A module SHALL count as installed only when
  every path the catalogue gives it is present.

### R7 — Without `insight` nothing else changes
- **Pattern:** Optional
- WHERE `insight` is not installed and not configured, every core command SHALL give the same exit status and
  the same result as with it installed and disabled.

### R8 — A command of a missing module says so
- **Pattern:** Unwanted
- IF a bootstrap command of a module that is not installed is run, THEN it SHALL exit 2 with one line naming
  the module and how to add it, except `emit`, which SHALL exit 0 without output as it does when telemetry is
  off. The renderers SHALL skip a slash command whose body belongs to a module that is not installed.

### R9 — The core works alone
- **Pattern:** Ubiquitous
- A project exported with `--modules none` SHALL pass its own `./check.sh`, `brief` and adapter rendering, and
  SHALL take a feature from `pending` to `done` through its spec, approval, build loop and checks. The core's
  command texts and `AGENTS.md` SHALL name a module's command only under the condition that uses it.

### R10 — The core's size is a tested limit
- **Pattern:** Ubiquitous
- The Python files under `.agents/lib` that no module owns SHALL hold at most 5,900 lines in all, and `./check.sh` of
  the framework checkout SHALL fail above that number.

### R11 — With every module selected, behaviour is kept
- **Pattern:** Ubiquitous
- With every module installed, each command and gate SHALL keep its present output and exit status; approvals
  recorded before this feature SHALL stay valid.

## Traceability with Acceptance Criteria

| Acceptance Criterion | Covered by |
|----------------------|--------------|
| A team takes only what it needs, at the smallest size | R1, R3, R4, R10 |
| Leaving something out never weakens a gate in silence | R6, R8 |
| The split is real, not a list of names | R2, R9 |
| Projects that already use SMFF lose nothing | R3, R5, R11 |
| Reports stay optional | R7 |
