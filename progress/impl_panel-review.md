# FEAT-013: the independent reviews of the whole feature (T31)

## Security (commit 48c0eae): one blocker, two majors, five minors. All corrected, each with its test when it is not said
- A range as `R1–R99999999999` in a log took all the memory: `cited` takes at most 200 of each range (`test_panel_safe.py`).
- Digits that are not ASCII made the search of features quadratic: the expression is ASCII.
- A pipe as the `.git` of a worktree, or as `shallow`, held the panel for ever: neither is opened.
- A project whose git runs out of time was read again at each question and held the others: the next try waits ten times what the last one took.
- Counts of thousands of digits emptied Measures for all: a count is under 10^15, in the code, the schema and the page of the format.
- A connection that never ends its request is closed after 10 s. Many of them at once can still shut the person out while they last: accepted, because it needs a
  program of this machine that means it, and nothing is read or lost.
- Marks of direction in the names of files of the framework are taken out (without a test of its own). The agents of a session are found without going through all.
- git takes no settings from a folder that is itself a repository without a tree (`safe.bareRepository`).
- Left: the log follows a `.harness` that is a link in a project without git (minor 8): only that file is written, and the project is of the person.

## Correctness
The report on 48c0eae: seven majors and twelve minors, all taken as right and corrected. Each test of a correction failed on 5c97693. New files: `test_panel_records.py`,
`test_panel_slow.py`, `test_panel_first.py`.
- M1, m8: a verification keeps its branch once merged, also of a candidate of a merge that failed, by the parents of the merge; every run of the log
  counts, not the last of each commit; of a branch that is not known it is counted apart (`records`: five branches that failed and then passed are 0 of 5).
- M2: the last verification of all that failed waits also when its commit was amended or lost (`records`).
- M3: a merge of `spec/`, one before the approval, or one while the log has the feature at work does not close it. The closing in the log says which merge
  does; without it, several merges are marked as deduced and the time to main is not known (`records`, a table of ten cases, and one with git).
- M4: a log that begins late does not hide the approval that git has (`records`, the same table).
- M5: each project is read in a thread of its own, never two at once. One not read in 3 s (1 s when it was slow before) is given as it was, with `late`, or as
  `reading`; the row says it, and a notice in the other views (`slow`, `first`). Ctrl-C ends at once.
- M6: a phase that is handed out again to who already has it is not another hand-out, nor a repeated phase; an `Explore` inside a builder gets no work; a review
  that its reviewer asked for is given to nobody (`swarm`).
- M7: `projects.js` and the questions of `app.js` run with node (`first`). The eight mutations of the report fail a test, and so do 22 more.
- m1, m2, m3: no length without a beginning, commits not read, and every skipped line (`first`, `records`). m4, m6, m7, m10: `swarm`, `framework`.
- m5: a project inside a repository takes only the lines of its own folder (`records`). m9: the first suite that cannot be written stops the others, and it is
  said (`activity_reports_safe`). m11: the day of the clock of the page (`records`). m12: the test writes no bytecode.
- The clock that goes back: an end up to 5 minutes before its start ends it (`swarm`).
- Defended now: the 5 seconds, `look`, the hook files in `stamp`, the notes of Measures, commits with an odd clock, the start of a history that was cut.
- Room: styles and code that said the same twice were joined. The computed style of the elements of every view was compared before and after, at three widths
  and in dark. The icon of the agents at work was drawn over its number: corrected (`style.css`), seen in a browser, without a test.

Left:
- Without the hooks of an agent in the log, a phase handed out twice cannot be told from a repeated one.
- Two folders with the same name in one repository, or lines written before `worktree` was in the log, cannot be told apart.
- The workflow: a step that runs `next-phase` for its builder, and a builder that runs it again, write the hand-out twice. The reader joins them; writing it once,
  or with the identifier of who asked, would leave nothing to deduce. A change of the workflow is another feature.

## In a browser (T24)
Looked at in Chrome's engine (headless), with four real projects, which the panel only reads, and two invented ones: the five views, the reports and the specs at 360, 768,
1440 and 1920 px, light and dark, in both languages, only with the keyboard and with less movement; agents that start and end, a report, a folder that goes away and a server that stops.
- Without a fault: no error of the page, no request to outside, no text under 4.5:1, no sideways scroll of the page. Every change was seen in 0.5 to 3.5 s then, and in at most 4.5 s after the corrections.
- Found: five high (H1 to H5), nine medium (M1 to M9), seven low ones, and five of taste.

Corrected on `feat/panel` (`test_panel_browser.py`; H4 before, in the review):
- H1: in the past, a feature whose next stage has no date is "without a recorded place", and the title says how many. The places add up to the features at every moment tried.
- H2: the kinds of branches are known in any case, and `hotfix/` is a fix. With the real projects, the defects that escaped are 23; they were 5.
- H5, in part: `/agents`, `/line` and `/measures` take what `/data` has just read, git starts no threads to look, and the page asks 4.6 s after it asked before.

Corrected on `fix/panel-browser-rest`, which passes the 340,000 bytes of the module (348,080) and waits for the owner to decide about the limit
(`test_panel_cost.py`, `test_panel_clear.py`):
- H5, the rest: git is asked of a worktree only when a file or folder that it looks at has another mark. Events of the system (FSEvents) were tried and left: they say nothing of a file that stays open.

| Processor, of one core, page open on Agents | Before | `feat/panel` | With the rest |
|---|---|---|---|
| Four invented projects, 5,000 files and 20 worktrees in one | 117 % | 37 % | 9.3 % |
| Four real projects | 32 % | 13 % | 3.1 % |

- H3: the focus is not behind the bar of the time (0 of 76 stops at 1440 px and 0 of 75 at 360 px; they were 8 and 24).
- M1 to M9: the year in dates of another year; "Now" and the keys on another day; a module in part is not had; one unit in the title of Agents; the blocked ones told apart; the name of
  the core; fewer dates when narrow; titles that open a spec underlined; the status that is no stage, named.
- Low: the focus after an answer and after "agents working", Escape, the bars of the 14 days, small targets, files that moved, the table that scrolls, Measures with the server stopped.
- Taste 1: what stops work waits first, then the oldest. Found on the way: several tabs that opened at once were refused some files.

Left:
- Taste 2 to 5 (rows of zeros, sizes told twice, holes in Measures, titles of merges without a name): not asked for; they are for the owner to decide.
- The name of a project, which opens its row, is 20 px high: all the row can be pressed. The days of Agents are under 24 px wide at 360 px: fourteen do not fit wider.
- Not looked at: Safari, Firefox, a real telephone, touch, zoom at 200 % and a real screen reader.

## What tells that git has something new to say
An independent review of the marks that save asking git (4ed0e71): one major and seven minors, all reproduced and corrected, in `test_panel_marks.py` (eleven of its
twelve tests failed before). Nothing showed the state of one project in another.
- Major: the settings and the rules of ignored files of the person were not looked at. Now they are, with every file that `git config` names.
- `config.worktree` of a linked worktree; a project in a folder called `worktrees`; a folder that was closed; an empty folder made while git looked; the rest of the history of a clone.
- Cost: the order of the worktrees, over 200 of them, what is too much, and the folders inside `.git/worktrees/<id>`. A round over 21 real worktrees takes 0.07 s of processor.
- The mutant of `HEAD` in `_refs` fails a test. 360 random steps on the corrected code, and 2,000 before, gave what git says.
- Git is asked all the same every 2 minutes, not 10: that is how long the rest can last.

Left: an included file of settings that had no key; a file system that does not mark a folder when a file is added; the walk of ignored folders inside a new one, which only costs.

## The two limits, by the decision of the owner (2026-12-22)
- R21: the module may have 360 KB. It has 349.6 KB.
- The core keeps its 5,900 lines of Python: 6,037 → 5,803. `affected.py` is of `pace`, and a check with a selector is refused without it, also an optional one; `suggest-checks` proposes
  `--workspace` there (`test_modules_selectors.py`). The command `emit` is `emit.py` of `insight`; the core keeps `events.emit`, and without `insight` the command still says nothing.
- An independent review of these moves: one major and three minors, corrected. Major: the update of a Cargo project with selectors and without `pace` did not warn, and `check.sh` passed with a
  selector only in `edit`, `phase` or `full`; now both say it. A refused check no longer stops the ones beside it.
- Left: with a broken catalogue the command `emit` fails like the others; `cargo test --lib --bins`, which is suggested, fails in a package with only a binary (from before, for the backlog).
