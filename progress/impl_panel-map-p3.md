# FEAT-027, phase 3: what the server gives

- R1, R9 → `tests/bun/rs-panel-map.test.js`: `r1 r9 the map of a project of the list, read again only when it changes` (it counts the calls to Git; also without the secret, and a link).
- R3, R6, R7 → the same file: `r3 r6 r7 what each sub-agent was given, now and in the past, and nothing that is not recorded`;
  `rs/panel/tests/unit/given.rs`: `r6_a_phase_gives_its_tasks_as_text…`, `r6_the_newest_change_of_a_mark_says_its_time`.

**For phase 5**
- `GET /map?project=`: 404 for one that is not listed; 400 `{"why": "slow"}` after 5 s, as the other routes. The work goes on: ask again.
- One sub-agent of `/agents`, as it was given in the test (`home` cut):
  `{"feature": "F-1", "phase": 1, "work": "build", "source": "deduced", "kind": "agent", "session": "aaaaaaaaaaaa", "id": "bbbbbbbbbbbb", "cli": "claude-code", "type": null, "from": 1798657520, "to": 1798657610, "ended": "log", "working": false, "home": "…/code/shop", "given": null, "pieces": [{"id": "core", "name": "core"}], "pieces_source": "deduced", "tasks": {"phase": 1, "of": 2, "title": "Phase 1 — The core", "source": "deduced", "list": [{"text": "Reads a_b (R1)", "done": true, "at": 1798651210}, {"text": "Tests", "done": true, "at": null}]}}`
- Sessions do not have the four fields. `tasks.phase` can be there with `phase` null: use the one of `tasks`.
- `of` counts every heading with tasks, the closure too, as `next-phase` does.

**How it works, and deviations**
- `tasks.source` is `log` when the title of the agent gives its phase (`Phase 3`, `FEAT-027 phase 3: …`), or an event did; no event says it today. Else it is `deduced`. When its event names the feature (`source: "log"`), its phase is the last one handed out in the 5 minutes before. A review has no tasks.
- `at` is null also when two tasks have one identifier, and when the mark is not committed.
- *Owns* that names files of no piece gives `[]` and null, not those of the branch: they would be of other phases.
- The branch counts against the main line, with what is not committed and, once merged, what its merges brought (up to 5).
- The days and `last` come from the last 2,000 commits that are no merges; from 100 when those say more than 64 MB.
- `PostToolUse` is not in `EVENTS`: a project that did not render again would be said `missing` and not recorded, and its sessions are.
- `rs/map/` has a zone: `rs-map`, with `test_rs_panel`, `test_rs_page`, `test_rust_check` and `test_rs_judge`.
