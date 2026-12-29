# FEAT-015 `changes`: the real trials

## Trials with the yes of the owner — 2026-12-28

- T14: a new project with `factory`, `orders`, `changes` and `program`, and two worktrees. Four orders, all of them passed:

| Agent | Change | Correction of one remark (`--ask`, `--resume`) |
|---|---|---|
| Claude Code | `with_discount`, 2 files, 34 s | only what the remark asked, with its test, 15 s |
| Codex | `shipping`, 2 files, 38 s | the same, 22 s |

- Both were seen with `--diff`, saved with the command that it gave, their remark solved, and let in with the `integrate` of `NEXT`. The second one entered over the first. The tests pass on main.
- What the two CLIs spent is not known: an order does not note it.
- With only remarks not saved, `changes` says `1 change waits to enter main` for `main`, with 0 files. It is true, and not clear.
- T15: `git fetch` in a repository of the owner with 30 branches of the server: 2 s, and `changes` took 2.4 s. Its files and branches stayed as they were. Git has one branch of the server that is not in its main line, and `changes` shows it; the others are not shown. That branch has no pull request open, which T15 asked for: the owner accepted the trial as it is on 2026-12-28. `changes` looks only at branches, and asks nothing about pull requests.
