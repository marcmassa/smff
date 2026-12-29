# Twins for one command (FEAT-023 R3)

Run `bash tests/test_twins.sh` from the checkout. The suite validates every list in
`tests/twins/cases/`, verifies the kept Python answers for `copy` and replays those of `on-agent`.
`bash tests/test_twins.parity.sh` asks the same of every project.

## The on-agent hook

It is served by the program since FEAT-023 phase 10, and its Python is gone. The runner builds `smff` with
`--offline --locked`, a private target directory and a temporary Cargo home containing a copy of the locked
crates, and compares it with the answers that the Python left. Each project has a small `insight` catalogue
and the real `activity.py` listener. A missing event fails even if the command exits successfully.

```sh
python3 -B tests/twins.py replay tests/twins/cases/on-agent.json --answers tests/twins/answers/on-agent.json
```

`answers/on_agent/` has the answers for the cases of `tests/test_rs_log.py` and `test_rs_log_safe.py`, one file
for each test: a digest of the input, and what the Python changed. To change a case, or to add one, check out the
commit that added that folder, make the change there and run `SMFF_KEEP=1 bash tests/test_rs_log.sh`.

## At a switch

For other commands pass two argv prefixes. The `copy` example uses a shell script that copies
stdin to stdout and to a file. The CLI uses shell quoting to split each prefix once. Use absolute
paths to programs outside the project. The command runs from the project, so `--root .`
works. Both sides receive the same case arguments and stdin.

```sh
cases=tests/twins/cases/copy.json
answers=tests/twins/answers/copy.json
py='python3 -B -c "import sys,pathlib; data=sys.stdin.buffer.read(); pathlib.Path(\"a.txt\").write_bytes(data); sys.stdout.buffer.write(data)"'
rs="sh -c 'tee a.txt'"

python3 -B tests/twins.py compare "$cases" --python "$py" --rust "$rs"
python3 -B tests/twins.py record "$cases" --python "$py" --rust "$rs" --answers "$answers"
python3 -B tests/twins.py verify "$cases" --python "$py" --rust "$rs" --answers "$answers"
python3 -B tests/twins.py replay "$cases" --rust "$rs" --answers "$answers"
```

* During development use **compare**. Every case must agree, including any exact exceptions below.
* **record** replaces the answers atomically only after the whole list passes. Review the diff.
  Each entry keeps Python's exit, streams and changes from the initial tree. A deletion is null.
  SHA-256 digests bind the list (including rules) and each initial tree. Git version or platform
  differences in initial Git files can therefore require investigation.
* Before deleting the Python command use **verify**. It compares a fresh Python run to the
  saved answers and then compares the program to Python. It never rewrites the file.
* Once Python is gone use **replay** in the command's registered test suite. It checks the
  same inputs and compares the program to the saved answers. The test runner still uses Python.

From a suite under tests, use `import twins` and call
`twins.check(twins.read(cases), python=python_argv, rust=program_argv, mode="verify", answers=answers)`.
For replay omit the Python argv and change the mode. Register each list under `cases/`
in `COMMANDS` in `tests/test_twins.py`. Its pair runs in compare mode until the answer
file exists, then in verify mode. Set its Python prefix to `None` for replay after the switch.

## Cases and comparisons

One JSON file per command. Use the command name as the filename stem. Set `"git": true`
if the command asks Git, directly or indirectly, and `"git": false` otherwise. A true
declaration requires at least one `runs` project. Its clean filter turns `a` into the
tracked `A`. Disabling the filter makes a clean checkout appear dirty.

Give each case a unique name, a kind (`normal`, `broken`, `hostile`, all required across
the list) and a project.
Optional `args` is a string array. `stdin` defaults to empty. Byte strings use UTF-8 with
surrogateescape, so `\udcff` in JSON represents byte FF.

Both commands must exit 0 on each normal case. To specify another expected exit, add
`"expected_exit": {"code": 1, "reason": "The check reports the planted violation."}`
to that case. The declared code applies to both sides, including during replay.

The defaults are `LC_ALL=C`, `TZ=UTC` and umask `0022`. A case may override any of them,
for example `"LC_ALL": "POSIX", "TZ": "UTC+4", "umask": "0077"`. Use three octal digits
with an optional leading zero. The overrides apply to both commands in that case only.

Projects from the panel parity fixtures include `normal`, `no-git`, `empty`, `odd-list`,
`not-json`, `git-broken`, `git-names`, `fifo`, `link`, `log-link` and `runs` (local filter and hooks).

| Additional project | What the command encounters |
|---|---|
| `linked-root` | `project` points to `real project`. Use the argument `{project}` for the absolute path through the link. `PWD` also preserves that spelling. |
| `linked-folder` | `.agents/skills` points to `../shared-skills` with a skill inside. |
| `submodule` | A local child repository with a tracked gitlink and `.gitmodules`. |
| `worktree` | The command runs in the second checkout. Its Git directory belongs to `main` in the same copy. Requires Git with `worktree add --relative-paths`. |
| `names` | NFC and NFD filenames and a raw FF byte. The runner reports any rejected or rewritten spelling on stderr. |
| `unreadable` | A directory with mode `0000`. The observer temporarily restores owner access between commands to copy and inspect its contents. A privileged user may still read it. |

The fixture is built once. Each copy gets its own project, home and temporary folder.
The observer reads the whole tree including ignored files, Git objects, refs, index, config
and logs. It never runs Git on a tree returned by a command. Symlinks keep their literal targets.
Fields include `exit`, `stdout`, `stderr`, `file:project/a.txt`, `mode:project` (octal string),
`link:project/link`, `hardlink:project/a.txt`, `links:project/a.txt` and `type:project/dir`.
The file paths start at the copy root, so `home/.config/x` and `tmp/x` are observed too.

Rules belong to a single case. For example, these two optional arrays can occur in a case.

```json
{
  "normalize": [
    {"field":"file:project/.git/smff/activity.jsonl", "value":"moment", "after":"\"at\": \"",
     "reason":"The listener stamps each event when it appends the line."}
  ],
  "accept": [
    {"field":"stderr", "python":"old wording\n", "rust":"new wording\n",
     "reason":"The new diagnostic names the unsupported option."}
  ]
}
```

A scalar substitution must match once on each side unless it specifies a count. Optional `after` and `before`
are literal adjacent text. `moment` matches a valid UTC second (YYYY-MM-DDTHH:MM:SSZ),
`pid` the actual child PID and `root` the absolute copy root. Slashes are preserved.
`temp` matches eight lowercase letters, digits or underscores after a required prefix.
Use field `path` with the full prefix and suffix for a temporary filename. A matching
name in stdout still needs its own rule. `index-stat` only applies to the fixture indexes listed in `rules.INDEXES`.
It verifies the SHA-1 index (v2 or v3), zeros cached timestamps, device and inode and recomputes
the checksum. All other bytes remain significant. An acceptance must match both exact values
after normalization (null for an absent field). A missing or changed difference fails.

Use `iso-utc` for a valid second with the exact `+00:00` suffix. For a 12-digit
lowercase hex `run-id`, put the literal run key in `after`. With `copies: 2`,
both occurrences must identify the same run. The same run in another field
gets the same token. For `seconds` put the literal seconds key in `after`, or
delimit a duration with `after` and a `before` starting with a space and `s`.
Use `seconds` only for elapsed time. Leave limits such as `timed out after 9 seconds`
literal so a changed deadline fails comparison.
Use `part-order` on stdout with `check` and integer `parts` only for adjacent,
complete part results. The status, exit and remaining text still count.
Omit `part-order` when a failing part prints output. Sorting the result lines
could attach its diagnostic to the wrong part.
For a split check that prints a timeout on failure, `comparison_checks.py`
tests this example against a changed deadline and a misplaced diagnostic.

```json
{"name":"timed part", "normalize":[
  {"field":"stdout", "value":"seconds", "after":"exit 124 (", "before":" s)",
   "reason":"The check reports elapsed time before the timeout diagnostic."}
]}
```

Case `env` maps HARNESS_* or SMFF_ORDER to strings. HARNESS_VERIFY_DIR stays
private. The admission and verification holders default to one second of
gate wait via HARNESS_CHECK_WAIT_SECONDS and HARNESS_VERIFY_WAIT_SECONDS.
The workflow CLI hardcodes 30 seconds. For `lock-held` the default outer
deadline is 35 seconds. A caller probing `safe_fs.workflow_lock` directly
can pass a short timeout to that function instead.

## Limits

Only the final state is compared. The observer does not compare filesystem timestamps
(including mtime), extended attributes, ACLs, ownership or file flags. Bytes in files such
as the Git index remain significant unless a case declares a specific substitution.
The runner fixes locale, time zone and umask as described above. On macOS, if Git is the
system launcher, the runner resolves its selected executable before preparing the projects.

Use trusted command binaries. Each invocation gets a fresh process group and a five-second
limit by default (override with `--timeout`). Elapsed times below that limit are not compared.
A timeout or surviving group member fails the case and kills the group. A process that
leaves the group can escape detection and cleanup.

## Gate projects (FEAT-024, T7)

Use the same `project` name in a twins case for both languages. From a test under
`tests/`, a single command or Rust probe can use the same builder directly.

```python
from twins import projects, observe

with projects.temporary("lfs") as world:
    pid, code, out, err = observe.run(world, ["git", "status", "--porcelain"])
    assert code == 0 and not out
```

From another language, pass the command as individual arguments after `--`.
The driver enters the checkout, forwards both output streams and the exit code,
and removes the world when the command ends. Use an absolute path for an external binary.

```sh
python3 -B tests/twins.py project lfs -- git status --porcelain
python3 -B tests/twins.py project --holder rust --timeout 15 turn-held -- /absolute/path/to/command
python3 -B tests/twins.py project all
```

Without a command the driver [times creation](timings.md). The unit is milliseconds including
the default Python holder for the three occupied locks. The Rust holder builds
once per test process, outside the copies. All projects use the private Git
environment, a fixed author, email and starting second. For custom subprocesses
use `cwd=world / "project"` and `env=observe.environment(world)`. This also
selects `world / "verify"` as the shared verification place within this world.

| Projects | What to ask |
|---|---|
| `lfs`, `lfs-missing` | Compare `HEAD:a.txt` to the checkout. In `lfs`, `integrate feat/one` must expand a second copy of the pointer at `one` in both checkouts. The second world lacks its filter executable. |
| `crlf`, `skip-worktree`, `shallow`, `dirty-submodule`, `no-git` | Look at `a.txt`, the depth-one history from a private local origin, the edit under `child`, or absence of Git. |
| `tracked`, `ignored`, `part-ignored` | Git follows the start, ignores it entirely, or follows just `check.sh`. |
| `update-cut`, `store-missing`, `store-other` | The journal says started with one of two writes applied. The last two have a receipt with its binary gone or a program answering another version. The real launcher runs a version-only stand-in. |
| `checks`, `hang`, `leftover`, `output` | Run the manifest commands. Two pass and one fails, a check blocks, its child outlives it, or it emits 50,000,000 bytes. |
| `stack`, `parts` | The service uses a private marker and an environment variable. Group `suite` has two parts and needs setup from `prep`. |
| `tool-missing`, `bad-check`, `duplicate`, `no-checks` | A required executable is absent, a command is empty, an id is repeated, or there are no declarations. |
| `pending`, `spec_ready`, `in_progress`, `blocked`, `done` | The state of `F-1`, named `one`. |
| `hook-cut`, `hook-fail`, `spec-edited`, `review-stale` | The event is `on_review_start`. The latter two have a changed design or a review one code change behind `feat/one`. |
| `merged`, `fast-forward`, `squashed`, `rebased`, `resolved` | Compare the two original commits on `feat/one` with `main`. In the last, both parents changed `a.txt` and the merge has a third version. |
| `two-mains`, `branch-worktree` | `main` and `master` diverge, or `feat/one` is checked out at `../topic`. |
| `turn-held`, `lock-held`, `tree-held` | An exclusive flock occupies the delivery gate, workflow lock or verification tree. |
| `old-queue`, `moving-main` | A queue contains three successive commits. In the other project integrate `feat/one`. The first verification advances `main` to `next-tip`, and the retry runs without a second advance. |

`twins.check` puts a Rust holder opposite Python and a Python holder opposite Rust.
For a manual driver use `projects.temporary(name, holder="rust")` or
`machine.held(world, name, "python")` on an existing prepared copy. Entering
waits for the holder's acknowledgement. Exiting closes its input and waits for release.

For `hang`, `leftover` and `moving-main`, enter `with machine.Barrier(world) as barrier`
**before** starting the gate with `subprocess.Popen`. Call `barrier.wait()` to get
the PID at the stop. Inspect, kill, or advance the line with
`projects.git(world, "merge", "--ff-only", "next-tip")`. When letting the process
continue, `barrier.release()` waits for acknowledgement. The barrier takes over
the automatic advance. See `gate_checks.py` for the whole sequence and cleanup.
The waiter has a 30-second backstop. Use the gate's own shorter deadline to test timeouts.

### Protection commands

Run `bash tests/test_twins.projects.sh` for the projects and comparisons and
`bash tests/test_twins.protections.sh` for one missing protection at a time
in private Python copies. `protections.TRIALS` gives the project, arguments,
environment, exit and observable result for each command. For either language
call `protections.check(prefixes)` with argv prefixes by gate, or run one
via `protections.ask(world, trial, prefixes[trial.gate])`. See
`mutations.commands(lib, no_pace)` for the Python example. Supply an installation
without the pace module for `quality-no-pace`. The two special test drivers
run a successful partial check through options and result, and attempt a
write after another writer advanced the state. Neither invokes delivery.

| Projects | What changes the answer |
|---|---|
| `selector-missing`, `changed-input`, `full-failure` | Optional selector without pace, outdated cache, failure during a whole check. |
| `failed-need`, `required-light`, `optional-light` | A failed prerequisite or light check controls whether the next check runs. |
| `plan-full`, `broken-worker`, `plan-failure` | A matching kept result, a command that fails to start and a failed whole plan. |
| `optional-failure`, `plan-optional-failure` | With and without a plan, `quality --full` exits zero but must forget the failed optional check's pass. |
| `kept-run`, `partial-run` | End a failed run or request only one group or language. |
| `lost`, `resolved` | One patch disappears, or a hand resolution changes the reviewed work. All six receipt graphs have approvals, a start revision, a review of the tip and kept full runs. |
| `tasks-edited`, `journal`, `stale-state`, `hook-mark` | Changed task text, unfinished transition, concurrent version, or a hook that requires both the pending mark and an available lock. |
| `spec_ready`, `review-stale` | With SMFF_ORDER, approval and waiver must both fail. |
| `verified-only`, `unsaved` | Integration must recheck the tree in the first case and stop before verification in the second. |

Phase 6 owns measurement, CPU and memory limits and the absence of `ps`.
These need the supervisor and controlled samples over time. Phase 12 tests
which session may be signalled using invented process numbers. File fixtures
cannot determine ownership or simulate PID reuse.

## Unseen inputs (FEAT-024, T8)

```python
import unseen

cases = [
    dict(project="not-json", decides=".agents/agentic.json",
         expected_exit=dict(code=1, reason="Invalid manifest")),
    dict(project="no-git"),
]
count = unseen.check(command_argv, cases, limit=512, timeout=5)
```

A twins list can pass its `plan["cases"]` directly. Give each failing case a
nonzero `expected_exit` and a regular project-relative file in `decides`.
The other cases must pass intact. A Python caller can also give `Path` objects
for its own self-contained, link-free trees. Only copies are challenged.
Run once per gate implementation, as a non-root user.

```sh
python3 -B tests/unseen.py --fail not-json .agents/agentic.json --pass no-git --limit 512 -- /absolute/path/to/gate
```

Controls run first. Each failure's deciding file comes first, then every
regular file of every private world, including Git, HOME and verification
records, even when a command only lists or stats a file. Paths are relative
to the checkout. Use `@/verify/queue.json`, `@/verify/verified.json`,
`@/main/.git/HEAD` or `@/home/...` for a file elsewhere in the world.

Each fresh copy gets one fault of four, removing file access, removing
parent directory access, making a sparse file one byte above the caller's
limit, or substituting a FIFO. Default limit 8,000,000 bytes. A timeout,
signal, launch failure or leftover group is a test failure.

Only a passing case may declare `may_unsee`. Map each exact filename to
faults with individual reasons, e.g. `{"a.txt":{"file":"Blocking ignores code."}}`.
The faults are `file`, `folder`, `oversize` and `fifo`. Each declared pair must
actually pass. An unused exception fails, as does naming any case's `decides`
file. Every other mutation must refuse.

**R4 deviation in Python.** Workflow validation accepts a FIFO at
`.agents/agentic.json` because `is_file()` returns false. From Python 3.14
it also accepts an inaccessible parent directory. Rust lists must reject
both faults. Never copy those Python exceptions into a Rust case.

Use `writes` on a case for permitted side effects, for example
`{"progress/work/.workflow.lock":"Workflow leaves its lock file."}`.
Each path needs a reason. A trailing slash declares a whole subtree.
On refusal even these declarations cannot excuse a new or changed pass,
a proof, a feature list write or a change to Git HEAD, packed-refs or refs
in the checkout or its common Git directory. Cache eviction and failed verification
receipts may be declared. The successful intact control may advance state.
See `test_unseen.py` for actual workflow, quality and verification cases.

CLI options `--may-unsee PATH FAULT REASON` (all passing cases) and
`--write PATH REASON` (all cases) can be repeated. Choose the opposite
holder via `--holder rust` or `holder="rust"` when running a Python gate.
macOS rejects flock on a FIFO. When the lock file itself is replaced by a
FIFO there, the holder retains the original inode throughout the challenge.
The observer compares final file identity, mode, size, mtime and ctime.
It also checks the denied permission through an open descriptor. It cannot
see files created and removed entirely within a command.
