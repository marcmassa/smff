# FEAT-027, T12 and what the joined parts needed
Tests:
- R1 to R8, `tests/bun/rs-page-map.test.js`, now with the answers of a real panel over a project that the test makes (SMFF, four pieces, a log, titles and a worktree):
  "the small map of a project grows…", "by keyboard: the small map opens, a piece lights what it uses…", "a project that declares nothing…",
  "each agent has its own phase, by its title, and by keyboard its card opens, and its piece in the map", "both views fit in a window of 360 and of 1920,
  in light and in dark…" (also contrast of 4.5, icons in their circles, the mark of the bar), "a module is put or taken with its button or a drag, up to the confirmation…".
- R6, R7, `rs/panel/tests/unit/given.rs`: `r6_the_phase_that_a_title_says`, `r6_a_deduced_phase_that_two_would_have_at_once_is_of_none`.
- `rs-page-agents.test.js`: "an order with a long text has room for its time below it…". `/agents` is still made by the test in that file.
- R10, `panel-functions.test.js`: "r10 of FEAT-027: the files of the page stay within their size" (328,305 + 52,000).

What changed
- A kept title that says a phase wins over what was handed out (`tasks.source` is `log`), but not for a review or a spec (p7b). If the feature has no such phase, `tasks` is null.
- A phase only deduced that another agent of the same session and feature has while both work is of none: `tasks` null, pieces by the branch.
- The page believes `tasks` alone: with null it no longer guesses the first open phase. The field `phase` of `/agents` stays as the log says it.
- `given` is the main title of a card, and the title of the phase goes in the small line. Beside a piece, an agent without `given` shows its phase.
- A clash after joining: `.bead` of `map.css` broke the list of tasks of each card. It is `.map .bead` now.
- The mark of the bar follows a `ResizeObserver` of its links. The card of a session is 104 px high, and 184 beside its agents.
- The table of the modules (function 45 of FEAT-025: every module, its size and which projects have it) was lost with the areas, and nothing of R5 replaces it: it is back, folded below the lists.
- `SAYS` has the present words of the functions 38, 39 and 42, and `NEW` those of FEAT-027. They are apart because `SAYS` has to match the contract of FEAT-025.

**The sub-agents that finished, and the bar of phases** (asked for by the owner afterwards; a commit apart). Tests, in `rs-page-agents.test.js`:
"one that finishes becomes a row of its session and stays…", "a session says once the feature of its agents, with a segment for each phase…"
- A session with sub-agents stays all its day. Four rows, then "N more" up to 20. `renew` moves nodes with `moveBefore`: a browser without it repeats their entrance.
- Gone: "The last to finish", the state `leaving`, the legend of the view and the tasks of the feature beside (each was said elsewhere).
- The bar is only of now: the marks of all the phases have no time in the page. A segment is full, half full or empty.

**What an independent review found in the page** (p7). Tests extended, each one seen to fail without its correction:
- R3, R5, R9, `rs-page-map.test.js`: "the project that is shown stays, its map has those who work in it and moves only for them, and the focus stays beside it".
- R6, R8, `rs-page-agents.test.js`: "one that finishes becomes a row…" (the focus stays with it, or goes to its session), "a session says once…" (*Delivery of mail* is a phase),
  "twenty agents fit…" (over 20 finished, how many are left out), "a card says…" (a review with `tasks: null` has no ring, list or phase).
- R2, R6, R8: the broken line by its computed style ("by keyboard…"), "deduced" beside the pieces ("each agent has its own phase…"), what leaves fades where it was (`rs-page-move.test.js`, "data that comes…").
- The first project shown stays until another is pressed. The map shows an agent in its `home`, whatever log tells of it. `.bead` runs only while somebody works in the picked piece.
- One closure: `briefs::tasks::closes`, also for `tasks.of` and `is_closure`; the bar has the same rule in JS. `Fase 4 — Cierre` is a phase like any other, as `next-phase` has it.
  An agent on the closure itself has `of` equal to its number, so it never says "phase 4 of 3".
- Paid for with repeated words (`map.untold`, `map.which`, `map.last`, `map.commits`, `reply.text`, `detail.verification`, three `.all`) and one `part` for two files.
