# Requirements — What the agents take up, and how to free it

> Feature FEAT-031 from `feature_list.json`; this spec lives in `specs/FEAT-031-room/`. The owner asked on 2026-12-30 to see in Agents how
> many sub-agents there are and in which state, with the talks that wait, to manage the space and the resources that they use. That day the
> copies of one project took 64 GB, most of them of work already joined. The talks that wait are R14 of FEAT-029.

## Requirements

### R1 — How many there are, and how they are
- **Pattern:** Ubiquitous
- The view Agents SHALL say how many sub-agents of the day work, finished, or have no recorded end. WHEN the person picks one of those
  states, the view SHALL show only those. It SHALL NOT repeat a number that a session already says.

### R2 — What each session uses
- **Pattern:** State
- WHILE a session works in this machine, its row SHALL say the processor and the memory that its process and those it started use, at most 10 seconds
  old while the view is open. It SHALL say that they are of the whole session: a sub-agent has no process of its own. IF the process of a session is
  not known, THEN it SHALL say so, and SHALL NOT guess it.

### R3 — What each copy takes
- **Pattern:** Event
- WHEN the person opens the resources of a project, the panel SHALL list its working copies with their size, how much of it is of builds, their
  branch, whether it is in the main line, what is not committed, and who works there. The sizes SHALL appear as they are known.

### R4 — To free space
- **Pattern:** Event
- WHEN the person picks copies that can go and confirms, SMFF SHALL take them away one by one and SHALL say how much was freed. It SHALL be able
  to take away only what the builds left, and leave the copy.
- Before that, it SHALL show each one with its size and with every file that Git ignores and that no build made, by name: it would be lost. A copy with any of
  those, or whose work is not in the main line, SHALL NOT be picked by default.

### R5 — What cannot go
- **Pattern:** Unwanted
- IF a copy has something that is not committed, even hidden from Git's status; or a commit, also an old one of its own, that no branch nor tag has; or another copy
  or repository inside; or a session without an end, an order, a verification or an unfinished update; or changed in the last hour; or is locked, is the main folder or is where
  SMFF verifies; or some of this cannot be known, THEN it SHALL NOT be taken away, and SHALL say why.
- IF a copy changed since it was shown, THEN that one SHALL stay. There SHALL be no way to force it. No branch SHALL be deleted.

### R6 — To stop what uses too much
- **Pattern:** Event
- WHEN the person stops an order from the resources, it SHALL end as in FEAT-014. For a session that began in a terminal, the panel SHALL only say
  where it is: it SHALL NOT stop a process that it did not start.

### R7 — In a terminal too
- **Pattern:** Ubiquitous
- `room` SHALL do R3, R4 and R5 without the panel. An order and a talk SHALL NOT be able to free anything with it.

### R8 — Its weight
- **Pattern:** Ubiquitous
- Nothing SHALL be measured while nobody looks. To measure SHALL go at low priority, one project at a time, and SHALL stop at most 5 seconds after the view is left.
- It SHALL be a module, `room`: a crate of at most 60,000 bytes and a folder of the page of at most 25,000; `panel` SHALL grow by at most 1,500 bytes and
  `.agents/panel/` by at most 2,500 (Q4). No library SHALL be added.

## Traceability with Acceptance Criteria

| Acceptance Criterion | Covered by |
|----------------------|--------------|
| How many sub-agents there are, and in which state | R1 |
| What they use is seen | R2, R3 |
| It can be managed | R4, R6, R7 |
| Nothing is lost by freeing space | R4, R5 |
| It does not become one more thing that uses the machine | R8 |

## Open questions

| # | Question and options | Recommended |
|---|---|---|
| Q1 | Does SMFF take copies away by itself when their work is joined? (a) no: it says how much could be freed; (b) yes | (a): a copy may have a file that only the person knows |
| Q2 | How is the process of a session known? (a) its hook notes it beside the log, as the titles; (b) by its folder | (a): two sessions in one folder would be mixed |
| Q3 | Copies that SMFF did not make? (a) shown and freed by the same rules; (b) only shown | (a): the rules do not depend on who made them |
| Q4 | Where does `panel` find room for FEAT-028, FEAT-029 and this one? 9,000 bytes in all, and it has 1,791. (a) before FEAT-028, a phase takes to its own crate what reads the past of a project (`history`, `timeline`, `moments`, about 35,000 bytes), and the limit goes down to 560,000; (b) the limit goes up to 590,000 | (a): the program does not grow, and the next features have room |

The owner approved the four recommendations on 2026-12-30.
