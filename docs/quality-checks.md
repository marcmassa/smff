# Quality checks

Run `./check.sh` from a checkout or exported project. Python 3.10 or later and Bash are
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

Terraform sources require terraform format/validate; tflint is optional. The gateway
runs `helm lint` on each directory under `charts/`. A root `go.mod` requires build/vet/tests. npm build/test run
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
Optional members keep the cost tied to what changed:

```json
{"id": "unit-tests", "command": ["pytest", "-q", "-m", "not slow"],
 "when": ["phase"], "paths": ["src/**", "tests/**", "pyproject.toml"], "timeout_seconds": 600}
```

| Member | Meaning |
|---|---|
| `when` | Stages that run the check: `edit` (after files change), `phase` (a phase of `tasks.md` is finished), `delivery` (`./check.sh`), `full` (`./check.sh --full`). Default `["delivery"]` |
| `paths` | Globs of the files the result depends on. While they and the command are unchanged since the check last passed, it is reported as passed without running. `{file}` in the command runs it once per edited file |
| `cache` | `false` for a check whose result depends on something outside `paths` (a network service, the date) |
| `timeout_seconds` | The check fails after this long |
| `worktrees` | `false` runs an `edit` check on edits of the main tree only, not on edits in other git worktrees. For a whole-project check whose first run in a fresh worktree builds everything (a cold `cargo clippy --workspace` took 17 minutes and 1.5 GB). The `phase` checks still run in the worktree |

A check without `paths` runs every time that its stage comes, and the run says so. `./check.sh --fresh` ignores what
passed before. Results are kept in `.harness/check-cache.json`, which is not committed.

### A plan for the checks

If the project declares `check_plan`, `docs/check-plan.md` says how its checks run: the light ones first and then the heavy
ones, several at once. The plan adds the members `heavy`, `cores`, `needs`, `uses`, `parts` and `group`, and
`./check.sh --group NAME`. It also changes three things of this page: the end of a phase has the light `delivery` checks with
`paths` too, and says how long they took; `--full` uses no earlier result; and `{file}` goes only in a check of `edit` alone.
Without a plan the checks run one at a time, in the order declared.

### The full verification

Heavy suites (the whole workspace, integration against real services, browser and end to
end) go in `full`, not `delivery`. A plain `./check.sh` runs the `delivery` checks and lists
the `full` ones as deferred; `./check.sh --full` runs both, every package selector covering
the whole workspace. The laptop pays for what changed; the full verification runs where and
when it does not get in the way: a local runner (one at a time for each user, at low priority,
in a copy of the commit) or any CI, all calling the same `./check.sh --full`. No part of it
needs a hosted service. A check in both `delivery` and `full` runs for what changed in the
first and for everything in the second.

### Full verification on this machine

If `.agents/lib/verify.py` exists, `./.agents/bootstrap.sh verify [REV]` runs `./check.sh --full` for a commit
in a verification place of its own, and `./.agents/bootstrap.sh integrate BRANCH` merges a branch into `main`
only after that run passed. If `.agents/lib/verify.py` exists, `docs/factory.md` describes both.

### Throwaway service stacks

A check that needs running services (a database, a broker, an object store) names a stack,
and each run gets its own, so runs and worktrees never share state or leave data behind:

```json
"test_stacks": [{"id": "services", "up": ["sh", "tools/test-stack.sh", "up"],
                 "down": ["sh", "tools/test-stack.sh", "down"], "timeout_seconds": 180}],
"quality_checks": [{"id": "integration", "command": ["cargo", "test", "{affected:cargo}", "--test", "infra"],
                    "when": ["delivery", "full"], "stack": "services", "cache": false}]
```

The harness only runs the two commands, so the container tool is the project's choice
(Docker or Podman Compose, a local binary). Both get `HARNESS_STACK_NAME`, unique per run, to
name what they create; `up` waits until the services are ready and prints `NAME=value` lines,
which the checks naming the stack receive in their environment. A stack starts when the first
check naming it is about to run (never for a check that passes from the cache or reaches no
package) and stops when the run ends, also when it fails or is terminated. `up` and `down` run
in a process group of their own: when one outlives its `timeout_seconds` or the run is
interrupted, the whole group is stopped (TERM, then KILL), so a `docker compose up` under a
shell cannot go on creating containers after the stack was stopped. A run killed before
stopping its stack leaves it recorded with its process in the user's check directory, and the
next run of any project stops it. For a cheap stack: data in `tmpfs`, ephemeral host ports
bound to `127.0.0.1`, no named volumes, CPU and memory limits in the Compose file, and `down`
removing volumes.

### Package selectors

A command may hold one selector as a whole argument, so the check runs for the packages a
change reaches instead of the whole workspace. Selectors need the module `pace`, with or without
a plan; in a project without it, a check that names one fails and says how to add the module:

| Selector | Becomes |
|---|---|
| `{affected:cargo}` | `-p <name>` for each workspace package whose files changed and each package that depends on one of them |
| `{owners:cargo}` | `-p <name>` for each workspace package whose files changed |

"Changed" means changed since the check last passed: the files under its `paths` that differ
from the commit and the uncommitted content recorded at that pass, so committing does not
reset it and a failure keeps what is owed. With no earlier pass, a change outside every package
(the root `Cargo.toml`, `Cargo.lock`, a shared schema under `paths`), a different command, or
under `--full`, the selector becomes `--workspace`. When the change reaches no package, the check
passes without running. Cargo refuses a target that no selected package has (`--lib`,
`--test <name>`, `--bin <name>`, `--example <name>`, `--bench <name>`), so such a target is
dropped, and a check left with none of the targets it named passes without running.

Cargo's dependency graph misses files a package reads from another package through
`include_str!` or a symlink. Include those files in `paths` and declare a check
that runs `cargo test --workspace` without a package selector.

```json
{"id": "clippy-on-edit", "command": ["cargo", "clippy", "{owners:cargo}", "--all-targets", "--", "-D", "warnings"],
 "when": ["edit"], "paths": ["**/*.rs", "**/Cargo.toml"]},
{"id": "tests", "command": ["cargo", "test", "{affected:cargo}"],
 "when": ["delivery", "full"], "paths": ["**/*.rs", "**/Cargo.toml", "Cargo.lock"]}
```

Checks run in the directory where the code is; when it holds a `.venv`, its `bin/` comes first
on `PATH` (and the auto-discovered `pytest` uses its `python`), so `python3` means the project's.

Any agent CLI runs the earlier stages the same way: `./.agents/bootstrap.sh on-edit --changed`
after a batch of edits (it also runs the `phase` checks when a phase's tasks are all checked),
and `./.agents/bootstrap.sh phase-checks` directly. Both are advisory, and silent when all is well (with
a check plan, the end of a phase also says how long it took). Claude Code and Antigravity call `on-edit` by themselves, through a
hook in `.claude/settings.json` and `.agents/hooks.json`. A file edited in another git worktree of the same repository (features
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
blobs and attributes. Pull requests compare the merge base to the candidate. Pushes compare before and after;
the first push of a branch, the default branch and the candidate, or the whole candidate tree when there is no other default branch.
Invalid revision inputs fail. Existing unchanged oversized files are grandfathered in
normal diffs. Details: [token policy](../.githooks/README.md).

Workflow reference: [GitHub's Python CI guidance](https://docs.github.com/en/actions/tutorials/build-and-test-code/python).
Actual remote runs and required branch checks are distinct from the existence
of a workflow file; no remote CI success is claimed by local test output.

## Context budget

Agents pay for every byte they load at session start, and state files grow
with the project. Two commands keep that small: `brief` when a session starts, and
`./check.sh --quiet` at delivery or when you ask for it.

| Command | Replaces | Output |
|---|---|---|
| `./check.sh --quiet` | `./check.sh` | Warnings and one result line; only the failing sections on failure. Same checks and exit code. |
| `./.agents/bootstrap.sh brief` | Reading `feature_list.json`, `tasks.md`, and `progress/current.md` | Feature counts, active work and next tasks, specs awaiting approval and up to 2,000 characters of live state. Its size does not grow with closed features. |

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
rest. If the project declares `context_digest`, digests of the logs are kept: see `docs/context-digest.md`.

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

The source of SMFF runs `tests/run-suites.sh` with four concurrent suites by default, or half
the logical CPUs when that is fewer. Each lane takes the next suite nobody took; the
ones in `SLOW_SUITES` go first, so keep there those that take longest. Set `HARNESS_CHECK_JOBS` to an integer from 1 to 32 to change this limit.
`HARNESS_CHECK_SERIAL=1` takes precedence. Suites rendering into the project
root always share one lane. Missing and unregistered suites fail the gate.
Exported projects skip these framework suites unless they provide the runner.
`HARNESS_CHECK_PART=2/4` runs the second of four parts, as CI does; all the parts together run every suite.

### Local resource protection

On POSIX the launcher starts a supervised process group at lower scheduling
priority. File locks under the user's temporary directory admit one delivery
or two concurrent phase commands across installed projects sharing that
directory, and, in a pool of its own, one full verification. Nested checks inherit the session and share the outer budget.
A busy delivery or phase slot waits up to 120 seconds. Unset numerical library thread counts
default to one. Explicit thread settings are preserved.

Each second the supervisor samples the group's summed RSS and CPU percentage
with `ps`. A sample over one quarter of host memory (256 MiB minimum,
3072 MiB maximum) or sustained CPU above half the logical CPUs (one to four
cores) for 15 seconds stops that group with exit 125. It first sends TERM,
then KILL after a short grace period. Set positive integers in
`HARNESS_CHECK_RSS_MIB`, `HARNESS_CHECK_CORES` or `HARNESS_CHECK_WAIT_SECONDS`
to lower a limit. The wait for a slot is at most 120 seconds in the `checks` pool and six hours
in the pool of the full verification, which runs in the background and only has to wait its turn
(it waits that long by default: one runs at a time across all projects). Invalid settings fail before launch.

This is sampled protection. Shared pages may be counted more than once.
Short spikes can pass between samples and `ps` CPU averaging varies by OS.
When the OS denies sampling the supervisor warns and retains the locks and
thread settings. Detached sessions, external daemons and container workloads
need their own limits. Keep Docker CPU and memory quotas in the project's
Compose file. Direct test commands outside the launcher use their own settings.

Generated commands and Claude Code agent files embed their canonical body
(`.agents/commands/<name>.md`, `SUBAGENT.md`) instead of pointing at it, so
invoking a command or a role costs no extra read. The canonical files stay the
source: edit them and re-render; `./check.sh` fails on drift. `/done` calls
`./check.sh --quiet`; `/implement` runs only the tests of what changed.

A real `./check.sh` run can report its result as an opt-in flow event (`harness checks finished`); it is off unless configured and never changes the result. If the project declares `telemetry`, see `docs/telemetry.md`.
