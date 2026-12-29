# The check plan: light checks first, several at once

This page belongs to the module `pace`. It is present only when the project has it.
Without a plan, `./check.sh` runs the project checks one at a time, so it lasts as long as all of them added up.
With a plan, the light checks run first and the heavy ones after, several at once in each stage. If a required light
check fails, the heavy stage does not start, so you know early. It is worth it from about four checks.

## Turn it on

In `.agents/agentic.json`, add `check_plan` and describe your checks in `quality_checks`. A complete example:

```json
{
  "check_plan": {"enabled": true},
  "test_stacks": [
    {"id": "database", "up": ["sh", "tools/database.sh", "up"], "down": ["sh", "tools/database.sh", "down"]}
  ],
  "quality_checks": [
    {"id": "web-lint", "command": ["npm", "--prefix", "web", "run", "lint"], "when": ["edit"], "paths": ["web/**"]},
    {"id": "web-install", "command": ["npm", "--prefix", "web", "ci"], "group": "web", "paths": ["web/package-lock.json"]},
    {"id": "web-types", "command": ["npm", "--prefix", "web", "run", "types"], "group": "web",
     "needs": ["web-install"], "paths": ["web/**"]},
    {"id": "api-lint", "command": ["cargo", "clippy", "--workspace"], "group": "api",
     "cores": 2, "uses": ["cargo"], "paths": ["api/**", "Cargo.lock"]},
    {"id": "spelling", "command": ["typos"], "required": false},
    {"id": "web-tests", "command": ["npm", "--prefix", "web", "test", "--", "--shard={part}/{parts}"], "group": "web",
     "heavy": true, "parts": 3, "needs": ["web-install"], "paths": ["web/**"], "timeout_seconds": 900},
    {"id": "api-tests", "command": ["cargo", "test", "--workspace"], "group": "api",
     "cores": 2, "uses": ["cargo"], "stack": "database", "needs": ["api-lint"], "cache": false},
    {"id": "browser", "command": ["npm", "--prefix", "web", "run", "browser"], "when": ["full"]}
  ]
}
```

Only `id` and `command` are obligatory. The plan adds the first six members:

| Member | What to write | Without it |
|---|---|---|
| `heavy` | `true` or `false` | heavy with a `stack` or only in `full`; light otherwise |
| `cores` | how many cores it uses, from 1 to 64 | 1 |
| `needs` | the checks that must pass before it starts | none |
| `uses` | names you invent for what it cannot share: a port, a build folder | none |
| `parts` | from 2 to 16: the command runs that many times, with `{part}` as 1, 2... and `{parts}` as the total | not split |
| `group` | a name, for `--group` | in no group |
| `when` | `edit`, `phase`, `delivery`, `full` | `["delivery"]` |
| `paths` | the files that its result depends on | always runs |
| `cache` | `false` if it also depends on something else | `true` |
| `stack` | the services that it needs, from `test_stacks` | none |
| `required` | `false` if its failure must not block | `true` |
| `timeout_seconds` | it fails after this long | no limit |
| `worktrees` | `false`: on `edit`, only in the main tree | `true` |

[Quality checks](quality-checks.md) explains the last seven. Two checks with a name in common in `uses` never run
together; nor do the parts of one check that has `uses`. For `parts`, your test runner must know how to split its tests.

If the plan cannot work, nothing runs, and `[FAIL] check plan: <check>: <reason>` says why. For example: `needs` in a
circle, a light check that needs a heavy one, or a need that is not in a run where the check is.

## What runs at each moment

| Moment | Command | Checks |
|---|---|---|
| Files change | `./.agents/bootstrap.sh on-edit --changed` | those of `edit`, one at a time, without the plan |
| End of a phase | `./.agents/bootstrap.sh phase-checks` | those of `phase`, and the light ones of `delivery` with `paths` |
| Delivery | `./check.sh` | those of `delivery` |
| Full verification | `./check.sh --full` | those of `delivery` and `full` |
| One part of the project | `./check.sh --group web` | those of `delivery` in that group, and what they need |

- In the example, the end of a phase runs `web-install`, `web-types` and `api-lint`.
- What a light `delivery` check with `paths` needs must be in a phase too: give it `paths`, as `web-install` has, or add
  `phase` to its `when`.
- In a phase, a check of `phase` is always required. An optional `delivery` check that runs there is reported when it
  fails, and does not hold the next phase.
- `--group` is a partial run: it delivers nothing, and says so. Add `--full` for the `full` checks of the group.
- The checks that SMFF finds by itself, such as `pytest`, go in the light stage of `./check.sh`, one at a time.

## What is not repeated

A check with `paths` that passed does not run again in the same working tree: the delivery uses what passed at the end
of a phase. It runs again when its command or one of those files changes, when it failed, with `"cache": false`, with
`--fresh`, and always with `--full`. Files that Git ignores do not count: if you delete `node_modules`, use `--fresh`.

## Read the output

The lines of a check come together when it ends, with its seconds. `[SKIP] <check>: not run, the light stage failed` names
a heavy check that did not start, and `not run, it needs <other>` one whose need did not pass. At the end, one line adds up:

```
[INFO] time of the checks: A s in total, light stage B s, heavy stage C s; before them, D s waiting for the turn on the machine; one after another they add up to E s
```

A against E is what the plan saves. If A is close to the longest check, split that one with `parts`.
`--quiet` hides this line when all passes.

The longest check of the last time starts first. In a new folder no times are known yet, so the first run follows the
order of `quality_checks`. The times are in `.harness/check-times.json`.

## The limits of the machine

A run may use half the cores, four at most, and a quarter of the memory, 3072 MiB at most. `HARNESS_CHECK_CORES` and
`HARNESS_CHECK_RSS_MIB` lower these limits; nothing raises them.

- **Cores.** Checks run together while their `cores` fit. The number is a promise, not a limit: give your tool that many workers.
  The command finds it in `HARNESS_CHECK_CORES_SHARE`; Cargo takes it alone if you declare `cores`.
- **Memory.** SMFF remembers the most that each check took; a new one counts as a quarter of the limit.
  Without `ps` nothing is measured, and each one ends 2 s later.
- A check that needs more than a limit runs alone. If the whole run uses too much memory, or too many cores for 15
  seconds, it is stopped with exit 125, and the message names the checks that were running.

## Stop a run

Press Ctrl-C, or send TERM to `./check.sh`. The checks stop first, then the stacks, which have 20 seconds. What passed is
kept. A check that exceeds its `timeout_seconds` is stopped with all that it started. So is what a check leaves behind.

One thing can stay: a process that made a session of its own, such as a daemon or a container. If a stack started it,
its `down` command must stop it. After a `kill -9`, checks may stay; the next run stops the stacks.

## From a `check.sh` that runs in order

1. Declare each command as a check, in the same order, without a plan. `./check.sh` must pass.
2. Turn the plan on and run `HARNESS_CHECK_SERIAL=1 ./check.sh` twice: still one at a time, but the second time the
   longest go first. What fails then depended on the order.
3. Write in `needs` what must go before, in `uses` what two checks share, and in `cores` what a tool with
   several workers takes.
4. Run `./check.sh` a few times. If a check fails only now and then, and never with `HARNESS_CHECK_SERIAL=1`, it shares
   something with another one: add a name to `uses` in both.
5. Add `paths`, mark the slow ones `heavy`, and split the longest with `parts`.

## Turn it off

Set `"enabled": false`, or take `check_plan` out. The checks run one at a time in the order declared, and the first six
members do nothing: one with `parts` runs once, as part 1 of 1. `--group` then fails.
