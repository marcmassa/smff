# Current Session State

Updated on 2026-12-31.

## Active Task
FEAT-029 (`live-talk`), on `feat/live-talk`: phases 1 to 3 are built, phase 4 (the gate) is being built.

## Done
FEAT-028 (`line-detail`) and FEAT-031 (`room`) are in main.

## Blockers
- The page tests of the map hang on the Mac of GitHub; they pass on others. The publication waits for it (pull request 24).
- `.agents/panel/` and the crate `room` are almost at their limits: a change there recovers room first.

## Next Step
1. Find why Chrome hangs on the Mac of GitHub, and publish.
2. FEAT-029: phases 4 to 8.
3. `fix/room-list`: what can be freed goes first; fewer files of Cargo to accept.
4. FEAT-030 (spec: do each step from the chain), FEAT-010 (stable release: its change of text needs the owner's yes), and after it FEAT-017.
