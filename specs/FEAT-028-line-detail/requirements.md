# Requirements — The chain of each feature

> Feature FEAT-028 from `feature_list.json`; this spec lives in `specs/FEAT-028-line-detail/`. The owner asked on 2026-12-30 that the
> lines show in detail what Architecture shows: the production chain, from near. It adds to FEAT-013 (R8, R9) and FEAT-027 and changes
> neither. It only shows: to do each step from the page is FEAT-030, which needs the talks of FEAT-029; to change the steps is FEAT-017.

## Requirements

### R1 — The chain of a feature
- **Pattern:** Event
- WHEN the person opens a feature in the view Line, it SHALL show its chain: its spec, its approval, each phase, each round of review
  with its corrections, its verification and its entry in the main line. Each step SHALL say its state, when it began, how long it
  took, and what records it. A step without a record SHALL say that it is not recorded, and one taken from other facts, that it is deduced.

### R2 — A phase, inside
- **Pattern:** Ubiquitous
- Each phase of the chain SHALL say the pieces of the map that it touches, how many agents built it, how many of its tasks are done and
  how its checks ended; IF the project declares no check for a phase, THEN it SHALL say so, and never that they passed. Phases whose
  work was at the same time SHALL be drawn side by side.

### R3 — Where the time goes
- **Pattern:** Ubiquitous
- The time between two steps SHALL be drawn as a wait, in proportion, and SHALL say what it waits for when a record tells it: a person,
  a free turn to verify, or nobody at work. The chain SHALL say in one line how much of its time was work and how much was a wait.

### R4 — Nothing is said twice
- **Pattern:** Ubiquitous
- Architecture SHALL answer where, Line how it is made, and Agents who. A fact of another view SHALL be a count or a name that opens it.
  A branch that was cut from the branch of a feature, or that went into it, SHALL belong to that feature and SHALL NOT appear as another change.

### R5 — From a piece to its features, and back
- **Pattern:** Event
- WHEN the person picks a piece in Architecture, it SHALL name the features in progress that change it, and open their chain. WHEN they pick a
  phase in a chain, the way to the map SHALL light its pieces, and the way to Agents SHALL show those that built it.

### R6 — What comes next
- **Pattern:** State
- WHILE a feature is not in the main line, its chain SHALL say which step comes next and who has to do it. WHERE the panel can already do
  that step, as to approve, to start or to verify, its button SHALL be there; otherwise it SHALL give the command.

### R7 — In the past, and without weight
- **Pattern:** State
- WHILE a past moment is shown, the chain SHALL be as it was then, by its records. A feature that has not changed SHALL NOT be worked out again.
  R20 of FEAT-013 and R8 and R9 of FEAT-027 SHALL hold for all of it.

### R8 — Its size
- **Pattern:** Ubiquitous
- What works out the chains SHALL be a crate of its own, `chain`, of at most 70,000 bytes. `panel` SHALL stay within its 580,000, and the files
  of `.agents/panel/` SHALL grow by at most 30,000 bytes over those of the commit where this feature begins. No library SHALL be added.

## Traceability with Acceptance Criteria

| Acceptance Criterion | Covered by |
|----------------------|--------------|
| The production chain is seen at a low level | R1, R2, R3, R7 |
| The views reflect each other and repeat nothing | R4, R5 |
| The person knows what to do now | R6 |
| SMFF stays small | R7, R8 |

## Open questions

| # | Question and options | Recommended |
|---|---|---|
| Q1 | How much may it cost? (a) a new crate of 70,000 bytes and 30,000 more for the page; (b) inside `panel`, raising its limit | (a): the panel has about 5,000 bytes left |
| Q2 | Are the steps done from here now? (a) no, only those that the panel already does; the rest in FEAT-030, with an agent that can run the tests and save; (b) now, with orders, that can run nothing | (a): with (b) an agent could neither try what it builds nor mark its tasks |
