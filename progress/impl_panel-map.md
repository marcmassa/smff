# FEAT-027 — The panel shows what each project is made of, and what each agent does

The notes of each phase are in `progress/impl_panel-map-p*.md`: what each part gives, its decisions and its deviations.

## Traceability R<n> ↔ test

| R | Tests |
|---|---|
| R1 | `rs/map/tests/maps.rs::rust_with_a_workspace`, `python_and_go`, `several_languages_with_what_is_deduced`, `above_24_the_folders_join_them`, `nothing_outside_the_list_is_asked`; `tests/bun/rs-panel-map.test.js` "r1 r9 the map of a project of the list…"; `tests/bun/rs-page-map.test.js` "by keyboard: the small map opens, a piece lights what it uses…" |
| R2 | `rs/map/tests/maps.rs::a_broken_file_is_named_and_the_rest_is_drawn`, `it_says_when_there_is_more_than_it_understands`; `tests/bun/rs-page-map.test.js` "a project that declares nothing…" |
| R3 | `rs/map/tests/maps.rs::a_path_says_its_piece`; `tests/bun/rs-panel-map.test.js` "r3 r6 r7 what each sub-agent was given…"; `tests/bun/rs-page-map.test.js` "by keyboard…" |
| R4 | `rs/map/tests/maps.rs::what_the_project_says_wins`, `a_project_that_declares_nothing_can_say_it`; `tests/bun/rs-page-map.test.js` "a project that declares nothing…" |
| R5 | `tests/bun/rs-page-map.test.js` "a module is put or taken with its button or a drag, up to the confirmation…"; `tests/bun/panel-functions.test.js` (functions 42 and 45) |
| R6 | `rs/panel/tests/unit/given.rs` (`r6_…`, 4); `tests/bun/rs-page-agents.test.js` "a card says what its agent does…", "in a past moment…", "twenty agents fit…"; `tests/bun/rs-page-map.test.js` "each agent has its own phase…" |
| R7 | `tests/bun/rs-titles.test.js` (`r7 …`, 8); `rs/log/tests/unit/titles.rs` (`r7_…`, 2) |
| R8 | `tests/bun/rs-page-move.test.js` (all); `tests/bun/rs-page-agents.test.js` "who comes and who goes move from where they were…" |
| R9 | `rs/map/tests/maps.rs::five_thousand_files_in_two_seconds`; `tests/bun/rs-panel-map.test.js` "r1 r9…"; `tests/bun/rs-page-move.test.js` "with less movement, or in a browser without it…"; `tests/bun/rs-page-map.test.js` "both views fit in a window of 360 and of 1920…" |
| R10 | `tests/bun/rust-check.js` (limits of `map` and `panel`); `tests/bun/panel-functions.test.js` "r10 of FEAT-027: the files of the page stay within their size" |

Asked for by the owner while it was built: the sub-agents that finished stay under their session, and a bar with a segment for each phase
(`tests/bun/rs-page-agents.test.js`, "one that finishes becomes a row of its session and stays…", "a session says once the feature of its agents…").

## Proved with a real session

- T4 (2026-12-30): with the adapter of this version, a session of Claude Code in the main folder started a sub-agent in the background. The hook
  after `Agent` wrote its title in `titles.jsonl` at once, with the same `session` and `id` as its `agent started` in the log. The input itself is not kept.
