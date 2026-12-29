# Current Session State

Updated on 2026-12-29.

## Active Task
FEAT-024 (`rust-gates`): the 24 phases, the final review and the merge into main are done. It closes when its suites pass on the Linux
computers of GitHub: the owner decided on 2026-12-29 that they run there.

## Next
- FEAT-026 (`suite-passes`), approved on 2026-12-29: a suite that passed is not run again for the same content. Two phases.
- FEAT-025: the switch of the gates to Rust, with `team`. Its spec is not written; it needs the approval of the owner.

## What waits
- FEAT-010 (stable release): T26 to T32 wait for the end of the migration.
- FEAT-022 (`feat/build-live`): phase 1 is built and not joined; the rest waits for `order` in Rust.
- The panel in Rust (`panel-rs/`) is in main, switched off. Its switch is the last step of the migration.

## Rules of now
- Main is published as one commit when it is verified. At most four agents at once, with Codex.

## Next Step
Read the run of GitHub, correct what fails, and close FEAT-024. The record is `progress/impl_rust-gates.md`.
