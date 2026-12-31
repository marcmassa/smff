# FEAT-027, phase 2: the title of a sub-agent

R7 → `tests/bun/rs-titles.test.js` (8 tests, all named `r7 …`; run by `tests/test_rs_on_agent.sh`) and `rs/log/tests/unit/titles.rs`
(`r7_a_title_of_15_days_ago_is_not_given_and_the_next_write_takes_it_away`, `r7_the_titles_never_pass_their_size_and_the_newest_stay`).

- **T4 is open in one point.** `design.md` asks for an input of the hook recorded by a real session. There is none: this phase could start no
  CLI nor read sessions. The fields come from the documentation and from the names seen in the result of the tool in real sessions; the
  README of the adapter says so. To close it: render the adapter, start one sub-agent, and see its line in `.git/smff/titles.jsonl` with
  the `session` and `id` of its `agent started`. All the rest of T4 is done.
- The hook goes by `on-agent`, but not by `emit`: no listener hears it. It takes the one write that a hook has.
- `activity::append` has one more argument, `since`: the log gives None and stays as it was.

## For phase 3

- `activity::titles(folder: &str, manifest: Option<&base::json::Value>) -> BTreeMap<(String, String), String>` (the crate `log`, which `panel`
  calls `activity`): `(session, id)`, as in `agent started`, → title. `folder` is that of `activity.jsonl`; `manifest`, `agentic.json` whole.
- Empty with `titles: false`, with the log off, with a link in the way and with `manifest` None. It does not look whether `insight` is
  installed: `hooks::uninstalled` does. It reads the file each time: ask once for each answer, or keep it by its mark.
- A line: `{"at": "2026-12-30T17:05:12Z", "session": "<12 hex>", "id": "<12 hex>", "title": "<1 to 120 characters>"}`.
- In the foreground the title comes when the sub-agent ends. `EVENTS` of `rs/panel/src/hooks.rs` does not have `PostToolUse`: a project that
  did not render again is not told so.

## Deviations

- The tests run in the wrapper of `on-agent`, so `run-suites.sh` and `zones.txt` did not change.
- `rs/render/` did not change: it adds any event of the template already. `.claude/` is ignored by Git, so nothing rendered is committed.
- Not done, for it is of no phase: `activity.titles` in the `settings` of `insight` in `.agents/schemas/modules.json`.
