# Gate sections — crate `gates`

The sections of `check.sh`, the size limit before a commit, the runner of project hooks, and `sync-skills`. The project checks, the turn, the proofs and `workflow-check` are in Rust: this piece calls them. Refusals: `gate-sections.refusals.md`.

## 1. Commands
**`./check.sh [--quiet] [--verbose] [--fresh] [--full] [--group NAME] [--spec-only|--py-only|--ts-only|--go-only] [--no-color]`**
- Exit: 0 passed; 1 a check failed; 2 wrong options, or it cannot begin; 125 over its memory or CPU; 128+n a signal.
- Callers: `/done`, `/check`, `INSTALL.md`, create, `verify` (`--full --quiet`), CI, projects. They read the exit and these lines:
  - `[PASS]`, `[FAIL]`, `[ERROR]`, `[WARN]`, `[INFO]`, `[SKIP]`, `[OK]` at the start of what each check says;
  - with `--quiet`: the warnings and `check.sh: PASS (n checks passed)`; or the sections that failed, the warnings and `check.sh: FAIL (run ./check.sh for the full output)`; or `check.sh: PARTIAL, only group NAME (n checks passed)`. A failure with no such line prints all.
- `--group` runs only project checks, without event or reports. With it, or with `--*-only`, the run is no proof. All these options stay.

**`.githooks/pre-commit`** — 0; 1 too large, or cannot look; 2 wrong options, one with an empty value, or no program.
- no options: what is staged. `--base B --candidate C`: from their common commit. `--direct --base B --candidate C`: from B itself. `--initial --candidate C`: all of C. CI uses the three. Git calls it only where a person set `core.hooksPath` (`INSTALL.md`).

**`hooks/run-hooks.sh <event> [--feature-id X] [--feature-name X] [--agent-name X]`** — 0 all well, or none; 1 one failed with `warn`; with `error`, stops with the code of the hook (1 if a signal ended it); 2 no program. Callers: states, `phase-checks`, `on-edit`, `on-run-end`, `/implement`, `/done`, `/check`. `on_check_pass`: only `/check`, after a pass; never `check.sh`.

**`.agents/skills/sync-skills.sh`** — 0, or 1 with nothing changed.

## 2. Files
Reads the manifest: `quality_checks`, `hooks[]` (`event`, `script`, `description`, `on_failure` = `warn` (default)`|error|ignore`, `timeout_seconds`), `steering[]`, `subagents[]`, `target_clis`, `modules`, `skills.registry.{url,ref}`; `feature_list.json`; `specs/`; `.harness/generated.json`; `.gitattributes`.
A hook gets `ROOT_DIR`, `HOOK_EVENT`, and if known `FEATURE_ID`, `FEATURE_NAME`, `AGENT_NAME`. Events: `on_spec_created, on_spec_approved, on_implementation_start, on_implementation_complete, on_review_start, on_review_complete, on_feature_done, on_check_pass, on_code_edit, on_phase_complete, on_run_end`; others work, with a warning.
Writes: nothing of the project, but the skills. At the end of `check.sh`: the proof (`proof-run`), the event `checks finished` and the test results (insight).

Sections, in this order: modules, project, adapters, workflow, progress, agents, infrastructure, hooks, steering, suites (where `tests/run-suites.sh` is), result.

## 3. Safety
- **G1** What cannot be looked at **fails**. No section passes because its tool broke. "Missing" is only what is not there: a broken link, a folder, or what cannot be read fails.
- **G2** All sections run, and all failures are said, also after the first.
- **G3** The proof, the event and the reports never change the result. A run that failed never leaves a pass: in a whole run, the **first failure** takes away the pass of that code, and so do 125 and a crash. If it cannot: E5 of entry.
- **G4** Without the right program, or with a cut update or files of two versions: exit 2 before a kept result is used (R7, D3).
- **G5** A partial run says that it delivers nothing.
- **G6** An authored file has at most 20,000 bytes in a commit. What is generated is said by the `.gitattributes` **that is committed**, never that of the disk. It looks at the index that Git gives (`GIT_INDEX_FILE`). An object that Git does not give, or fewer answers than names: cannot look.
- **G7** A hook is an executable file inside the project, also after its links, and runs as `bash <file>`, whatever its first line. It gets no input, no terminal, and has a time limit (its own, `HOOK_TIMEOUT_SECONDS`, or 300 s); then all that it started is stopped, code 124.
- **G8** Text of the manifest or of a feature goes to a hook as environment, never as code.
- **G9** Skills are replaced only after all is checked. No Git hook, link, tag or submodule of the registry comes in.
- **G10** `check.sh`, the runner and `sync-skills` work on the folder of their own file, and the size limit on that of Git: never on a `ROOT_DIR` of the environment.

## 4. What a person can do
Check the whole or a part, read only failures, look at one commit in CI, run something of theirs at each event, take skills from a pinned registry.

## 5. What changes
| Change | Why |
|---|---|
| `Adapter hygiene`, `--list-orphans` and partial modules: an error counts as a pass today. Then: **failure, 0 → 1** | G1 |
| Adapters of `cursor`, `codex`, `antigravity` alone are not checked today. Then: every CLI that is here. **Drift there, 0 → 1**. None here, as in a new clone: a warning | one list of CLIs |
| Size limit: a link that becomes a file is not looked at today; `--candidate ""` looks at the index and passes. **0 → 1; 0 → 2** | G1 |
| **0 → 1:** a hook outside the project, in its section; a manifest or list that is a broken link; `init --validate` skipped because `bootstrap.sh` is not executable; SMFF without its suites; a skills `ref` that is not text | G1 |
| An unknown format: **1 → 2**. No `bootstrap.sh`: **0 → 2** | R7 |
| A signal to the runner of hooks stops the hook. Today it goes on alone | D2 |
| Python and "missing section" refusals go; the exit is still 2 | no Python, no loose files |
| `python3 .githooks/pre-commit` in a CI file breaks: `update-plan` names it; write `.githooks/pre-commit`. A hook that calls `spec_paths.py`, too: write `specs/$FEATURE_ID-$FEATURE_NAME` | they are no Python |
| `init --validate` no longer speaks of `remove-examples`; examples of roles that are left fail, as today; those of steering and hooks do not | setup |
| `on_run_end`: a digest that needs refreshing is done by the program, before the hooks | same order as today |
| `sync-skills`: puts the new folder beside and swaps, with 120 s of limit | today a cut leaves half |
