# Current Session State

Updated on 2026-12-30.

## Active Task
FEAT-025 (`all-rust`): all of SMFF in Rust, with one switch at the end. The contracts (phases 13 to 15) are written. Next is phase 1:
tests by zone, so that a change in one part runs the suites of that part.

## What waits
- The owner: the list of the tests of the gates that go (1,022 of 1,118). None is deleted before that answer.
- FEAT-010 (stable release): T26 to T32 wait for the end of the migration, and its change of text for the approval of the owner.
- FEAT-022 (`feat/build-live`): phase 1 is built and not joined; the rest waits for `order` in Rust.

## Rules of now
- Main is published as one commit when it is verified. At most four agents at once, with Codex. No task over 45 minutes.
- New suites and those that pass from Python run with bun.

## Next Step
Phase 1 of `specs/FEAT-025-all-rust/tasks.md`.
