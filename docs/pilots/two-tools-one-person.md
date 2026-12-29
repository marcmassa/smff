# Two agent CLIs, one person

What Claude Code and Codex did in the repository of SMFF from 2026-12-21 to
2026-12-28, in totals only. One person directed both. **It is not a team pilot**,
the readiness command does not read it, and it does not count as a real pilot.

It is unfinished: the comparison with the small-team pilot, and what is decided
about each open defect, wait for the last sitting of that pilot.

## Where the figures come from

| Source | Window (UTC) | How it is counted |
|---|---|---|
| The activity log of SMFF, a file of one computer | 2026-12-21 18:28 to 2026-12-28 08:13 | Events of one name. A thing done without the hooks or the commands has no event |
| The records of `order` | 2026-12-27 18:29 to 2026-12-28 08:13 | All 41 that were kept; none is left out. SMFF keeps the newest 50 that ended, and these were copied to a private file |
| Git, the main line at commit `8ed1ed5` | 2026-12-20 23:00 to 2026-12-28 00:35, by date of commit | With the merged histories, or only along the first parent: the table says which |

The three cover different times, so do not divide one by another.

## Totals

| Claude Code: agents started for a role | |
|---|---:|
| Implementer | 72 |
| Reviewer | 70 |
| Architect | 23 |
| **In all** | **165** |

| Codex: orders | |
|---|---:|
| With permission to write | 32 |
| Only to read | 9 |
| **In all** | **41** |
| Ended well (`pass`) | 38 |
| Their time was over (`limit`) | 2 |
| Ended with an error (`fail`) | 1 |
| Went on from an earlier order | 20 |
| Named a feature (five different ones) | 23 |
| At the same time, at most: orders whose time from start to end has a moment in common | 6 |
| Minutes from the start to the end of an order: median, longest | 16.4, 85.2 |

`pass` says that the program ended well, not that its work was right.

| The repository | |
|---|---:|
| Commits, with the merged histories (Git) | 487 |
| Merges among them (Git) | 78 |
| Commits along the first parent only (Git) | 45 |
| Merges among them (Git) | 31 |
| Commits whose message says that Codex wrote the work in an order (Git, with the merged histories) | 9 |
| Merges asked of `integrate`: done, refused (activity log) | 14, 8 |
| Full verifications: passed, failed, unknown (activity log) | 21, 11, 1 |
| Features whose status became `done` in the feature list (Git) | 9 |
| The same, told to the activity log | 6 |

The two figures of features do not disagree. One feature ended before the log
began, and two ended without an event in it.

## What it shows

- Two CLIs worked on one repository, on the same days; no order worked in the main folder.
- Nine commit messages say Codex wrote the work in an order. Seven say
  Claude Code committed it. The messages for `96d80e7` and `dc88f5f` say
  Claude Code ran tests and leave open who committed the work.
- The gates refused work: 8 of 22 merges, and 11 of 33 verifications failed.

## What it does not prove

- Anything about several people: approval by somebody else, claims in conflict, a
  reassignment, two computers, or the module `team`. One person decided everything.
- That SMFF can be installed or updated in a project: SMFF was built with SMFF.
- Which CLI wrote a commit. Those 9 messages are a sentence that the one who made
  the commit wrote, not a proof. Other work of Codex may have no such sentence.
- That an order which goes on from another passes work between CLIs: those 20 went
  on with the same CLI.
- That one CLI is better or faster. Their figures count different things: an agent
  started for a role is not an order. Work done outside of them is not counted.
- How much time the person spent. Nobody recorded it.

## Contexts not tried

The readiness command names them as `limits`:

- `team`: several people, with two or more CLIs.
- `one-cli-team`: several people with one CLI.
- `several-computers`: one project on two computers or more.

## Still to do

- [ ] Compare with the small-team pilot, after its last sitting.
- [ ] List the defects left open, and what is decided about each.
