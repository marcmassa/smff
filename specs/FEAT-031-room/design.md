# Design — What the agents take up, and how to free it

> Technical decisions of FEAT-031.

## Summary

A command, `room`, measures the working copies of a repository and takes away those that are not needed. The panel shows it in the view Agents,
with what each session uses, and asks for the same command.

## Affected Files

| File | Action | Reason |
|---|---|---|
| `rs/room/` | create | the copies, their size, what can go, the processes (R2 to R5, R7) |
| `rs/log/`, `.agents/bootstrap.sh` | modify | the process of a session, in `processes.jsonl` beside the log: the launcher gives its `$PPID`, and the hook goes up with one `ps` to the CLI, within its time; else it notes nothing (R2) |
| `rs/panel/src/`, `.agents/schemas/modules.json` | modify | `/room`; one action for each copy, `room-free` and `room-builds`, of 15 minutes, by the common queue, refused inside an order; what is open in each copy, which `open.rs` knows; the module and its folder in `build.rs` (R3, R4, R8) |
| `.agents/room/` | create | the resources and their texts |
| `.agents/panel/{agents,text-now}.js` | modify | the states with their number, and the place of the resources (R1) |
| `docs/room.md`, `docs/panel.md`, `docs/telemetry.md` | create, modify | what is new |

## What can go

A copy goes when all of this is true. Each reason to stay has a word, and what cannot be known is `unknown`, and stays:

1. `git worktree list` has it, it is not the first one, is not locked, has no submodules, and its folder is there and is no link.
2. `git status --porcelain --untracked-files=all --ignore-submodules=none` says nothing, `git ls-files -v` marks no file as assumed or skipped, and no merge, rebase or bisect is open.
3. Its commit, and each one of its own `logs/HEAD`, `ORIG_HEAD` and `refs/worktree/`, is in a branch, a tag or a branch of the server; else `only-here`, with those commits.
4. No other working copy and no `.git`, file or folder, is inside it at any depth, also in what Git ignores.
5. No session without an end of the last 12 hours, open order, verification nor update is in it. The log keeps only the last name of a folder: with two of one name, both stay.
6. No process of this account has its folder in it: `lsof -a -u <user> -d cwd -Fpn`, or `/proc/*/cwd` on Linux.
7. Nothing in it nor in its folder of Git changed in the last 60 minutes.
8. It is not the place of verifications (`kernel::git_state::in_verification_tree`), nor does its `queue.json` name it.

First its builds go, then all is looked at again, and then `git worktree remove`, without `--force`, at once. The lock of the orders of the repository (`Orders::lock`) is held
meanwhile. A folder that Git no longer lists is named and is never deleted.

**Of builds** are folders that Git ignores, are no link, hold no file that Git follows and no `.git`, and are: `target` with `CACHEDIR.TAG`; `node_modules`, `dist`, `build` or
`.next` with a `package.json` beside; `.venv` with `pyvenv.cfg`; `__pycache__`. To take away only the builds is allowed in the main folder too, and with changes that are not
committed, but not with 5 or 6, nor what holds the program that runs. The rest that Git ignores is all in the list; the page shows 50 and opens the others. In a
terminal, a copy with any needs `--with-ignored`.

## Signatures and Structures

```
room [--root P] [--json]                          the copies, and why each one stays
room --free <copy> --shown <digest>               takes one away
room --builds <copy> --shown <digest>             only what its builds left
{ "copies": [{ "path", "branch", "size", "builds", "joined", "changes", "ignored": [names], "more", "stays": word | null, "only": [commits], "digest" }] }
GET /room?project=<root>  ->  the same, as it is known, and "sessions": [{ "session", "cpu", "memory", "processes" }]
processes.jsonl           { at, session, pid, started }   0600, 14 days, never in the log
```

Each copy has its digest: the path, the commit, what is not committed, and the names, sizes and times of what is ignored.

## Algorithm / Flow

1. The person opens the resources. The server starts to measure one project at `nice` 19; the page asks each 2 seconds until all is there.
2. They pick copies. The page shows the list, what would be lost and how much is freed; they confirm, by the way of the actions of FEAT-014.
3. `room` looks at each copy again, takes it away or says why it stays, and ends with what was freed.
4. While the view is open, `ps` is asked once each 3 seconds for all the sessions; the start of a process has to be the one noted. A process with several
   sessions says that it is shared.

## Error Handling

| Condition | Response |
|---|---|
| A folder that cannot be read | its size is said to be at least the one that is known |
| A copy that is half taken away | it is named, with what is left, and the rest goes on |
| A file that two copies share (a hard link) | it counts once, in the total |
| No `insight` in the project | the sessions are not known; 6 and 7 decide, and without them all stay |
| An action is cut by its time | it says what went and what is left |

## Alternatives discarded

- **To clean by itself on each merge:** it would be the first thing of SMFF that deletes without being asked (Q1).
- **The memory of each sub-agent:** they share one process; any number would be invented.
- **To delete the branches too:** they take almost nothing, and are the way back.

## Risks

- To measure many GB takes time and disk: hence the low priority, one at a time, and only when it is looked at.
- What Git ignores may matter, such as a file of keys: it is named before, and the copy is not picked by default.
