# FEAT-027, phase 5, T11 — The view Agents
Tests, in `tests/bun/rs-page-agents.test.js` (real Chrome and panel; only the answer of `/agents` is made by the test, as the contract says it):
- R6 tasks, ring, pieces; R7 `given`, and nothing recorded -> "a card says what its agent does…"
- R6 a past moment -> "in a past moment a mark has the time of its commit…"
- R8, R9 -> "who comes and who goes move from where they were, and when nobody works nothing does"
- R6 twenty and more, and 360 px (by the width of the view, not of the window: T12 has the real one) -> "twenty agents fit…"

Files: `task.js` (the card; `tasksAt(agent, at|null, working)` gives `done|lost|now|todo`), `task.css`, `text-task.js`. No existing test changed.
- `task.css` comes by `@import` in `now.css`, and `task.js` learns its own words: `index.html` and `text.js` are not touched.
- Each card says its height from what it has (`measured`), so its place is known without measuring the page; `task.css` has the same sizes.
- Fewer than 3 cards show up to 8 lines of tasks each, fewer than 6 up to 4, more only the one in progress. The rest are counted, and all are beside.

For who joins it with T10:
- The button of a piece is `data-do="map-open"` with `data-root` and `data-id`. `agents.js` has a `map-open` of its own that only goes to Architecture.
  `app.js` lets `modules.js` win over it; if the real one is in the acts of `projects.js`, or once it is there, take the line out of `agents.js`.
- `style.css` keeps selectors that nobody uses now: `.centre`, `.agent`, and their `.disc::before`.

Decisions:
- The list of who works, above the drawing or beside it in the past, is gone: the cards say the same. The ways to a spec and to an order are in the card,
  in its session and beside. "The last to finish" stays.
- A task whose mark has no time is grey in the ring of a past moment, and does not count as done.
- A review and a spec have no tasks (`tasks: null`), also when their title says a phase, so they have none in progress.
- Without the new fields the phase and its title come from `/data`, as before; there is no list and no ring.
