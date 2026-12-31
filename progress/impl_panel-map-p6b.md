# FEAT-027, phase 6: documents (T13)
- R4, R7: `docs/panel.md` (map, `map` keys, agents, movement), `docs/telemetry.md`, `docs/compatibility.md`. No test of their own: `test_docs.sh`.
- The `map` example of `docs/panel.md` was run once through the crate: no problem. `README.md` did not describe the old view: not changed.
- `activity.titles` is a setting of `insight` in `modules.json`. `map` is of no module on purpose: the panel reads it from projects
  where the panel is not installed, and a setting of `panel` would make their checks fail.
- Still open: T4 (no input of the hook recorded from a session), T12, T14, T15.
- `test_rs_panel.sh`: `t52 the functions of the panel…` fails since phase 5 (words of the old page are no longer asked); not of this phase.
