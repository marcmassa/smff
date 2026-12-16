# Quality checks

Run `./check.sh` from a checkout or exported project. Python 3 and Bash are
required. Each project check reports PASS, FAIL, or SKIP and identifies whether
it is required or optional. Applicable required failures or missing required
tools make the final exit code nonzero. Optional missing tools report SKIP;
optional failing checks report FAIL but do not block. Missing project suites
in an exported consumer are reported separately from passing tests.

Python syntax is compiled in memory without creating bytecode. Virtualenvs,
node_modules, vendor, build artifacts, and Git metadata are excluded. A tests/
directory does not imply pytest. Pytest runs when its configuration is present;
a missing configured pytest module is a required failure. Framework suites use
standard-library unittest and Bash launchers.

Terraform sources require terraform format/validate; tflint is optional. Helm
charts require helm lint. A go.mod requires build/vet/tests. npm build/test run
only when their scripts are declared. Missing required executables block.

Additional checks can be declared in `.agents/agentic.json`:

```json
{
  "quality_checks": [
    {"id": "application-tests", "command": ["python3", "-m", "unittest", "discover"], "required": true},
    {"id": "optional-linter", "command": ["custom-linter"], "required": false}
  ]
}
```

### Stages, inputs and the pass cache

`./check.sh` used to run every check on every call, so its cost grew with the project.
Three optional members keep the cost tied to what changed:

```json
{"id": "unit-tests", "command": ["pytest", "-q", "-m", "not slow"],
 "when": ["phase"], "paths": ["src/**", "tests/**", "pyproject.toml"], "timeout_seconds": 600}
```

| Member | Meaning |
|---|---|
| `when` | Stages that run the check: `edit` (after files change), `phase` (a phase of `tasks.md` is finished), `delivery` (`./check.sh`). Default `["delivery"]` |
| `paths` | Globs of the files the result depends on. While they and the command are unchanged since the check last passed, it is reported as passed without running. `{file}` in the command runs it once per edited file |
| `cache` | `false` for a check whose result depends on something outside `paths` (a network service, the date) |
| `timeout_seconds` | The check fails after this long |
| `worktrees` | `false` runs an `edit` check on edits of the main tree only, not on edits in other git worktrees. For a whole-project check whose first run in a fresh worktree builds everything (a cold `cargo clippy --workspace` took 17 minutes and 1.5 GB). The `phase` checks still run in the worktree |

A check without `paths` always runs, and the run says so. `./check.sh --fresh` ignores what
passed before. Results are kept in `.harness/`, which is not committed. Heavy suites (browser,
end to end) belong in `delivery` with narrow `paths`, or in CI.
Checks run in the directory where the code is; when it holds a `.venv`, its `bin/` comes first
on `PATH` (and the auto-discovered `pytest` uses its `python`), so `python3` means the project's.

Any agent CLI runs the earlier stages the same way: `./.agents/bootstrap.sh on-edit --changed`
after a batch of edits (it also runs the `phase` checks when a phase's tasks are all checked),
and `./.agents/bootstrap.sh phase-checks` directly. Both are silent when all is well and
advisory when not. Claude Code calls `on-edit` by itself through a hook in
`.claude/settings.json`. A file edited in another git worktree of the same repository (features
are built in worktrees) is checked in that worktree, with paths relative to it; files of other
repositories are ignored. A finished phase is checked in the worktree it was built in: the one
whose `tasks.md` was edited or, for the main tree's `tasks.md` (where the spec stays), the only
other worktree edited in the same call, or else the one its work record names or that has the
branch `<feature>` or `…/<feature>` checked out. `./.agents/bootstrap.sh suggest-checks` prints staged checks for the
stack it finds, as a starting point to adapt.

Give each worktree or review copy its own build output. Pointing it at the main tree's (a shared
`CARGO_TARGET_DIR`, for one) lets artefacts that embed their source path, such as test binaries
that read `CARGO_MANIFEST_DIR`, pass as fresh in the main tree while they read the other
checkout's files, and fail there once that checkout is removed.

Commands are argument arrays, executed without a shell from the project root.
Identifiers must be unique. `required` defaults to true. Do not put secrets in
arguments or expect shell expansion. Optional means nonblocking, not hidden.

The `--py-only`, `--ts-only`, and `--go-only` flags select built-in project stack
checks; explicitly declared checks still run. `--spec-only` skips project checks
but retains framework validation and infrastructure suites.

CI uses the same token policy as the pre-commit hook, reading immutable candidate
blobs and attributes. Pull requests compare merge-base to candidate; pushes use
before/after; an initial push explicitly validates the candidate tree. Invalid
revision inputs fail. Existing unchanged oversized files are grandfathered in
normal diffs. Details: [token policy](../.githooks/README.md).

Workflow reference: [GitHub's Python CI guidance](https://docs.github.com/en/actions/tutorials/build-and-test-code/python).
Actual remote runs and required branch checks are distinct from the existence
of a workflow file; no remote CI success is claimed by local test output.

## Context budget

Agents pay for every byte they load at session start, and state files grow
with the project. The session path is therefore two commands:

| Command | Replaces | Output |
|---|---|---|
| `./check.sh --quiet` | `./check.sh` | Warnings and one result line; only the failing sections on failure. Same checks and exit code. |
| `./.agents/bootstrap.sh brief` | Reading `feature_list.json`, `tasks.md`, and `progress/current.md` | About 1 KB: feature counts, the active feature and its next task, features awaiting approval, the live session state. Its size does not grow with closed features. |

The brief also warns when a file exceeds its budget:

| File | Budget | Why |
|---|---|---|
| `AGENTS.md` | 8 KB | Loaded every session |
| `progress/current.md` | 3 KB | Loaded every session; live state only, replaced not appended |
| `progress/handoff.md` | 8 KB | Loaded every session where a project uses it |
| `progress/progress.md`, `history.md`, `decisions.md` | 20 KB | Logs: search or read the tail, never the whole file. Same limit as the staged-file hook |

Override or add budgets (bytes) with an optional `context_budget` object in
`.agents/agentic.json`, for example `{"DESIGN.md": 12000}`.

Implementation logs (`progress/impl_<feature>.md`) have no size budget, since they
grow with each phase and review round; each phase has a write budget instead. A
phase appends one section of at most `impl_log.phase_section_lines` lines
(default 40, [sdd.md §4.1](sdd.md)); the phase checks and `next-phase` report a
phase section over it, one line each, without changing their result. Briefs name
the sections a task needs with their line ranges, computed from the log's
headings when the brief is built, so an agent reads those lines and searches the
rest. Digests of the logs are opt-in: [context-digest.md](context-digest.md).

`./.agents/bootstrap.sh archive-log progress/<file>.md` moves an oversized log
to `progress/archive/<name>-<date>.md` and leaves a stub that points to it.
Nothing is deleted. The staged-file size hook skips Markdown under
`progress/archive/`, so the archive can be committed.

## Gate modules and memory

The standard `check.sh` lists the framework modules in execution order. It validates
them before running any check and exits 2 on a missing or invalid module. Put new
project checks in `quality_checks`. Keep the launcher separate from project logic.
Projects with a customized launcher may use their own scripts under `scripts/check/`.

The staged runner hashes inputs in chunks and writes command output to a temporary
file. Only the diagnostic tail is loaded for a failure. The standard `--quiet` mode
filters a temporary log, so allow space for the output on disk. For Cargo workspaces
the runner defaults `CARGO_BUILD_JOBS` and `RUST_TEST_THREADS` to 2, respecting
existing environment settings. Configure other nested runners in their project.

The template runs `tests/run-suites.sh` with two concurrent suites by default.
Set `HARNESS_CHECK_JOBS` to an integer from 1 to 32 to change this limit.
`HARNESS_CHECK_SERIAL=1` takes precedence. Suites rendering into the project
root always share one lane. Missing and unregistered suites fail the gate.
Exported projects skip these framework suites unless they provide the runner.

### Local resource protection

On POSIX the launcher starts a supervised process group at lower scheduling
priority. File locks under the user's temporary directory admit one delivery
or two concurrent phase commands across installed projects sharing that
directory. Nested checks inherit the session and share the outer budget.
A busy slot waits up to 120 seconds. Unset numerical library thread counts
default to one. Explicit thread settings are preserved.

Each second the supervisor samples the group's summed RSS and CPU percentage
with `ps`. A sample over one quarter of host memory (256 MiB minimum,
3072 MiB maximum) or sustained CPU above half the logical CPUs (one to four
cores) for 15 seconds stops that group with exit 125. It first sends TERM,
then KILL after a short grace period. Set positive integers in
`HARNESS_CHECK_RSS_MIB`, `HARNESS_CHECK_CORES` or `HARNESS_CHECK_WAIT_SECONDS`
to lower a limit. Invalid settings fail before launch.

This is sampled protection. Shared pages may be counted more than once.
Short spikes can pass between samples and `ps` CPU averaging varies by OS.
When the OS denies sampling the supervisor warns and retains the locks and
thread settings. Detached sessions, external daemons and container workloads
need their own limits. Keep Docker CPU and memory quotas in the project's
Compose file. Direct test commands outside the launcher use their own settings.

Generated commands and Claude Code agent files embed their canonical body
(`.agents/commands/<name>.md`, `SUBAGENT.md`) instead of pointing at it, so
invoking a command or a role costs no extra read. The canonical files stay the
source: edit them and re-render; `./check.sh` fails on drift. `/implement` and
`/done` call `./check.sh --quiet`.

A real `./check.sh` run can report its result as an opt-in flow event (`harness checks finished`); it is off unless configured and never changes the result. See `docs/telemetry.md`.
