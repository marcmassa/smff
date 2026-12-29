# Implementation log — panel (FEAT-013)

Phases 1 to 4 are in `progress/impl_panel-start.md`, and 5 and 6 in `progress/impl_panel-reading.md`.

## Phase 7 — The measures

### R<n> → test (`tests/test_panel_measures.py`; in `test_telemetry.sh`)
- R9 → `test_r9_r16_a_project_without_records_has_every_measure_without_a_value`,
  `test_r9_r17_runs_that_only_look_like_the_same_make_no_unstable_test`
- R16 → the seven `test_r16_…`: lead, approval, rounds, verification, merges, rhythm and agents
- R17 → the four `test_r17_…`: time of the tests, unstable tests, requirements, faults; escaped defects with the merges

### Decisions
- `value` is None when no record gives the measure; `rows` holds the data of the chart and of its table.
- The time of several is their median: one feature left for a week does not hide the rest.
- What cannot be known is counted, not guessed: `unknown` merges without a first commit, `unended` sub-agents (they add no
  time to their type), `unread` features whose log has no table.
- An approval without a `spec_ready` before it is an amendment and has no wait.
- Two runs compare only with the same suite, tree, number of tests and number skipped: a part of a suite is another run. A run
  with more failures than names cannot say that a test passed.
- `worked` was taken out of `swarm`, so that the measure and the drawing count the same agents.

### Tried
- 51,431 random cases, each also written as JSON, without a failure; four real projects, only read, in 1 to 8 ms each.

### For the next phases
- `measures(raw, now)` goes in `/data`. `test_time` rows are of two kinds (with `at`, a run; with `test`, one of the ten
  slowest), and so are those of `agents` (with `day` or with `type`).
- Escaped defects depend on how a branch is named: `fix` in its kind.

## Phase 8 — The command and the server

### R<n> → test (`tests/test_panel_list.py`, `test_panel_server.py`; in `test_telemetry.sh`)
- R1 → `test_r1_only_this_machine_can_reach_it`, `…_it_stops_when_it_is_interrupted_and_leaves_no_process`,
  `…_the_next_port_when_it_is_taken_…`, `…_the_secret_is_another_each_time_and_is_written_nowhere`
- R2, R3 → the seven of `test_panel_list.py`; `test_r3_a_list_that_cannot_be_read_is_said_and_nothing_is_served`
- R4, R5, R7, R14 → `test_r4_r5_the_data_has_every_project_…`, `test_r4_a_project_is_read_again_only_when_it_changed`,
  `test_r7_how_far_the_framework_is_comes_after_…`, `test_r14_the_agents_of_a_day_…`
- R19 → the four `test_r19_…`; R21 → `tests/test_modules*.py`

### Deviations
- `panel_list.py` is a file more than the design lists: the list has nothing to do with the server.
- `panel_git.stop()` ends the git commands that run: each one is in a group of its own, which Ctrl-C does not reach.

### Decisions
- An empty list counts as none. `--add` and `--remove` change all the folders of an order or none; a list that cannot be read is
  never written over; one that is a link stays a link.
- `--find` does not look inside a project, in hidden folders, in folders of packages nor in `~/Library`, and leaves out worktrees.
- `localhost` is refused as a host: only the address that was printed is the panel's own.
- `http.server` asks the network for the name of the host when it starts: `server_bind` avoids it.
- The framework is compared in a thread apart: `framework` is None until it is known.

### Tried
- Six real projects, only read: 1.1 s the first time, 0.4 s each time after, 554 KB; their framework, 1.4 s after.

### For the next phases
- Phase 9: until the files of `.agents/panel/` exist, `/` answers 404; add them to the catalogue. `PAGES` has their names already.
  The 0.4 s are git commands of six projects: ask every few seconds, and not while the page is hidden.
- Phase 10: `/reports`, `/report?id=` and `/spec?project=&feature=` go beside `/agents`, after the secret. A project of a request
  is looked for in the list, and is never used as a path.

## Phase 9 — The page and the projects

### R<n> → test (`tests/test_panel_page.py`, in `test_telemetry.sh`; it reads the files and looks at all that there are)
- R1 → `test_r1_no_file_names_an_address_outside`, `test_r1_every_file_is_served_and_every_file_that_is_asked_for_is_there`
- R19 → `test_r19_nothing_can_become_markup`, `…_no_code_nor_style_of_its_own`, `…_the_secret_is_kept_only_in_the_address`
- R20 → the four of `WordTests` (`…_everything_that_the_data_can_say_has_its_words` reads stages, problems and states from the
  Python) and the four of `LookTests` (size, contrast, no colour that only marks on a word, focus and less movement)
- R6, R7, R15 → the data, by the tests of phases 3, 6 and 8. What the page draws of it has no test in the suite: only a browser
  shows it, and it was seen in one (Tried). T24 looks at it again.

### Deviations
- `approval` is shown in two columns, "to approve" and "ready" (approved and not begun): one number would call for a person who has
  nothing to do. The two add up to the stage.
- The bar has no links while there is one view. They come by themselves with a second entry in `VIEWS` of `app.js`.

### Decisions
- The address is `#secret` or `#secret/view`: a reload works and the secret is stored nowhere. Only the theme is, when it is chosen.
- `renew` in `draw.js` changes only what is another, so the focus, the scroll, the selection and an open list stay. An element that can
  move or go away needs `data-key`.
- The rows are in the order of the last commit when the page was opened, and stay there: none moves under the hand.
- The bars of the 14 days share one scale among the projects, and the number is below them.
- Colours are `light-dark()` in one place, and rows take the columns of the head with `subgrid`: browsers from 2024 on.
- Narrow, what waits for a person goes before the projects; from 1392 px, beside them.

### Tried
- 44 faults put in the files, one at a time: each one fails a test.
- Five real projects, only read, and one that is absent: 16 pictures (360, 768, 1440, 1920 px; light, dark; both languages), and
  widths from 320 to 1920 without sideways scroll. A change is seen in 2.1 to 3.9 s; questions every 3.5 s, one at a time, none
  hidden. After 8 s with a row open, no node had changed.
- With an answer changed on its way: a verification that runs, interrupted or failed, no features, no git, a broken project, markup in
  names; and an address without a secret, with an old one, and a server that goes away and comes back.

### For the next phases
- `text.js` has 3 KB left. The words of the next views need a file of their own, `text-<view>.js`, with its name in `SCRIPTS` of
  `panel.py`; the tests already join every `text*.js` in the form of this one, but `say` has to join them too.
- A view is a function `(data, now)` that gives its elements, and its `acts`, for `data-do`; `app.js` takes only those of Projects.
- A colour with words on it goes in `SURFACES` or `TEXTS` of the test. `--fill-2` of the prototype does not reach 4.5:1 with `--ink-2`.
- The browser asks for `/favicon.ico` and gets 404: there is no icon in `PAGES`.

## Phase 10 — Reports and documents

### R<n> → test (`tests/test_reports.py`, `test_panel_documents.py`, `test_panel_markdown.py`; in `test_telemetry.sh`)
- R22 → the fifteen of `test_reports.py`: the file as it was sent, modes, a title with a path in it, 512 KB, whole or not at all,
  nothing sent, worktrees, no git, the 51st, links, twelve commands at once, one format in both modules. `ReportTests` of
  `test_panel_documents.py`: the next answer, an identifier that is not listed, a broken header, one repository twice
- R23 → `SpecTests` (its worktree, a project or feature not in the list, links, 1 MB) and `test_panel_markdown.py`, which runs the
  page's own files with node on a page that is not a browser, and is skipped without node
- R19 → `test_r19_data_without_the_secret…` has the three addresses. R1, R19, R20 → `test_panel_page.py`, over the new files too, and
  `test_r1_only_the_server_of_the_page_is_asked`

### Deviations
- Files that the design does not list: `panel_documents.py`, `markdown.js` (the parser, without a page), `read.css`, `text-read.js`.
- `_open` of `panel_files.py` followed a FOLDER that was a link out of the project, for example `specs/F-1-x`. It no longer does.
- `read` gives also `log`, the folder of the log, where the reports are.
- The page draws no aligned columns, forced ends of line, bare addresses as links nor struck text: they did not fit in the size.

### Decisions
- Without git the reports are in `.harness/reports/`, beside the log. `activity.enabled: false` does not turn off a command that
  somebody asks for. A header that is broken is text. The header counts in the 512 KB.
- The reports go in `/data`, read at each request, so a new one needs no change of `stamp`. Folders of one repository give them once.
- An identifier is a digest of the path; the server keeps the paths. A spec is read from `spec_in` at the moment it is asked for.
- `markdown` looks once at each mark and gives data. Limits: 12 levels of lists and quotes, 8 of marks, 40,000 pieces; the rest of the
  text is shown as it was written. A word over 2,000 characters takes away the kerning, which took a browser 11 s for 500 KB.
- "Read" and "answered" are in the storage of the browser: another port is another storage, and they begin again.

### Tried
- 49 faults put in the code, one at a time: each one fails a test. Some 50 texts of 512 KB: the slowest is parsed in 0.2 s.
- In a browser, with five projects: 30 pictures (320 to 1920 px, light, dark, both languages) without sideways scroll; the focus goes in
  and comes back, Escape, only the keyboard; a new report seen in 3.0 s; a link asked without a referrer; 12 texts of 500 KB in 1.8 s
  at most. After 8 s with a report open, no node had changed.

### For the next phases
- The module `panel` reached 200,000 bytes; the owner approved 340,000 on 2026-12-22 (R21). Phases 11 and 12 share what is left.
- After the phase: a `verification finished` that another program writes is a result too, unless ours has that commit (R11).
- `press` in `draw.js` makes a button with its act; the words of a view go in `WORDS` of `text.js`.

## Phase 11 — Line and agents

### R<n> → test (`tests/test_panel_now.py`, `test_panel_team.py`, with node; in `test_telemetry.sh`)
- R8, R9 → `PlaceTests` (`where` of the page equals the one of `panel_model.py` in 300 paths, the scale, the keys) and `LineTests`:
  each stage, blocked, amendments, fixes, other changes, each event, one, several or all projects, what is not recorded.
  `test_panel_server.py`: `/line`, and `past`
- R14 → `AgentTests`: states, days of 500, of none and without ends, another day, a session without an entry; `PlaceTests`: lanes, seats
- R24 → `test_r24_…` of `test_panel_team.py`, `_swarm.py` (`HomeTests`) and `_server.py` (one log, two folders)
- R25 → `test_r25_each_reason…`: the eleven reasons of `panel_hooks.py`, in both languages
- R20 → `test_panel_page.py` over the new files, `MovementTests`, and an icon and a word for each stage and state

### Deviations
- **The module is at 270,818 bytes, and this phase had to stay under 255,000.** A second writing took 14,000 away; more would take
  away something that R8, R14, R24 or R25 asks for. Phase 12 has some 29,000 left of the 300,000, and not 40,000.
- An address that the design does not list, `/line`: the history left `/data`, which gives `past`, its digest, in its place.
- Files that the design does not list: `place.js` (pure), `play.js`, `day.js`, `text-now.js`, `now.css`; `tests/panel_page.py`.

### Decisions
- A feature stays in main while its amendment goes along the line as another piece. The number of a station counts features only.
- An open branch without a commit in 14 days is not under way, and is not drawn.
- A sub-agent counts in the project that has its feature, when exactly one has it. Folders that share a log count it once.
- One that finished stays 60 s, grey and with a mark. Another day opens at its busiest moment. 12 sessions are drawn at most, with 42
  sub-agents each, and 20 in the list; the table of the day has them all.
- A log line without a result, or of a later version, is told without it.

### Tried
- 18 faults put in the code: four were not seen at first, and the tests were completed; now each one fails a test.
- In a browser, with four projects and two small ones: 360 to 1920 px without sideways scroll (at 320, 12 px with 42 sub-agents); a birth seen in 1.7 s and an end in
  1.6 s; 60 images a second with 500 sub-agents, 16.8 ms the slowest. `/data`: 470,960 bytes before, 415,645 after; `/line`: 70,291,
  asked only when `past` changes.
- Seen there and corrected, because no test saw it: the class `agent` gave each bar of the day the width of the circles.

### For the next phases
- `press`, `look` (variables of the style) and `flying` in `draw.js`; `clockwork` in `play.js` for anything with a time.

## Phase 12 — Measures and architecture

### R<n> → test (`tests/test_panel_sums.py`, with node; in `test_telemetry.sh`)
- R16, R17 → `MeasureTests`: each of the twelve has its value, chart, record and table, in both languages; without a record it is said and
  not zero; one, several or all projects; none, one, 400 and very large values. `test_panel_server.py`: `/measures`
- R18 → `ModuleTests`: sizes of the disk, an invented module drawn, who has it, the five moments. `test_panel_server.py`: `/modules`
- R8 (correction) → `test_r8_a_spec_that_waits_is_not_counted_with_one_that_is_approved` of `test_panel_now.py`
- R20 → `test_panel_page.py` over the new files

### Deviations
- **The module is at 329,806 bytes, and this phase had to stay under 318,000.** 10,194 are left of the 340,000 for phase 13 and the
  corrections of the review. A shorter form of the words and of `el` took some 12,000 away; more would take away something of the spec.
- Requests that the design does not list: `/measures` (it left `/data`, which gives `measured`, its digest) and `/modules`.
- Files that the design does not list: `chart.js`, `chart.css`, `text-measures.js`, `text-modules.js`, `panel_modules.py`.

### Decisions
- Several projects: sums; the middle of all the rows, not of the middles; the most agents at once of one project. A shared log counts once.
- Seeded faults of a run with none (`all: 0`) are not known. Requirements that nobody could read are said, and not counted.
- The tests that fail now come from the last run of each suite, and are worked out in `panel.py`: `panel_measures.py` did not change.
- A project has a module whole, in part (or of another version) or not at all, by the files of the catalogue that it has.
- Only the five moments are written by hand; the modules come from the catalogue. One without its own icon has a common one.
- In Line, the number of "To approve" counts only what waits; "Ready" has its own beside it.

### Tried
- 17 faults put in the code: five were not seen at first, and the tests were completed; now each one fails a test.
- In a browser, with four projects and one of our own with a log: 320 to 1920 px without sideways scroll, both languages and themes; the
  values with the pointer and the keyboard, kept after new data; nothing changes in the page in 8 s without news.
- Seen there and corrected, because no test saw it: the last part of the core cut, words of the tables broken, the failing test
  without its name in the table, no value under a still pointer, the bar of five views too wide at 320 and 701 to 768 px.

### For the next phases
- A key of `text*.js` has both languages in one line. `el('div.a.b', { … }, …)`: the classes go with the tag, and the attributes are optional.
- `chart.js`: `lying` and `standing` give the tip and the keys to any chart; the end of a scale is `round`.

## After an independent review of phases 1 to 9 (another model, 2026-12-22)
- Corrected, each with its test: a spec read before is not given again through a link that leaves the project (R4); an approval without a feature is joined to
  none (R9); the last faults count also when there was nothing to catch (R17); a feature without a log has no list of requirements without a test (R17); an agent
  that begins and ends in a second counts in the most at once (R16). A folder of a spec that is a link was corrected in phase 10.
- Said in the format, not avoided: a writer without the lock can lose the line that it writes while another cuts the file (R11).
- Left as the design says: a test that is not among the failures of a comparable run counts as passed there, although it could be one of the skipped (R17).
- The slowest tests can add up to more than their suite, because they run side by side: never a share of it (R16).

## Phase 13 — Documents (T23), and T25 of the Closure

### R<n> → test (`tests/test_activity_format.py`, `test_panel_texts.py`; in `test_telemetry.sh`)
- R11 → `PageTests`: `docs/telemetry.md` has the events, fields, values, kinds, files and limit of `activity.json`, and no other
  event; its example is read whole. `OtherProgramTests` (T25): a driver that knows only the format, in Python's isolated mode and a
  project without SMFF's code, cuts a full file, writes, and appears with its agents, its tests and why it stopped
- R21 → `ModuleTests`: the size with the document, the modules and their number in the overview and in `README.md`. `PageTests`:
  the views, the words quoted, the orders (each one parsed by its command) and the numbers of `docs/panel.md`

### Deviations
- `.agents/bootstrap.sh` too: `export` copies the documents of a list written by hand, and without `docs/panel.md` in it an
  exported project had the module incomplete, so `panel` refused to run.
- `.agents/adapters/codex/README.md`: the entry to add to a `.codex/hooks.json` of the project; `INSTALL.md`: what `insight` gives.

### For the review
- The module is at 334,258 bytes: 5,742 are left. 18 of 19 faults put in the texts and the reading fail a test; the other only took
  the marks of code from a word.
- `/init` (`.agents/commands/init.md`) still describes `insight` without the log.

The whole table of requirements and tests is in [impl_panel-trace.md](impl_panel-trace.md).
