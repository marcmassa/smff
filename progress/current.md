# Current Session State

Updated on 2026-12-28.

## Active Task
FEAT-024 (`rust-gates`), on the branch `feat/rust-gates`: the gates in Rust, called by nobody until FEAT-025. The owner decided on
2026-12-28 that the whole migration to Rust goes before 1.0.0.

## Done
- FEAT-015 (`changes`) is in main and done.
- FEAT-024: phases 1 to 7 of 24 are joined in its branch. 8, 11, 14 and 20 are built, and in review or correction.
- Limits that the owner set for it: `kernel` 150,000 bytes, `checks` 200,000. At most four agents at once, with Codex.

## What waits
- FEAT-010 (stable release): what is ready of it is in main. T26 to T32 wait for the end of the migration.
- FEAT-022 (`feat/build-live`): phase 1 is built and not joined; the rest waits for `order` in Rust.
- The panel in Rust (`panel-rs/`) is in main, switched off. Its switch is the last step of the migration.

## Blockers
- None for FEAT-024. The release needs the explicit authorization of the owner, and so does any push.

## Next Step
Join phases 8, 11, 14 and 20 after their second read; then 9, 12, 15 and 21. The record is `progress/impl_rust-gates.md`, in its branch.
