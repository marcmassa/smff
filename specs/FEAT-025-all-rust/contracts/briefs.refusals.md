# Briefs — refusals of its Python and shell

Files of `.agents/lib/`: `S`=`session_brief.py`, `W`=`work_brief.py`, `L`=`build_loop.py`, `C`=`spec_check.py`, `T`=`trace.py`. Rules B1 to B9: `briefs.md`. "E": exit 1 with the reason, as its section 1 says.

## Refusals that stay

| Where | It refuses | Rule |
|---|---|---|
| S:50 | a file that is not valid JSON; named | B2 |
| S:84 | a feature list without its array | B2 |
| S:172 | the manifest is missing: said, the rest goes on | section 4 |
| S:274 | archive of what is not a `.md` directly under `progress/` | B4 |
| S:277 | archive of what is not a regular file | B4 |
| S:280 | `progress/` or its archive is a link | B4 |
| S:309 | any other error of `brief` or `archive-log` | E |
| W:39 | no `feature_list.json` | E |
| W:43 | no feature with that id or name | E |
| W:45 | a blocked feature is not built (also L:61) | B3 |
| W:49 | none or several `in_progress`: pass `--feature-id` | B3 |
| W:57 | no `tasks.md`; says where it looked | E |
| W:134 | every task is checked: no brief | E |
| W:139 | `--phase` matches none or several; lists them | E |
| W:182 | `tasks.md` has no tasks | E |
| W:200, 206 | a requirement or section that is not found: the brief says "stop" | B9 |
| W:293 | no lens with that name; lists them | E |
| W:326 | a copy inside the project or the worktree, or the same folder | B5 |
| W:328 | the folder of the copy is not empty | B5 |
| W:339 | links and special files are not copied. Silent today: say how many | B5, B8 |
| W:375 | a copy with `--workdir` and without `--from` | E |
| W:386 | any other error of the briefs and the copy | E |
| L:71 | `tasks.md` has no tasks | E |
| L:82 | a phase check fails: `fix`, no next phase | B1 |
| C:59 | no `feature_list.json` | E |
| C:98 | another feature is mentioned and has no spec: told, not an error | section 1 |
| C:145 | any other error of `spec-check` and `approvals` | E |
| T:84 | `HEAD` has nothing that the main line lacks: nothing to trace | B7 |
| T:203 | a file over 2 MB is not searched. Silent today: say it | B8 |
| T:283 | the spec defines no `R<n>` | E |
| T:306 | a table written by hand is there: 2, and shows its own | B6 |
| T:313 | the new table would name less than half: 2 | B6 |
| T:349 | any other error of `trace` | E |
| T:352 | a requirement without a test: 1 | section 1 |
| `bootstrap.sh`, `archive-log` | without a file: its usage, 1 | E |

A budget that is not a positive number, of `context_budget` or of the log (`impl_log.py:138`), is not used: the default is. That is not a refusal; it stays, and is said.

## Refusals that go

| Where | It refuses | Why |
|---|---|---|
| `bootstrap.sh` | no Python 3.10 | no Python is left. Without the program: B1 and exit 2 |

## What protects without words

- **Order in `next-phase`:** digest of the log (its failure stops nothing), then checks, then the phase. The checks run only when some phase is complete.
- **The checks run where the code is** (`--workdir`), and are those declared in the main folder.
- **Archive:** a free name is looked for (`-2`, `-3`…). Today a rename and then a new file, without a lock: two at once can take the same name. The new one makes its file only if it does not exist.
- **Traceability:** written in place today, without a lock.
- **Copy:** by default in a new private temporary folder. The names come from Git with `-z`, so any name is safe. Nothing of `.git` is copied. The mark `.harness/review-copy.json` is what keeps the panel from taking the copy for a project.
- **`to finish`** is worked out in a thread with 1 s: `brief` never waits for Git more than that.
- **Texts of the project** (titles, tasks) go to an agent as text of the brief; none is run.
- **Events** are sent after the answer is known, and their failure changes no exit code.
- **Processes:** Git, without a time limit today; the checks, with the limits of the gates.
- **Reading:** links inside the project are followed today when it reads specs and steering. The new one uses the readers of `base`, which follow none out of the project.

## Doubts
1. What `brief` says today with a cut `checks.json` was not run, only read: the readers of the checks turn a damaged file into an empty one.
2. The lines 200, 206 of `W` say "not found: stop" to the agent, and the command ends 0. It is kept so.
