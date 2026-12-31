# FEAT-028, phase 4: the page

- R1, R2, R3, R6, R7 -> "r1 r2 r3 r6 r7 by keyboard: a chain opens, …". R4, R5 -> "r4 r5 from a phase to its pieces and to its agents, …". R7 -> "r7 a chain fits from 360 px to a wide window, …". All in `tests/bun/rs-page-chain.test.js`. R8 -> "r10 of FEAT-027 and r8 of FEAT-028: …" in `panel-functions.test.js`.
- `.agents/panel/chain.js` keeps the answers of `/chain`. `follow(projects, [project, item])` asks for that chain first, then for those of the features under way, one at a time; it asks again by the list of p3, and the same digest draws nothing. `stepsAt(steps, at)` and `sums(said, at, now)` make a past moment from the records: tasks, agents and checks have no time in the answer, so for a step that had not ended they are not shown.
- Ways between views, all acts of a press: `line-open {root, feature, step?}` (line.js), `map-light {root, feature, id}` (modules.js), `agents-of {root, feature, id, from}` and `agents-all` (agents.js). `changing(project, piece)` gives the features under way that change a piece.
- `/agents` with `feature: null`: `namedIn(given, features)` in task.js takes the feature that the title names, when it names one alone, and it is shown as deduced. `built(agent, key, n)` is who built a phase.
- **Verify has no button.** The panel verifies only the last commit of the main line, and this step is of a branch: its order is there. R6 names "to verify"; for a branch it needs work in `rs/panel`.
- An agent is looked for in the day when its phase began: one that came on another day is found by pressing that day.
- A phase whose log has a `pass` says that its checks passed, even if the project declares none today: that is from phase 1 of this feature.
- Three small things from others: the pair of texts of `event.phase checked.pass`; the notes of an update after "Use SMFF's file" in both languages, without `update-plan`; and, in a change of modules, where to decide the different files (`note.apart`). They have no test of their own.
- After the review: `sums` gives work, waits and what is not recorded, now and in the past, and what goes on counts up to now; so the page does not read `work`, `waited` nor `unknown` of the answer. A folded group takes its state from its members. A shorter way by keyboard from a step to its detail is not done.
- `draw.js` has what the views repeated: `sight`, `enter`, `ticking`, `facts`, `happened`, `heed`, `its`, `seek`, `byId`.
- Bytes of `.agents/panel`: see the commit; the limit is 410,297. To fit, comments that only repeated a name went, in 12 files. `progress()` of agents.js is now in task.js, because agents.js was over 20,000.
- For later features: there is almost nothing left for the page.
