# Current Session State

Updated on 2026-12-31.

## Active Task
FEAT-030 (`chain-actions`), on `feat/chain-actions`: Codex builds it, phase by phase.

## Done
FEAT-028 (`line-detail`) and FEAT-031 (`room`) are published (pull request 24). FEAT-029 (`live-talk`) is done.
In main or on their way: the hook that never waits on a pipe, folders with spaces in the panel, the tabs that stay in place, suites that clean what a killed run left.

## Blockers
- None. `.agents/panel/` and the crates `room`, `kernel`, `talk` and `base` are almost at their limits: a change there recovers room first.

## Next Step
1. Publish main; join `fix/codex-join-2` (the cost of Agents, room in `kernel`).
2. FEAT-030 on `feat/chain-actions` (seven phases), FEAT-010 (stable release: its change of text needs the owner's yes), and after it FEAT-017.
