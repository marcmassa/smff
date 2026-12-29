# Twins for one command (FEAT-023 R3)

Run `bash tests/test_twins.sh` from the checkout. The suite validates every list in
`tests/twins/cases/`, verifies the kept Python answers for `copy` and replays those of `on-agent`.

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

Every substitution must match exactly once on each side. Optional `after` and `before`
are literal adjacent text. `moment` matches a valid UTC second (YYYY-MM-DDTHH:MM:SSZ),
`pid` the actual child PID and `root` the absolute copy root. Slashes are preserved.
`temp` matches eight lowercase letters, digits or underscores after a required prefix.
Use field `path` with the full prefix and suffix for a temporary filename. A matching
name in stdout still needs its own rule. `index-stat` only applies to `file:project/.git/index`.
It verifies the SHA-1 index (v2 or v3), zeros cached timestamps, device and inode and recomputes
the checksum. All other bytes remain significant. An acceptance must match both exact values
after normalization (null for an absent field). A missing or changed difference fails.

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
