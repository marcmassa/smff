# Gate project creation times

One run of `python3 -B tests/twins.py project all` on macOS, with Python 3.15 and Git 2.98.
The two LFS and two optional failure projects were timed individually after the last changes.
Times include the default Python lock holder where needed. Each measurement ends before
the caller runs its command. Machine load affects these measurements. The filesystem refused
the raw FF byte in `names`. The command reports that refusal on stderr.

| Project | ms | Project | ms | Project | ms |
|---|---:|---|---:|---|---:|
| `bad-check` | 84.1 | `lfs` | 287.2 | `required-light` | 57.7 |
| `blocked` | 85.7 | `lfs-missing` | 128.8 | `resolved` | 160.4 |
| `branch-worktree` | 222.3 | `link` | 1.9 | `review-stale` | 164.7 |
| `broken-worker` | 66.8 | `linked-folder` | 80.5 | `runs` | 65.4 |
| `changed-input` | 64.7 | `linked-root` | 65.9 | `selector-missing` | 56.2 |
| `checks` | 107.8 | `lock-held` | 94.0 | `shallow` | 278.0 |
| `crlf` | 100.3 | `log-link` | 73.9 | `skip-worktree` | 94.8 |
| `dirty-submodule` | 170.3 | `lost` | 173.0 | `spec-edited` | 59.4 |
| `done` | 94.6 | `merged` | 184.7 | `spec_ready` | 57.5 |
| `duplicate` | 80.6 | `moving-main` | 145.6 | `squashed` | 165.2 |
| `empty` | 0.6 | `names` | 73.7 | `stack` | 52.1 |
| `failed-need` | 92.6 | `no-checks` | 94.4 | `stale-state` | 83.1 |
| `fast-forward` | 177.6 | `no-git` | 4.2 | `store-missing` | 64.4 |
| `fifo` | 83.5 | `normal` | 89.3 | `store-other` | 60.8 |
| `full-failure` | 85.6 | `not-json` | 63.1 | `submodule` | 194.6 |
| `git-broken` | 75.5 | `odd-list` | 74.9 | `tasks-edited` | 75.7 |
| `git-names` | 88.0 | `old-queue` | 143.5 | `tool-missing` | 51.8 |
| `hang` | 80.6 | `optional-light` | 53.7 | `tracked` | 63.6 |
| `hook-cut` | 109.1 | `output` | 60.5 | `tree-held` | 84.3 |
| `hook-fail` | 111.4 | `part-ignored` | 53.9 | `turn-held` | 81.2 |
| `hook-mark` | 103.7 | `partial-run` | 61.8 | `two-mains` | 170.3 |
| `ignored` | 73.6 | `parts` | 58.0 | `unreadable` | 56.6 |
| `in_progress` | 101.7 | `pending` | 69.8 | `unsaved` | 109.0 |
| `journal` | 82.5 | `plan-failure` | 84.1 | `update-cut` | 68.9 |
| `kept-run` | 94.2 | `plan-full` | 80.0 | `verified-only` | 118.1 |
| `leftover` | 64.8 | `rebased` | 213.4 | `worktree` | 87.8 |
| `optional-failure` | 64.2 | `plan-optional-failure` | 58.0 | | |
