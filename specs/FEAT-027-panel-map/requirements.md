# Requirements — The panel shows what a project is, who does what, and moves

> Feature FEAT-027 from `feature_list.json`; this spec lives in `specs/FEAT-027-panel-map/`. The owner saw it working in a
> prototype on 2026-12-30 and approved its direction. It replaces R18 of FEAT-013 in what it says of areas in proportion to the
> size on disk, and adds one exception to its R13: the short title of what a sub-agent was given (R7). The rest of FEAT-013,
> FEAT-014 and FEAT-018 stays: R9 (nothing is invented), R12 (nothing leaves the machine), R19 and R20 above all.

## Requirements

### R1 — The map of a project
- **Pattern:** Ubiquitous
- For each listed project the view Architecture SHALL draw its pieces and what each one uses, in columns from what a person
  touches to where the data is: interfaces, applications, modules, shared code and stores. The pieces and their connections
  SHALL come from the files that Git tracks, by the table of `design.md`, without running anything of the project.

### R2 — What is declared and what is deduced
- **Pattern:** Unwanted
- IF a connection is not written in a file of the project, THEN the map SHALL draw it with a broken line and call it deduced.
  IF a file that declares pieces cannot be read, or a project declares none, THEN the view SHALL say so with the name of the
  file, and SHALL draw what it does know.

### R3 — A piece, from near
- **Pattern:** Event
- WHEN the person picks a piece, the view SHALL light what it uses and what uses it, and SHALL show beside it both lists, what
  it has inside, its last commit and its commits of the last 21 days. WHILE an agent works in a piece, by the rule
  of R6, that piece SHALL show it.

### R4 — A project can correct its map
- **Pattern:** Optional
- WHERE `.agents/agentic.json` has `map`, its names, kinds, groups, added connections and hidden pieces SHALL win over what was
  read. A connection added there SHALL count as declared. A value that is not valid SHALL be named in the view, and the rest
  SHALL be drawn.

### R5 — The factory in the project
- **Pattern:** Ubiquitous
- Below the map, the view SHALL show how many features of the project are in each stage, and the modules of SMFF that it has,
  as a compact list where each one can still be put, taken or completed as R9 of FEAT-014 says, with a drag and without it.
  The five moments of R18 of FEAT-013 SHALL stay, folded. In the list and on the map, no icon SHALL be larger than its circle.

### R6 — What each agent has to do
- **Pattern:** State
- WHILE a sub-agent works, the view Agents SHALL show it joined to its session, with the task it was given: the feature, the
  phase and each task of that phase as done, in progress or to do, from the marks of `tasks.md`. Its ring SHALL be the part of
  those tasks that is done, never the time. The task in progress SHALL be the first without a mark, called deduced. It SHALL name
  the pieces of the map where it works and SHALL open them: those of the files that its phase names or, without them, those that
  the branch of its feature changed, called deduced. In a past moment, a mark SHALL have the time of the commit that made it;
  without one, it SHALL be shown as not recorded.

### R7 — The title of what was given
- **Pattern:** Optional
- WHERE a project has `insight` and its CLI tells a hook the short title of a sub-agent, its adapter SHALL keep that title beside the activity log, and never
  in it: one line of at most 120 characters, for the last 14 days and at most 2 MB. It SHALL NOT keep the instructions or the answer, and the
  title SHALL NOT leave the machine. `"activity": {"titles": false}` SHALL turn it off and hide
  those that were kept, and with the log off there SHALL be none. A sub-agent without a feature and
  without a title SHALL be shown as one whose task is not recorded.

### R8 — Moving through the panel
- **Pattern:** Event
- WHEN the person changes view, the page SHALL carry them towards the side of the new view, with the mark of the bar, in at
  most 450 ms; WHEN they open a project, its small map SHALL grow into the large one. What appears, moves or leaves because the
  data changed SHALL do it from where it was. A click during a movement SHALL be obeyed at once.

### R9 — Without movement, and without weight
- **Pattern:** Unwanted
- IF the system asks for less movement or the browser has no view transitions, THEN each change SHALL be immediate and nothing
  SHALL be lost. WHILE nothing changes and no agent works, the page SHALL NOT keep an animation running. The map of a project
  that has not changed SHALL NOT be read again, and one of 5,000 tracked files SHALL be ready within 2 seconds.

### R10 — Its size
- **Pattern:** Ubiquitous
- What reads the maps SHALL be a crate of its own, `map`, of at most 90,000 bytes; `panel` SHALL stay within its 580,000 and the
  files of `.agents/panel/` SHALL grow by at most 52,000 bytes over the 328,305 that they have today. No library SHALL be added.

## Traceability with Acceptance Criteria

| Acceptance Criterion | Covered by |
|----------------------|--------------|
| Smooth navigation, with animation | R8, R9 |
| The architecture of each project is understood at a glance | R1, R2, R3, R4, R5 |
| The task of each agent, and those it is working on, are seen | R6, R7 |
| Better visual feedback | R3, R6, R8 |
| SMFF stays small and nothing leaves the machine | R7, R9, R10 |

## Open questions

| # | Question and options | Recommended |
|---|---|---|
| Q1 | Where does the reader of maps go? (a) a new crate `map`, up to 90,000 bytes; (b) inside `panel`, raising its limit | (a): the panel has 27,133 bytes left and the reader does not fit |
| Q2 | Are the titles of sub-agents kept by default? (a) yes, with a switch; (b) only if the project asks | (a): without them most agents show no task |
| Q3 | Which languages now? (a) Rust, JavaScript/TypeScript, Python, Go and compose; (b) more | (a): any other one can be written in `map` meanwhile |
| Q4 | What happens to the five moments? (a) they stay, folded below the modules; (b) they leave | (a): they explain how SMFF works to who arrives new |
