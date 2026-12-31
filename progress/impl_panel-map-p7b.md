# FEAT-027, phase 7b: what an independent review found in the Rust

- R6, `rs/panel/src/given.rs` (`phase`, `said`): a title gives a phase only as its own task, after the feature or a word such as "Implement" or
  "Haz la". Not when it names another feature with the form of the identifiers of the project, nor for a review or a spec.
  → `r6_the_phase_that_a_title_says`, `r6_a_review_has_no_phase_and_an_event_that_says_one_wins_over_the_title`, and `r3 r6 r7 …` in `rs-panel-map.test.js`.
  An agent whose work is not known (a `general-purpose` one) still counts. No event says the phase of an agent today: the rule is there for one that does.
- R1, R9, `rs/panel/src/project_map.rs`: a `git log` that fails is not kept. The map says `{"file": ".git", "why": "other"}`; `map::Project.commits` is
  None then → `r1 a git log that fails is named, and is asked for again`. The mark of the index is taken before `ls-files`, and that of
  `agentic.json` is of the file where its link leads.
- R4, `rs/map/src/shape.rs`: the piece that the person named takes in those of its folder, and keeps its name and its kind
  → `a_piece_that_the_project_names_keeps_what_was_said_when_others_are_joined`, which also fails without `!piece.fixed` in `gather` (tried).
- R9, `rs/map`: `join` leaves the connections for `settle`, which writes them once; 100,000 at most, and then `many`. 2,000 packages with 40 uses:
  13.85 s before, 0.18 s now (release) → `a_project_with_many_connections_keeps_no_core_busy`. A pattern of more than 1,000 characters or 8 braces
  is of nothing → `a_pattern_with_too_many_braces_is_of_nothing`.
- R7, `rs/log/src/activity.rs`: a title with a date in the future goes at the next write, and so do the old ones behind it; the activity log is the same
  → `r7_a_title_from_a_clock_that_was_ahead_keeps_no_old_ones`. If the clock goes back, the titles of that time are lost.
- A BOM is not read → `several_languages_with_what_is_deduced`. The language of a folder is counted in one pass over the files.

**Second round of the reviews**
- A `git log` that fails is asked for again after 60 s, or with another commit. Meanwhile the map is drawn without commits and names `.git`. Test: "r1 a git log that fails is named, the rest is drawn meanwhile…".
- The kind that the person gave wins also where a folder would be the shared code (`maps.rs`, `a_piece_that_the_project_names_keeps…`).
- A title that names another feature by its name gives no phase. A name of one word counts only after `of` or `de`: it can be a common word.
- In Line, the bar of the time is not fixed at 760 px or less, where the bar of the page has two lines. Test: "in Line the bar of the time is below the filters…".
